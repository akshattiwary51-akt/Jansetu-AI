"""Celery entry point: `celery -A worker.celery worker --beat`."""
from celery.signals import task_postrun, task_prerun

from app import create_app
from app.tasks import celery

__all__ = ["celery"]
flask_app = create_app()
_contexts: dict = {}


@task_prerun.connect
def _enter(task_id, **_):
    _contexts[task_id] = flask_app.app_context()
    _contexts[task_id].push()


@task_postrun.connect
def _leave(task_id, **_):
    if context := _contexts.pop(task_id, None):
        context.pop()  # also removes the database session
