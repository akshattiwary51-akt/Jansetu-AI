import uuid
from datetime import date, timedelta

from sqlalchemy import select

from ..errors import ApiError
from ..extensions import db
from ..models import (
    Application,
    ApplicationDocument,
    ApplicationStatus,
    ApplicationStatusHistory,
    Document,
    DocumentAccessConsent,
    GovernmentService,
    Notification,
    User,
)
from ..models.base import utcnow
from . import audit, documents
from .workflow import EDITABLE, transition


def owned(citizen: User, application_id: int, *, lock: bool = False) -> Application:
    query = select(Application).where(Application.id == application_id,
                                      Application.citizen_id == citizen.id)
    application = db.session.scalar(query.with_for_update() if lock else query)
    if not application:
        raise ApiError(404, "not_found", "Application not found.")
    return application


def _draft(citizen: User, application_id: int) -> Application:
    application = owned(citizen, application_id, lock=True)
    if application.status not in EDITABLE:
        raise ApiError(409, "not_editable", "A submitted application cannot be edited.")
    return application


def create(citizen: User, slug: str) -> Application:
    service = db.session.scalar(select(GovernmentService).where(
        GovernmentService.slug == slug, GovernmentService.is_active))
    if not service or not service.policies:
        raise ApiError(404, "not_found", "Service not found.")
    existing = db.session.scalar(select(Application).where(
        Application.citizen_id == citizen.id, Application.service_id == service.id,
        Application.status == ApplicationStatus.DRAFT))
    if existing:
        return existing
    application = Application(reference=uuid.uuid4().hex[:20], citizen_id=citizen.id,
                              service_id=service.id, department_id=service.department_id,
                              policy_id=service.policies[-1].id)
    db.session.add(application)
    db.session.flush()
    application.reference = f"JS-{10000 + application.id}"
    db.session.add(ApplicationStatusHistory(application_id=application.id,
                                            to_status=ApplicationStatus.DRAFT,
                                            actor_id=citizen.id))
    audit.record("application.created", actor_id=citizen.id,
                 target=f"application:{application.id}")
    db.session.commit()
    return application


def _clean_value(field: dict, value):
    """Return the stored form of a value, or raise ValueError with a message."""
    kind = field["type"]
    if kind == "boolean":
        if not isinstance(value, bool):
            raise ValueError("Choose yes or no")
        return value
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError("Enter a number")
        if not 0 <= value <= 1_000_000_000:
            raise ValueError("Number is out of range")
        return value
    if not isinstance(value, str) or len(value) > 500:
        raise ValueError("Enter text of at most 500 characters")
    value = value.strip()
    if kind == "date" and value:
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            raise ValueError("Enter a date as YYYY-MM-DD") from None
        if parsed > date.today():
            raise ValueError("Date cannot be in the future")
    return value


def update_form(citizen: User, application_id: int, data: dict) -> Application:
    application = _draft(citizen, application_id)
    service = db.session.get_one(GovernmentService, application.service_id)
    fields = {f["name"]: f for f in service.form_fields}
    cleaned, errors = {}, {}
    for name, value in data.items():
        if name not in fields:
            errors[name] = "Unknown field"
        elif value is not None and value != "":
            try:
                cleaned[name] = _clean_value(fields[name], value)
            except ValueError as exc:
                errors[name] = str(exc)
    if errors:
        raise ApiError(422, "validation_error", "Check the highlighted fields.", errors)
    application.form_data = cleaned
    db.session.commit()
    return application


def attached(application: Application) -> list[Document]:
    return list(db.session.scalars(
        select(Document).join(ApplicationDocument,
                              ApplicationDocument.document_id == Document.id)
        .where(ApplicationDocument.application_id == application.id).order_by(Document.id)))


MAX_ATTACHED = 10


def attach(citizen: User, application_id: int, document_id: int) -> Application:
    application = _draft(citizen, application_id)
    document = documents.owned(citizen, document_id, lock=True)
    current = [d.id for d in attached(application)]
    if document.id not in current:
        if len(current) >= MAX_ATTACHED:
            raise ApiError(409, "too_many_documents",
                           f"An application can have at most {MAX_ATTACHED} documents.")
        db.session.add(ApplicationDocument(application_id=application.id,
                                           document_id=document.id))
        db.session.commit()
    return application


def detach(citizen: User, application_id: int, document_id: int) -> Application:
    application = _draft(citizen, application_id)
    link = db.session.scalar(select(ApplicationDocument).where(
        ApplicationDocument.application_id == application.id,
        ApplicationDocument.document_id == document_id))
    if link:
        db.session.delete(link)
        consent = db.session.scalar(select(DocumentAccessConsent).where(
            DocumentAccessConsent.application_id == application.id,
            DocumentAccessConsent.document_id == document_id,
            DocumentAccessConsent.revoked_at.is_(None)))
        if consent:  # removed during a correction: sharing ends with it
            consent.revoked_at = utcnow()
            audit.record("consent.revoked", actor_id=citizen.id,
                         target=f"document:{document_id}", application_id=application.id)
        db.session.commit()
    return application


def missing(application: Application) -> dict:
    """What still blocks submission. Deterministic completeness only."""
    service = db.session.get_one(GovernmentService, application.service_id)
    docs = attached(application)
    usable = {d.category for d in docs if not d.expires_on or d.expires_on >= date.today()}
    return {
        "fields": [f["label"] for f in service.form_fields
                   if f["required"] and application.form_data.get(f["name"]) in (None, "")],
        "documents": [c for c in service.required_documents if c not in usable],
        "expired": [d.filename for d in docs if d.expires_on and d.expires_on < date.today()],
    }


def submit(citizen: User, application_id: int, consent: bool) -> Application:
    application = _draft(citizen, application_id)
    db.session.execute(select(Document.id).where(
        Document.id.in_([d.id for d in attached(application)])).with_for_update())
    docs = attached(application)  # read again: one may have been deleted while we waited
    gaps = missing(application)
    if any(gaps.values()):
        raise ApiError(422, "incomplete", "The application is not complete.",
                       {k: ", ".join(v) for k, v in gaps.items() if v})
    if not consent:
        raise ApiError(422, "consent_required",
                       "Consent to share the attached documents is required to submit.")
    again = application.status == ApplicationStatus.CORRECTION_REQUIRED
    if not again:  # a correction continues under the terms it was submitted with
        current = db.session.get_one(GovernmentService, application.service_id)
        if not current.is_active:
            raise ApiError(409, "service_closed", "This service is not accepting applications.")
        if application.policy_id != current.policies[-1].id:
            application.policy_id = current.policies[-1].id
            db.session.commit()
            raise ApiError(409, "rules_changed", "The rules for this service changed after you "
                           "started. Check them on the service page, then submit again.")
    application.verify_attempts = 0
    transition(application, ApplicationStatus.RESUBMITTED if again
               else ApplicationStatus.SUBMITTED, citizen)
    application.submitted_at = utcnow()
    service = db.session.get_one(GovernmentService, application.service_id)
    if service.processing_target_days:  # an internal target, only when configured
        application.deadline_at = utcnow() + timedelta(days=service.processing_target_days)
    existing = {c.document_id: c for c in db.session.scalars(select(DocumentAccessConsent).where(
        DocumentAccessConsent.application_id == application.id))}
    for document in docs:
        consent_row = existing.get(document.id)
        if consent_row:
            consent_row.revoked_at, consent_row.granted_at = None, utcnow()
        else:
            db.session.add(DocumentAccessConsent(document_id=document.id,
                                                 application_id=application.id))
        audit.record("consent.granted", actor_id=citizen.id, target=f"document:{document.id}",
                     application_id=application.id)
    word = "resubmitted" if again else "submitted"
    db.session.add(Notification(
        user_id=citizen.id, title=f"Application {application.reference} {word}",
        body="Your application was received. You can follow its status in My applications."))
    audit.record(f"application.{word}", actor_id=citizen.id,
                 target=f"application:{application.id}")
    db.session.commit()
    return application


def discard(citizen: User, application_id: int) -> None:
    application = _draft(citizen, application_id)
    if application.status != ApplicationStatus.DRAFT:
        raise ApiError(409, "not_editable", "Only a draft can be discarded.")
    audit.record("application.discarded", actor_id=citizen.id,
                 target=f"application:{application.id}")
    db.session.delete(application)  # links and history cascade in the database
    db.session.commit()


def set_consent(citizen: User, consent_id: int, *, granted: bool) -> DocumentAccessConsent:
    consent = db.session.scalar(
        select(DocumentAccessConsent)
        .join(Document, Document.id == DocumentAccessConsent.document_id)
        .where(DocumentAccessConsent.id == consent_id, Document.citizen_id == citizen.id)
        .with_for_update(of=DocumentAccessConsent))
    if not consent:
        raise ApiError(404, "not_found", "Consent not found.")
    if granted == (consent.revoked_at is None):
        return consent
    consent.revoked_at = None if granted else utcnow()
    if granted:
        consent.granted_at = utcnow()
    audit.record("consent.granted" if granted else "consent.revoked", actor_id=citizen.id,
                 target=f"document:{consent.document_id}",
                 application_id=consent.application_id)
    db.session.commit()
    return consent
