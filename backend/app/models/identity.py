from werkzeug.security import check_password_hash, generate_password_hash

from ..extensions import db
from .base import Base, enum_type, fk
from .enums import Role


class User(Base):
    __tablename__ = "users"
    email = db.mapped_column(db.String(254), nullable=False, unique=True)
    password_hash = db.mapped_column(db.String(255), nullable=False)
    full_name = db.mapped_column(db.String(120), nullable=False)
    role = db.mapped_column(enum_type(Role, "role"), nullable=False, index=True)
    is_active = db.mapped_column(db.Boolean, nullable=False, default=True)
    token_version = db.mapped_column(db.Integer, nullable=False, default=0)

    citizen_profile = db.relationship("CitizenProfile", uselist=False, back_populates="user")
    officer_profile = db.relationship("OfficerProfile", uselist=False, back_populates="user")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class CitizenProfile(Base):
    __tablename__ = "citizen_profiles"
    user_id = fk("users.id", unique=True, ondelete="CASCADE")
    phone = db.mapped_column(db.String(20))
    address = db.mapped_column(db.String(500))
    date_of_birth = db.mapped_column(db.Date)
    preferred_language = db.mapped_column(db.String(8), nullable=False, default="en")
    user = db.relationship("User", back_populates="citizen_profile")


class Department(Base):
    __tablename__ = "departments"
    code = db.mapped_column(db.String(20), nullable=False, unique=True)
    name = db.mapped_column(db.String(120), nullable=False)


class OfficerProfile(Base):
    __tablename__ = "officer_profiles"
    user_id = fk("users.id", unique=True, ondelete="CASCADE")
    department_id = fk("departments.id")
    employee_code = db.mapped_column(db.String(30), nullable=False, unique=True)
    user = db.relationship("User", back_populates="officer_profile")
    department = db.relationship("Department")


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"
    jti = db.mapped_column(db.String(36), nullable=False, unique=True)
    expires_at = db.mapped_column(db.DateTime(timezone=True), nullable=False, index=True)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    user_id = fk("users.id", ondelete="CASCADE")
    token_hash = db.mapped_column(db.String(64), nullable=False, unique=True)
    expires_at = db.mapped_column(db.DateTime(timezone=True), nullable=False)
    used_at = db.mapped_column(db.DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    actor_id = fk("users.id", nullable=True)
    action = db.mapped_column(db.String(60), nullable=False, index=True)
    target = db.mapped_column(db.String(120))
    ip_address = db.mapped_column(db.String(45))
    details = db.mapped_column(db.JSON, nullable=False, default=dict)
