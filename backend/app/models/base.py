from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import Enum

from ..extensions import db


def utcnow() -> datetime:
    return datetime.now(UTC)


def enum_type(cls: type[StrEnum], name: str) -> Enum:
    """VARCHAR plus CHECK constraint: easier to migrate than native PG enums."""
    return Enum(cls, name=name, native_enum=False, create_constraint=True, length=32,
                values_callable=lambda c: [m.value for m in c])


def fk(target: str, *, nullable: bool = False, ondelete: str = "RESTRICT", **kw):
    return db.mapped_column(db.ForeignKey(target, ondelete=ondelete), nullable=nullable,
                            index=not kw.get("unique", False), **kw)


class Base(db.Model):  # type: ignore[name-defined]  # Flask-SQLAlchemy
    __abstract__ = True
    id = db.mapped_column(db.Integer, primary_key=True)
    created_at = db.mapped_column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.mapped_column(db.DateTime(timezone=True), nullable=False, default=utcnow,
                                  onupdate=utcnow)
