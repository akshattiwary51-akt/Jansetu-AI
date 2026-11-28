from flask import Blueprint, jsonify
from flask_jwt_extended import current_user

from ..errors import ApiError
from ..extensions import db
from ..models import Role
from ..schemas import ProfileUpdate
from ..security.rbac import roles_required
from ..services import audit
from . import body
from .serializers import user_json

bp = Blueprint("me", __name__)


@bp.get("/me")
@roles_required()
def get_me():
    """Current user.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}, 401: {description: Not signed in}}
    """
    return jsonify(user=user_json(current_user))


@bp.patch("/me")
@roles_required()
def update_me():
    """Update own profile.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: Updated}, 422: {description: Invalid}}
    """
    changes = body(ProfileUpdate).model_dump(exclude_unset=True)
    if "full_name" in changes:
        current_user.full_name = changes.pop("full_name")
    if changes:
        if current_user.role != Role.CITIZEN:
            raise ApiError(403, "forbidden", "Only citizens have these profile fields.")
        for key, value in changes.items():
            setattr(current_user.citizen_profile, key, value)
    audit.record("user.profile_updated", actor_id=current_user.id)
    db.session.commit()
    return jsonify(user=user_json(current_user))
