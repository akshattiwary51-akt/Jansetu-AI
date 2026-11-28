"""The application state machine. Every status change goes through `transition`."""
from ..errors import ApiError
from ..extensions import db
from ..models import Application, ApplicationStatus, ApplicationStatusHistory, User

S = ApplicationStatus
CITIZEN, OFFICER, SYSTEM = "CITIZEN", "OFFICER", "SYSTEM"

# SYSTEM (automation) must never appear on a transition into APPROVED or REJECTED.
TRANSITIONS: dict[tuple[ApplicationStatus, ApplicationStatus], str] = {
    (S.DRAFT, S.SUBMITTED): CITIZEN,
    (S.SUBMITTED, S.AI_VERIFICATION): SYSTEM,
    (S.RESUBMITTED, S.AI_VERIFICATION): SYSTEM,
    (S.AI_VERIFICATION, S.OFFICER_REVIEW): SYSTEM,
    (S.OFFICER_REVIEW, S.CORRECTION_REQUIRED): OFFICER,
    (S.CORRECTION_REQUIRED, S.RESUBMITTED): CITIZEN,
    (S.OFFICER_REVIEW, S.APPROVED): OFFICER,
    (S.OFFICER_REVIEW, S.REJECTED): OFFICER,
    (S.APPROVED, S.COMPLETED): OFFICER,
    (S.REJECTED, S.COMPLETED): OFFICER,
}
EDITABLE = (S.DRAFT, S.CORRECTION_REQUIRED)
CLOSED = (S.APPROVED, S.REJECTED, S.COMPLETED)


def _permitted(application: Application, actor: User | None, role: str) -> bool:
    if role == SYSTEM:
        return actor is None
    if actor is None or not actor.is_active or actor.role.value != role:
        return False
    if role == CITIZEN:
        return actor.id == application.citizen_id
    profile = actor.officer_profile
    return bool(profile) and profile.department_id == application.department_id


def transition(application: Application, to: ApplicationStatus, actor: User | None) -> None:
    role = TRANSITIONS.get((application.status, to))
    if not role or not _permitted(application, actor, role):
        raise ApiError(409, "invalid_transition", "This action is not allowed now.")
    db.session.add(ApplicationStatusHistory(
        application_id=application.id, from_status=application.status, to_status=to,
        actor_id=actor.id if actor else None))
    application.status = to
