from ..extensions import db
from .base import Base, enum_type, fk, utcnow
from .enums import ApplicationStatus, CheckStatus, Decision, DocumentStatus


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        db.CheckConstraint("status <> 'VERIFIED' OR verified_by_id IS NOT NULL",
                           name="verified_needs_verifier"),
        db.UniqueConstraint("citizen_id", "sha256", name="uq_document_per_citizen"),
    )
    citizen_id = fk("users.id")
    category = db.mapped_column(db.String(40), nullable=False)
    filename = db.mapped_column(db.String(255), nullable=False)
    mime_type = db.mapped_column(db.String(100), nullable=False)
    size_bytes = db.mapped_column(db.Integer, nullable=False)
    sha256 = db.mapped_column(db.String(64), nullable=False)
    object_key = db.mapped_column(db.String(300), nullable=False, unique=True)
    status = db.mapped_column(enum_type(DocumentStatus, "document_status"), nullable=False,
                              default=DocumentStatus.UPLOADED)
    extracted_fields = db.mapped_column(db.JSON, nullable=False, default=dict)
    expires_on = db.mapped_column(db.Date)
    verified_by_id = fk("users.id", nullable=True)


class Application(Base):
    __tablename__ = "applications"
    reference = db.mapped_column(db.String(20), nullable=False, unique=True)
    citizen_id = fk("users.id")
    service_id = fk("government_services.id")
    department_id = fk("departments.id")
    policy_id = fk("service_policies.id")
    status = db.mapped_column(enum_type(ApplicationStatus, "application_status"), nullable=False,
                              default=ApplicationStatus.DRAFT, index=True)
    priority = db.mapped_column(db.SmallInteger, nullable=False, default=0)
    form_data = db.mapped_column(db.JSON, nullable=False, default=dict)
    submitted_at = db.mapped_column(db.DateTime(timezone=True))
    deadline_at = db.mapped_column(db.DateTime(timezone=True), index=True)
    escalated_at = db.mapped_column(db.DateTime(timezone=True))
    is_simulated = db.mapped_column(db.Boolean, nullable=False, default=False,
                                    server_default="false")
    verify_attempts = db.mapped_column(db.SmallInteger, nullable=False, default=0,
                                       server_default="0")
    redacted_at = db.mapped_column(db.DateTime(timezone=True))  # personal data removed


class DocumentAccessConsent(Base):
    __tablename__ = "document_access_consents"
    __table_args__ = (db.UniqueConstraint("document_id", "application_id", name="uq_consent"),)
    document_id = fk("documents.id", ondelete="CASCADE")
    application_id = fk("applications.id", ondelete="CASCADE")
    granted_at = db.mapped_column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    revoked_at = db.mapped_column(db.DateTime(timezone=True))


class ApplicationDocument(Base):
    __tablename__ = "application_documents"
    __table_args__ = (db.UniqueConstraint("application_id", "document_id", name="uq_app_doc"),)
    application_id = fk("applications.id", ondelete="CASCADE")
    document_id = fk("documents.id")


class VerificationReport(Base):
    __tablename__ = "verification_reports"
    application_id = fk("applications.id", ondelete="CASCADE")
    completeness = db.mapped_column(db.String(20), nullable=False)
    recommended_action = db.mapped_column(db.String(100), nullable=False)
    missing_documents = db.mapped_column(db.JSON, nullable=False, default=list)


class VerificationCheck(Base):
    __tablename__ = "verification_checks"
    report_id = fk("verification_reports.id", ondelete="CASCADE")
    name = db.mapped_column(db.String(120), nullable=False)
    status = db.mapped_column(enum_type(CheckStatus, "check_status"), nullable=False)
    reason = db.mapped_column(db.String(500), nullable=False)


class OfficerAssignment(Base):
    __tablename__ = "officer_assignments"
    application_id = fk("applications.id", ondelete="CASCADE")
    officer_id = fk("users.id")
    unassigned_at = db.mapped_column(db.DateTime(timezone=True))


class ApplicationComment(Base):
    __tablename__ = "application_comments"
    application_id = fk("applications.id", ondelete="CASCADE")
    author_id = fk("users.id")
    body = db.mapped_column(db.Text, nullable=False)
    is_internal = db.mapped_column(db.Boolean, nullable=False, default=True)


class ApplicationDecision(Base):
    __tablename__ = "application_decisions"
    application_id = fk("applications.id")
    officer_id = fk("users.id")
    decision = db.mapped_column(enum_type(Decision, "decision"), nullable=False)
    reason = db.mapped_column(db.Text, nullable=False)
    report_id = fk("verification_reports.id", nullable=True)  # what the officer was shown


class ApplicationStatusHistory(Base):
    __tablename__ = "application_status_history"
    application_id = fk("applications.id", ondelete="CASCADE")
    from_status = db.mapped_column(enum_type(ApplicationStatus, "from_status"))
    to_status = db.mapped_column(enum_type(ApplicationStatus, "to_status"), nullable=False)
    actor_id = fk("users.id", nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    user_id = fk("users.id", ondelete="CASCADE")
    title = db.mapped_column(db.String(150), nullable=False)
    body = db.mapped_column(db.String(500), nullable=False)
    read_at = db.mapped_column(db.DateTime(timezone=True))
