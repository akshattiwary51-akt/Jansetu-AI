"""Pre-verification. Deterministic checks that help an officer; never a decision.

Reasons must not contain personal values: they say what differs, not what the values are.
"""
import logging
import time
from datetime import date

from sqlalchemy import func, select

from ..adapters.embeddings import terms
from ..adapters.storage import get_storage
from ..extensions import db
from ..models import (
    Application,
    ApplicationDocument,
    CheckStatus,
    Document,
    DocumentAccessConsent,
    GovernmentService,
    VerificationCheck,
    VerificationReport,
)
from . import ai, extraction
from .eligibility import evaluate
from .workflow import CLOSED

log = logging.getLogger(__name__)
PASSED, FAILED, REVIEW = CheckStatus.PASSED, CheckStatus.FAILED, CheckStatus.REVIEW_REQUIRED
CATEGORY = {"identity": "Identity Document", "address": "Address Proof",
            "income": "Income Proof", "birth": "Birth Proof",
            "education": "Educational Certificate", "supporting": "Supporting Document"}
READ_SECONDS = 120

# application field -> (extracted field, label)
COMPARISONS = {"applicant_name": ("name", "Name Information"),
               "date_of_birth": ("date_of_birth", "Date of Birth"),
               "address": ("address", "Address Information"),
               "annual_income": ("annual_income", "Income Information")}


def _matches(field: str, declared, found: str) -> bool:
    if field == "date_of_birth":
        return str(declared) == found
    if field == "annual_income":
        return found.isdigit() and float(declared) == float(found)
    a, b = set(terms(str(declared))), set(terms(found))
    if not a or not b:
        return str(declared).strip().casefold() == found.strip().casefold()
    overlap = len(a & b) / len(a | b)
    return overlap == 1 if field == "applicant_name" else overlap >= 0.7


def _read(document: Document, may_read: bool) -> tuple[dict, bool, str | None]:
    """(values to compare, whether the citizen changed any, problem). Changes nothing stored."""
    stored = document.extracted_fields or {}
    original = stored.get("ocr")
    if original is None:
        if not may_read:
            return {}, False, "it was not read automatically; check it by eye"
        try:
            result = ai.ocr().read(get_storage().get(document.object_key), document.mime_type)
        except Exception:
            log.warning("Could not read document %s", document.id, exc_info=True)
            return {}, False, "the file could not be read automatically"
        original = extraction.extract_fields(result.text)
        if not result.text.strip():
            return {}, False, "no readable text was found"
    confirmed = stored.get("confirmed")
    changed = confirmed is not None and any(
        original.get(k) not in (None, v) for k, v in confirmed.items())
    # Compare what was read from the file, so a confirmed correction cannot hide it.
    return original, changed, None


def _eligibility_checks(application: Application, service: GovernmentService):
    result = evaluate(service, application.form_data, policy_id=application.policy_id)
    status = {"met": PASSED, "not_met": FAILED}
    for check in result["checks"]:
        yield (f"Eligibility: {check['field'].replace('_', ' ')}",
               status.get(check["status"], REVIEW),
               f"{check['status'].replace('_', ' ').capitalize()}: {check['rule']}")


def _duplicate_checks(application: Application, documents: list[Document]):
    others = db.session.scalar(select(func.count()).select_from(Application).where(
        Application.citizen_id == application.citizen_id,
        Application.service_id == application.service_id,
        Application.id != application.id,
        Application.status.notin_([*CLOSED, "DRAFT"])))
    if others:
        yield ("Duplicate Submission", REVIEW,
               "The applicant has another open application for this service")
    for document in documents:
        shared = db.session.scalar(select(Document.id).where(
            Document.sha256 == document.sha256,
            Document.citizen_id != document.citizen_id).limit(1))
        if shared:
            yield (f"Shared File: {CATEGORY[document.category]}", REVIEW,
                   "An identical file exists in another account; check before relying on it")


def build_checks(application: Application, *,
                 read_files: bool = True) -> tuple[list[tuple], list[str]]:
    """Returns [(name, status, reason)] and the missing document categories."""
    service = db.session.get_one(GovernmentService, application.service_id)
    checks: list[tuple] = []
    blank = [f["label"] for f in service.form_fields
             if f["required"] and application.form_data.get(f["name"]) in (None, "")]
    checks.append(("Mandatory Fields", FAILED if blank else PASSED,
                   f"Missing: {', '.join(blank)}" if blank else "All required fields are filled"))

    documents = list(db.session.scalars(
        select(Document).join(ApplicationDocument,
                              ApplicationDocument.document_id == Document.id)
        .where(ApplicationDocument.application_id == application.id).order_by(Document.id)))
    consented = set(db.session.scalars(select(DocumentAccessConsent.document_id).where(
        DocumentAccessConsent.application_id == application.id,
        DocumentAccessConsent.revoked_at.is_(None))))

    readable, usable_categories = [], set()
    deadline = time.monotonic() + READ_SECONDS  # stays well inside the task time limit
    for document in documents:
        name = CATEGORY[document.category]
        if document.id not in consented:
            checks.append((name, REVIEW, "Consent to view this document was withdrawn"))
            continue
        if document.expires_on and document.expires_on < date.today():
            checks.append((name, FAILED, "The document has expired"))
            continue
        usable_categories.add(document.category)
        values, changed, problem = _read(
            document, read_files and time.monotonic() < deadline)
        if problem:
            checks.append((name, REVIEW, f"Uploaded, but {problem}"))
            continue
        checks.append((name, PASSED, "Required document uploaded and readable"
                       if document.category in service.required_documents
                       else "Document uploaded and readable"))
        if changed:
            checks.append((f"Corrected Reading: {name}", REVIEW,
                           "The applicant changed a value that was read from this document"))
        readable.append((document, values))

    for field, (key, label) in COMPARISONS.items():
        declared = application.form_data.get(field)
        if declared in (None, ""):
            continue
        found = [(d, v[key]) for d, v in readable if v.get(key)]
        if not found:
            checks.append((label, REVIEW, "Not found in any readable document; check by eye"))
            continue
        differing = sorted({CATEGORY[d.category] for d, value in found
                            if not _matches(field, declared, value)})
        checks.append((label, REVIEW, f"{label} differs between the application and: "
                       f"{', '.join(differing)}") if differing else
                      (label, PASSED, "Matches the information read from documents"))

    born, age = application.form_data.get("date_of_birth"), application.form_data.get(
        "applicant_age")
    if born and age is not None:
        born = date.fromisoformat(born)
        today = date.today()
        real = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
        if real != age:
            checks.append(("Age Consistency", REVIEW,
                           "Declared age does not match the declared date of birth"))

    missing = [c for c in service.required_documents if c not in usable_categories]
    if missing:
        checks.append(("Required Documents", FAILED,
                       "Missing or unusable: " + ", ".join(CATEGORY[c] for c in missing)))
    checks.extend(_eligibility_checks(application, service))
    checks.extend(_duplicate_checks(application, [d for d, _ in readable]))
    return checks, missing


def create_report(application: Application, *, read_files: bool = True) -> VerificationReport:
    try:
        with db.session.begin_nested():
            checks, missing = build_checks(application, read_files=read_files)
        completeness = ("incomplete" if missing or any(
            n == "Mandatory Fields" and s == FAILED for n, s, _ in checks) else "complete")
    except Exception:
        log.exception("Verification failed for application %s", application.id)
        checks, missing = [("Automated Verification", REVIEW,
                            "Automated checks could not run; verify everything manually")], []
        completeness = "unknown"
    attention = any(status != PASSED for _, status, _ in checks)
    # There is deliberately no "approve" recommendation.
    report = VerificationReport(
        application_id=application.id, completeness=completeness,
        missing_documents=missing,
        recommended_action="Officer review required: check flagged items" if attention
        else "Officer review required")
    db.session.add(report)
    db.session.flush()
    db.session.add_all([VerificationCheck(report_id=report.id, name=n[:120], status=s,
                                          reason=r[:500]) for n, s, r in checks])
    return report


def latest_report(application_id: int) -> VerificationReport | None:
    return db.session.scalar(select(VerificationReport).where(
        VerificationReport.application_id == application_id)
        .order_by(VerificationReport.id.desc()).limit(1))


def report_json(report: VerificationReport, reference: str) -> dict:
    checks = db.session.scalars(select(VerificationCheck).where(
        VerificationCheck.report_id == report.id).order_by(VerificationCheck.id))
    return {"application_id": reference, "completeness": report.completeness,
            "checks": [{"name": c.name, "status": c.status.value, "reason": c.reason}
                       for c in checks],
            "missing_documents": report.missing_documents,
            "recommended_action": report.recommended_action,
            "generated_at": report.created_at.isoformat(),
            "note": "Automated pre-check. It does not establish authenticity or decide anything."}
