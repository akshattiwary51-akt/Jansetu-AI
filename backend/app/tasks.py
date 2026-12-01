"""Celery tasks. The web process only sends them; `worker.py` runs them."""
import logging

from celery import Celery
from flask import current_app
from sqlalchemy import delete

from .extensions import db
from .models import RevokedToken
from .models.base import utcnow
from .services import processing, retention

log = logging.getLogger(__name__)
celery = Celery("jansetu")
celery.conf.update(
    task_ignore_result=True,
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 5},
    beat_schedule={
        "purge-revoked-tokens": {"task": "purge_tokens", "schedule": 3600.0},
        "requeue-waiting": {"task": "requeue_waiting", "schedule": 60.0},
        "escalate-overdue": {"task": "escalate_overdue", "schedule": 300.0},
        "apply-retention": {"task": "apply_retention", "schedule": 86400.0},
    })


@celery.task(name="verify_application", acks_late=True, time_limit=300)
def verify_application(application_id: int):
    processing.verify_application(application_id)


@celery.task(name="requeue_waiting")
def requeue_waiting():
    for application_id in processing.waiting_ids():
        verify_application.delay(application_id)


@celery.task(name="escalate_overdue")
def escalate_overdue():
    processing.escalate_overdue()


@celery.task(name="purge_tokens")
def purge_tokens():
    db.session.execute(delete(RevokedToken).where(RevokedToken.expires_at < utcnow()))
    db.session.commit()


@celery.task(name="apply_retention")
def apply_retention():
    result = retention.run(apply=True)  # does nothing while both periods are 0
    log.info("Retention: %s", result)


def dispatch_verification(application_id: int) -> None:
    """Call after commit. A failure here leaves the application for the sweep to pick up."""
    try:
        if current_app.config["TASKS_MODE"] == "inline":
            processing.verify_application(application_id)
        else:
            verify_application.apply_async(args=[application_id], retry=False)
    except Exception:
        db.session.rollback()
        log.exception("Could not start verification for application %s", application_id)


__all__ = ["celery", "dispatch_verification"]
