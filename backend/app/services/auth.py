import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from ..adapters.mailer import get_mailer
from ..errors import ApiError
from ..extensions import db
from ..models import CitizenProfile, PasswordResetToken, RevokedToken, Role, User
from ..models.base import utcnow
from . import audit

# Used to spend the same hashing time when an email does not exist.
_DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


def find_by_email(email: str) -> User | None:
    return db.session.scalar(select(User).where(User.email == email.strip().lower()))


def new_user(*, email: str, password: str, full_name: str, role: Role) -> User:
    if find_by_email(email):
        raise ApiError(409, "email_taken", "An account with this email already exists.")
    user = User(email=email.strip().lower(), full_name=full_name, role=role)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError as exc:
        db.session.rollback()
        raise ApiError(409, "email_taken", "An account with this email already exists.") from exc
    return user


def register_citizen(*, email: str, password: str, full_name: str) -> User:
    user = new_user(email=email, password=password, full_name=full_name, role=Role.CITIZEN)
    db.session.add(CitizenProfile(user=user))
    audit.record("user.registered", actor_id=user.id, target=f"user:{user.id}")
    db.session.commit()
    return user


def authenticate(email: str, password: str) -> User:
    user = find_by_email(email)
    if user:
        valid = user.check_password(password)
    else:
        check_password_hash(_DUMMY_HASH, password)
        valid = False
    if not user or not valid or not user.is_active:
        audit.record("auth.login_failed", target=f"user:{user.id}" if user else None)
        db.session.commit()
        raise ApiError(401, "invalid_credentials", "Email or password is incorrect.")
    audit.record("auth.login", actor_id=user.id)
    db.session.commit()
    return user


def revoke(jwt_data: dict) -> None:
    """Revoke one token. The unique jti makes concurrent reuse fail."""
    db.session.add(RevokedToken(jti=jwt_data["jti"],
                                expires_at=datetime.fromtimestamp(jwt_data["exp"], UTC)))
    try:
        db.session.flush()
    except IntegrityError as exc:
        db.session.rollback()
        raise ApiError(401, "token_revoked", "Your session has ended. Sign in again.") from exc


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def request_password_reset(email: str) -> None:
    user = find_by_email(email)
    if not user or not user.is_active:
        return
    token = secrets.token_urlsafe(32)
    db.session.add(PasswordResetToken(user_id=user.id, token_hash=_hash(token),
                                      expires_at=utcnow() + timedelta(minutes=30)))
    audit.record("auth.password_reset_requested", target=f"user:{user.id}")
    db.session.commit()
    get_mailer().send_password_reset(user.email, token)


def reset_password(token: str, password: str) -> None:
    row = db.session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash(token))
        .with_for_update())
    if not row or row.used_at or row.expires_at < utcnow():
        raise ApiError(400, "invalid_reset_token", "This reset code is invalid or has expired.")
    user = db.session.get_one(User, row.user_id)
    user.set_password(password)
    user.token_version += 1
    for other in db.session.scalars(select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))):
        other.used_at = utcnow()
    audit.record("auth.password_reset", actor_id=user.id)
    db.session.commit()
