"""Opt-in removal of personal data. Periods are the operator's policy; both default to off.

Closed applications (rejected or completed) older than the period lose their form answers,
comments, check results and document links, so officers can no longer reach the documents and the
citizen may delete them. Decisions (with reasons), status history and the audit log are kept.
Vault documents belong to the citizen and are never deleted here.
"""
from datetime import timedelta

from flask import current_app
from sqlalchemy import delete, func, select

from ..extensions import db
from ..models import (
    Application,
    ApplicationComment,
    ApplicationDocument,
    ApplicationStatus,
    ApplicationStatusHistory,
    DocumentAccessConsent,
    Notification,
    VerificationCheck,
    VerificationReport,
)
from ..models.base import utcnow
from . import audit

CLOSED = (ApplicationStatus.REJECTED, ApplicationStatus.COMPLETED)


def _expired_applications(days: int):
    closed_at = (select(ApplicationStatusHistory.application_id,
                        func.max(ApplicationStatusHistory.created_at).label("at"))
                 .group_by(ApplicationStatusHistory.application_id).subquery())
    return (select(Application)
            .join(closed_at, closed_at.c.application_id == Application.id)
            .where(Application.status.in_(CLOSED), Application.redacted_at.is_(None),
                   closed_at.c.at < utcnow() - timedelta(days=days)))


def run(*, apply: bool = False) -> dict:
    """Returns how many records are due. Changes nothing unless apply is True."""
    closed_days = current_app.config["RETENTION_CLOSED_DAYS"]
    note_days = current_app.config["RETENTION_NOTIFICATION_DAYS"]
    result: dict[str, int] = {"applications": 0, "notifications": 0, "applied": apply}
    if closed_days > 0:
        query = _expired_applications(closed_days)
        if apply:
            query = query.with_for_update(of=Application, skip_locked=True)
        applications = db.session.scalars(query).all()
        result["applications"] = len(applications)
        for application in applications if apply else ():
            _redact(application)
    if note_days > 0:
        old = Notification.created_at < utcnow() - timedelta(days=note_days)
        result["notifications"] = db.session.scalar(
            select(func.count()).select_from(Notification).where(old)) or 0
        if apply:
            db.session.execute(delete(Notification).where(old))
    if apply:
        db.session.commit()
    return result


def _redact(application: Application) -> None:
    application.form_data = {}
    application.redacted_at = utcnow()
    reports = select(VerificationReport.id).where(
        VerificationReport.application_id == application.id)
    db.session.execute(delete(VerificationCheck).where(VerificationCheck.report_id.in_(reports)))
    for model in (ApplicationComment, DocumentAccessConsent, ApplicationDocument):
        db.session.execute(delete(model).where(model.application_id == application.id))
    audit.record("retention.application_redacted", target=f"application:{application.id}")
