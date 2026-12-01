from datetime import timedelta
from functools import wraps

from flask_jwt_extended import current_user, verify_jwt_in_request

from ..errors import ApiError, error_response
from ..extensions import db, jwt
from ..models import RevokedToken, Role, User
from ..models.base import utcnow
from ..services import audit


@jwt.user_identity_loader
def identity(user):
    return str(user.id)


@jwt.additional_claims_loader
def claims(user):
    return {"ver": user.token_version}


@jwt.user_lookup_loader
def lookup(_header, data):
    user = db.session.get(User, int(data["sub"]))
    if not user or not user.is_active or user.token_version != data.get("ver"):
        return None
    return user


@jwt.token_in_blocklist_loader
def is_revoked(_header, data):
    return db.session.query(RevokedToken.id).filter_by(jti=data["jti"]).first() is not None


@jwt.unauthorized_loader
def missing(_reason):
    return error_response(401, "unauthorized", "Sign in to continue.")


@jwt.invalid_token_loader
def invalid(_reason):
    return error_response(401, "invalid_token", "Your session is not valid. Sign in again.")


@jwt.expired_token_loader
def expired(_header, _data):
    return error_response(401, "token_expired", "Your session expired.")


# Two requests may race with one cookie; later than this, a second use means a copied token.
REPLAY_GRACE = timedelta(seconds=10)


@jwt.revoked_token_loader
def revoked(_header, data):
    if data.get("type") == "refresh":
        row = db.session.query(RevokedToken).filter_by(jti=data["jti"]).first()
        user = db.session.get(User, int(data["sub"]))
        if row and user and user.token_version == data.get("ver") \
                and utcnow() - row.created_at > REPLAY_GRACE:
            user.token_version += 1  # ends every session, including the copier's
            audit.record("auth.refresh_reuse", target=f"user:{user.id}")
            db.session.commit()
    return error_response(401, "token_revoked", "Your session has ended. Sign in again.")


@jwt.user_lookup_error_loader
def no_user(_header, _data):
    return error_response(401, "session_ended", "Your session has ended. Sign in again.")


def roles_required(*roles: Role):
    """Role comes from the database row, never from the client or token."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            # Only the Authorization header is accepted here, never cookies.
            verify_jwt_in_request(locations=["headers"])
            if roles and current_user.role not in roles:
                raise ApiError(403, "forbidden", "You do not have access to this resource.")
            return view(*args, **kwargs)

        return wrapper

    return decorator
