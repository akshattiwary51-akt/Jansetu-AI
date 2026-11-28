from flask import Blueprint, jsonify
from flask_jwt_extended import current_user
from sqlalchemy import func, select, update

from ..extensions import db
from ..models import Notification
from ..models.base import utcnow
from ..security.rbac import roles_required

bp = Blueprint("notifications", __name__)


@bp.get("/notifications")
@roles_required()
def list_notifications():
    """Own notifications, newest first.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    mine = Notification.user_id == current_user.id
    rows = db.session.scalars(select(Notification).where(mine)
                              .order_by(Notification.id.desc()).limit(100))
    unread = db.session.scalar(select(func.count()).select_from(Notification)
                               .where(mine, Notification.read_at.is_(None)))
    return jsonify(unread=unread, items=[
        {"id": n.id, "title": n.title, "body": n.body, "created_at": n.created_at.isoformat(),
         "read": n.read_at is not None} for n in rows])


@bp.post("/notifications/read-all")
@roles_required()
def read_all():
    """Mark own notifications as read.
    ---
    security: [{Bearer: []}]
    responses: {204: {description: Done}}
    """
    db.session.execute(update(Notification).where(
        Notification.user_id == current_user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow()))
    db.session.commit()
    return "", 204
