from typing import TYPE_CHECKING

from sqlalchemy.orm import Mapped, relationship

from ..extensions import db
from .base import Base, fk

if TYPE_CHECKING:
    from .identity import Department


class GovernmentService(Base):
    __tablename__ = "government_services"
    slug = db.mapped_column(db.String(80), nullable=False, unique=True)
    name = db.mapped_column(db.String(150), nullable=False)
    description = db.mapped_column(db.Text, nullable=False)
    department_id = fk("departments.id")
    jurisdiction = db.mapped_column(db.String(120), nullable=False)
    eligibility = db.mapped_column(db.JSON, nullable=False, default=list)
    required_documents = db.mapped_column(db.JSON, nullable=False, default=list)
    instructions = db.mapped_column(db.Text, nullable=False)
    processing_stages = db.mapped_column(db.JSON, nullable=False, default=list)
    form_fields = db.mapped_column(db.JSON, nullable=False, default=list, server_default="[]")
    fee_amount = db.mapped_column(db.Numeric(10, 2))  # NULL = not officially documented
    fee_source = db.mapped_column(db.String(300))
    processing_target_days = db.mapped_column(db.Integer)  # internal target, not a legal deadline
    is_sample = db.mapped_column(db.Boolean, nullable=False, default=True)
    is_active = db.mapped_column(db.Boolean, nullable=False, default=True)
    department: Mapped["Department"] = relationship("Department")
    policies: Mapped[list["ServicePolicy"]] = relationship(
        "ServicePolicy", order_by="ServicePolicy.version")


class ServicePolicy(Base):
    __tablename__ = "service_policies"
    __table_args__ = (db.UniqueConstraint("service_id", "version", name="uq_policy_version"),)
    service_id = fk("government_services.id")
    version = db.mapped_column(db.Integer, nullable=False)
    title = db.mapped_column(db.String(200), nullable=False)
    source = db.mapped_column(db.String(300), nullable=False)
    effective_from = db.mapped_column(db.Date)


class EligibilityRule(Base):
    __tablename__ = "eligibility_rules"
    service_id = fk("government_services.id")
    policy_id = fk("service_policies.id")
    field = db.mapped_column(db.String(60), nullable=False)
    operator = db.mapped_column(db.String(20), nullable=False)
    value = db.mapped_column(db.JSON, nullable=False)
    message = db.mapped_column(db.String(300), nullable=False)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (db.UniqueConstraint("title", "version", name="uq_knowledge_version"),)
    department_id = fk("departments.id")
    service_id = fk("government_services.id", nullable=True)
    uploaded_by_id = fk("users.id")
    title = db.mapped_column(db.String(200), nullable=False)
    version = db.mapped_column(db.Integer, nullable=False)
    sha256 = db.mapped_column(db.String(64), nullable=False, unique=True)
    object_key = db.mapped_column(db.String(300), nullable=False, unique=True)
    filename = db.mapped_column(db.String(255), nullable=False, server_default="")
    page_count = db.mapped_column(db.Integer, nullable=False, server_default="0")
    is_sample = db.mapped_column(db.Boolean, nullable=False, default=False, server_default="false")
    is_active = db.mapped_column(db.Boolean, nullable=False, default=True, server_default="true")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk", order_by="KnowledgeChunk.position")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    document_id = fk("knowledge_documents.id", ondelete="CASCADE")
    position = db.mapped_column(db.Integer, nullable=False)
    page = db.mapped_column(db.Integer, nullable=False)
    section = db.mapped_column(db.String(200))
    text = db.mapped_column(db.Text, nullable=False)
    flagged = db.mapped_column(db.Boolean, nullable=False, default=False)
