import time

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    current_user,
    get_jwt,
    jwt_required,
    set_refresh_cookies,
    unset_jwt_cookies,
)

from ..errors import ApiError
from ..extensions import db, limiter
from ..schemas import Forgot, Login, Register, Reset
from ..services import audit
from ..services import auth as service
from . import body
from .serializers import user_json

bp = Blueprint("auth", __name__)


def _session(user, status=200, signed_in_at=None):
    response = jsonify(access_token=create_access_token(identity=user), user=user_json(user))
    set_refresh_cookies(response, create_refresh_token(
        identity=user, additional_claims={"since": signed_in_at or int(time.time())}))
    return response, status


def _account_key() -> str:
    data = request.get_json(silent=True)
    email = data.get("email") if isinstance(data, dict) else None
    return f"account:{str(email).strip().lower()[:254]}"


@bp.post("/auth/register")
@limiter.limit("5 per minute")
def register():
    """Register a citizen account.
    ---
    parameters: [{in: body, name: body, schema: {type: object, properties: {email: {type: string}, password: {type: string}, full_name: {type: string}}}}]
    responses: {201: {description: Created}, 409: {description: Email taken}, 422: {description: Invalid}}
    """
    data = body(Register)
    return _session(service.register_citizen(**data.model_dump()), 201)


@bp.post("/auth/login")
@limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
# Slows password guessing against one account from many addresses; only failures count.
@limiter.limit("30 per hour", key_func=_account_key,
               deduct_when=lambda response: response.status_code == 401)
def login():
    """Sign in (all roles).
    ---
    parameters: [{in: body, name: body, schema: {type: object, properties: {email: {type: string}, password: {type: string}}}}]
    responses: {200: {description: Signed in}, 401: {description: Bad credentials}}
    """
    data = body(Login)
    return _session(service.authenticate(data.email, data.password))


@bp.post("/auth/refresh")
@limiter.limit("30 per minute")
@jwt_required(refresh=True, locations=["cookies"])
def refresh():
    """Rotate the refresh cookie and issue a new access token.
    ---
    responses: {200: {description: OK}, 401: {description: Session ended}}
    """
    user, claims = current_user, get_jwt()
    limit = current_app.config["SESSION_MAX_DAYS"] * 86400
    if time.time() - claims.get("since", 0) > limit:
        raise ApiError(401, "session_ended", "Your session has ended. Sign in again.")
    service.revoke(claims)
    db.session.commit()
    return _session(user, signed_in_at=claims["since"])


@bp.post("/auth/logout")
@jwt_required(refresh=True, locations=["cookies"])
def logout():
    """Sign out. Ends all sessions of this account.
    ---
    responses: {200: {description: Signed out}}
    """
    service.revoke(get_jwt())
    current_user.token_version += 1  # also invalidates outstanding access tokens
    audit.record("auth.logout", actor_id=current_user.id)
    db.session.commit()
    response = jsonify(message="Signed out")
    unset_jwt_cookies(response)
    return response


@bp.post("/auth/password/forgot")
@limiter.limit("3 per minute")
def forgot():
    """Request password recovery (mock delivery).
    ---
    responses: {202: {description: Accepted}}
    """
    service.request_password_reset(body(Forgot).email)
    return jsonify(message="If an account exists, reset instructions have been issued."), 202


@bp.post("/auth/password/reset")
@limiter.limit("5 per minute")
def reset():
    """Set a new password with a recovery code.
    ---
    responses: {200: {description: Changed}, 400: {description: Invalid code}}
    """
    data = body(Reset)
    service.reset_password(data.token, data.password)
    return jsonify(message="Password changed. Sign in with the new password.")
