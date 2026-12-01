"""What happens after submission. Safe to run more than once."""
from datetime import timedelta

from sqlalchemy import func, select

from ..extensions import db
from ..models import (
    Application,
    ApplicationStatus,
    Notification,
    OfficerAssignment,
    OfficerProfile,
    Role,
    User,
)
from ..models.base import utcnow
from . import audit
from .verification import create_report
from .workflow import transition

S = ApplicationStatus
WAITING = (S.SUBMITTED, S.RESUBMITTED)
MAX_READ_ATTEMPTS = 3


def notify(user_id: int, title: str, body: str) -> None:
    db.session.add(Notification(user_id=user_id, title=title[:150], body=body[:500]))


def assign(application: Application) -> int | None:
    """Keep an active assignee; otherwise pick the least loaded officer of the department."""
    eligible = (select(User.id).join(OfficerProfile, OfficerProfile.user_id == User.id)
                .where(User.is_active, User.role == Role.OFFICER,
                       OfficerProfile.department_id == application.department_id))
    current = db.session.scalar(select(OfficerAssignment).where(
        OfficerAssignment.application_id == application.id,
        OfficerAssignment.unassigned_at.is_(None)))
    if current:
        if db.session.scalar(eligible.where(User.id == current.officer_id)):
            return current.officer_id
        current.unassigned_at = utcnow()
    load = (select(func.count()).select_from(OfficerAssignment)
            .join(Application, Application.id == OfficerAssignment.application_id)
            .where(OfficerAssignment.officer_id == User.id,
                   OfficerAssignment.unassigned_at.is_(None),
                   Application.status.in_([S.OFFICER_REVIEW, S.CORRECTION_REQUIRED]))
            .correlate(User).scalar_subquery())
    officer_id = db.session.scalar(eligible.order_by(load, User.id).limit(1))
    if officer_id:
        db.session.add(OfficerAssignment(application_id=application.id, officer_id=officer_id))
        audit.record("application.assigned", target=f"application:{application.id}",
                     officer_id=officer_id)
    return officer_id


def verify_application(application_id: int) -> bool:
    """SUBMITTED/RESUBMITTED -> AI_VERIFICATION -> OFFICER_REVIEW in one transaction."""
    def locked():
        found = db.session.scalar(select(Application).where(Application.id == application_id)
                                  .with_for_update().execution_options(populate_existing=True))
        if found and found.status in WAITING:
            return found
        db.session.rollback()
        return None

    if not (application := locked()):
        return False
    # Counted and committed first, so an attempt that kills the worker still counts.
    application.verify_attempts += 1
    db.session.commit()
    if not (application := locked()):
        return False
    read_files = application.verify_attempts <= MAX_READ_ATTEMPTS
    transition(application, S.AI_VERIFICATION, None)
    report = create_report(application, read_files=read_files)
    transition(application, S.OFFICER_REVIEW, None)
    application.escalated_at = None
    if report.completeness == "incomplete":
        application.priority = max(application.priority, 1)
    officer_id = assign(application)
    notify(application.citizen_id, f"Application {application.reference} is with an officer",
           "Automated pre-checks are finished. An officer will review your application.")
    if officer_id:
        notify(officer_id, f"{application.reference} assigned to you",
               "A new application is ready for review.")
    audit.record("application.verified", target=f"application:{application.id}",
                 completeness=report.completeness)
    db.session.commit()
    return True


def waiting_ids(older_than: timedelta = timedelta(minutes=2)) -> list[int]:
    """Submissions whose task was lost (broker or worker outage)."""
    return list(db.session.scalars(select(Application.id).where(
        Application.status.in_(WAITING), ~Application.is_simulated,
        Application.updated_at < utcnow() - older_than)
        .limit(100)))


def escalate_overdue() -> int:
    """Flag overdue reviews for attention. Never changes status."""
    rows = db.session.scalars(select(Application).where(
        Application.status == S.OFFICER_REVIEW, Application.escalated_at.is_(None),
        Application.deadline_at < utcnow(), ~Application.is_simulated)
        .with_for_update(skip_locked=True)).all()
    admins = list(db.session.scalars(select(User.id).where(User.role == Role.ADMIN,
                                                           User.is_active)))
    for application in rows:
        application.escalated_at = utcnow()
        application.priority = 2
        for admin_id in admins:
            notify(admin_id, f"{application.reference} is overdue",
                   "The internal processing target has passed.")
        audit.record("application.escalated", target=f"application:{application.id}")
    db.session.commit()
    return len(rows)
