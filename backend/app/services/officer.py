"""Officer actions. Every one needs an active officer of the application's department."""
from sqlalchemy import select

from ..errors import ApiError
from ..extensions import db
from ..models import (
    Application,
    ApplicationComment,
    ApplicationDecision,
    ApplicationStatus,
    Decision,
    DocumentAccessConsent,
    OfficerAssignment,
    OfficerProfile,
    Role,
    User,
)
from ..models.base import utcnow
from . import audit
from .applications import attached
from .processing import notify
from .verification import latest_report
from .workflow import transition

S = ApplicationStatus


def department_of(officer: User) -> int:
    if officer.role != Role.OFFICER or not officer.officer_profile:
        raise ApiError(403, "forbidden", "This account has no officer profile.")
    return officer.officer_profile.department_id


def get(officer: User, application_id: int, *, lock: bool = False) -> Application:
    query = select(Application).where(
        Application.id == application_id,
        Application.department_id == department_of(officer),
        Application.status != S.DRAFT, ~Application.is_simulated)
    application = db.session.scalar(query.with_for_update() if lock else query)
    if not application:
        raise ApiError(404, "not_found", "Application not found.")
    return application


def assignee_id(application_id: int) -> int | None:
    return db.session.scalar(select(OfficerAssignment.officer_id).where(
        OfficerAssignment.application_id == application_id,
        OfficerAssignment.unassigned_at.is_(None)).limit(1))


def _require_assignee(officer: User, application: Application) -> None:
    if assignee_id(application.id) != officer.id:
        raise ApiError(409, "not_assigned", "Assign the application to yourself first.")


def assign(officer: User, application_id: int, target_id: int) -> Application:
    application = get(officer, application_id, lock=True)
    if application.status in (S.APPROVED, S.REJECTED, S.COMPLETED):
        raise ApiError(409, "closed", "A decided application cannot be reassigned.")
    target = db.session.scalar(
        select(User).join(OfficerProfile, OfficerProfile.user_id == User.id)
        .where(User.id == target_id, User.is_active, User.role == Role.OFFICER,
               OfficerProfile.department_id == application.department_id))
    if not target:
        raise ApiError(422, "unknown_officer", "Choose an active officer of this department.")
    if assignee_id(application.id) == target.id:
        return application
    for row in db.session.scalars(select(OfficerAssignment).where(
            OfficerAssignment.application_id == application.id,
            OfficerAssignment.unassigned_at.is_(None))):
        row.unassigned_at = utcnow()
    db.session.add(OfficerAssignment(application_id=application.id, officer_id=target.id))
    if target.id != officer.id:
        notify(target.id, f"{application.reference} assigned to you",
               "A colleague assigned this application to you.")
    audit.record("application.assigned", actor_id=officer.id,
                 target=f"application:{application.id}", officer_id=target.id)
    db.session.commit()
    return application


def set_priority(officer: User, application_id: int, priority: int) -> Application:
    application = get(officer, application_id, lock=True)
    application.priority = priority
    audit.record("application.priority", actor_id=officer.id,
                 target=f"application:{application.id}", priority=priority)
    db.session.commit()
    return application


def comment(officer: User, application_id: int, body: str, is_internal: bool) -> Application:
    application = get(officer, application_id, lock=True)
    db.session.add(ApplicationComment(application_id=application.id, author_id=officer.id,
                                      body=body, is_internal=is_internal))
    if not is_internal:
        notify(application.citizen_id, f"New message on {application.reference}",
               "An officer added a message to your application.")
    audit.record("application.commented", actor_id=officer.id,
                 target=f"application:{application.id}", internal=is_internal)
    db.session.commit()
    return application


def _withdrawn(application: Application) -> bool:
    allowed = set(db.session.scalars(select(DocumentAccessConsent.document_id).where(
        DocumentAccessConsent.application_id == application.id,
        DocumentAccessConsent.revoked_at.is_(None))))
    return any(d.id not in allowed for d in attached(application))


def decide(officer: User, application_id: int, *, decision: Decision, reason: str,
           report_id: int | None, documents_reviewed: bool) -> Application:
    application = get(officer, application_id, lock=True)
    _require_assignee(officer, application)
    if not documents_reviewed:
        raise ApiError(422, "review_required",
                       "Confirm that you inspected the report and the documents.")
    report = latest_report(application.id)
    if (report.id if report else None) != report_id:
        raise ApiError(409, "stale", "The application changed. Reload and review it again.")
    if decision != Decision.CORRECTION_REQUIRED and _withdrawn(application):
        raise ApiError(409, "consent_withdrawn",
                       "Consent for a document was withdrawn, so it cannot be inspected. "
                       "Only a correction request is possible.")
    # The state machine rejects anything not currently with an officer of this department.
    transition(application, S(decision.value), officer)
    db.session.add(ApplicationDecision(application_id=application.id, officer_id=officer.id,
                                       decision=decision, reason=reason, report_id=report_id))
    title = {Decision.APPROVED: "approved", Decision.REJECTED: "rejected",
             Decision.CORRECTION_REQUIRED: "needs a correction"}[decision]
    notify(application.citizen_id, f"Application {application.reference} {title}", reason)
    audit.record("application.decision", actor_id=officer.id,
                 target=f"application:{application.id}", decision=decision.value,
                 report_id=report_id)
    db.session.commit()
    return application


def complete(officer: User, application_id: int) -> Application:
    application = get(officer, application_id, lock=True)
    _require_assignee(officer, application)
    transition(application, S.COMPLETED, officer)
    notify(application.citizen_id, f"Application {application.reference} completed",
           "Processing of this application is finished.")
    audit.record("application.completed", actor_id=officer.id,
                 target=f"application:{application.id}")
    db.session.commit()
    return application
