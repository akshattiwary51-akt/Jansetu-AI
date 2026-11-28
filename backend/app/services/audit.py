from flask import has_request_context, request

from ..extensions import db
from ..models import AuditLog


def record(action: str, *, actor_id: int | None = None, target: str | None = None, **details):
    """Add an audit row to the current transaction. Never pass passwords or tokens."""
    ip = request.remote_addr if has_request_context() else None
    db.session.add(AuditLog(action=action, actor_id=actor_id, target=target, ip_address=ip,
                            details=details))
