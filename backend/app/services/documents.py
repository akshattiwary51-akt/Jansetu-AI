import hashlib
import threading
import uuid
from datetime import date

from flask import current_app
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from ..adapters.ocr import OcrError
from ..adapters.scanner import get_scanner
from ..adapters.storage import get_storage
from ..errors import ApiError
from ..extensions import db
from ..models import (
    Application,
    ApplicationDocument,
    ApplicationStatus,
    Document,
    DocumentAccessConsent,
    DocumentStatus,
    User,
)
from . import ai, audit, extraction
from .workflow import EDITABLE

# The type is decided by file content, never by the client's filename or Content-Type.
SIGNATURES = {b"%PDF-": ("application/pdf", ".pdf"), b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
              b"\xff\xd8\xff": ("image/jpeg", ".jpg")}


# Per web process: reading files may not occupy every request thread.
_readers = threading.BoundedSemaphore(2)


def _clean_name(name: str, extension: str) -> str:
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable()).strip(". ")
    return (name or f"document{extension}")[-200:]


def upload(citizen: User, file: FileStorage, category: str, expires_on: date | None) -> Document:
    limit = current_app.config["MAX_DOCUMENT_BYTES"]
    data = file.stream.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "file_too_large", "The file is larger than 10 MB.")
    kind = next((v for magic, v in SIGNATURES.items() if data.startswith(magic)), None)
    if not kind:
        raise ApiError(415, "unsupported_file", "Upload a PDF, PNG or JPEG file.")
    mime, extension = kind
    digest = hashlib.sha256(data).hexdigest()
    duplicate = ApiError(409, "duplicate_document", "You have already uploaded this file.")
    if db.session.scalar(select(Document.id).where(Document.citizen_id == citizen.id,
                                                   Document.sha256 == digest)):
        raise duplicate
    count = db.session.scalar(select(func.count()).where(Document.citizen_id == citizen.id))
    if count >= current_app.config["MAX_DOCUMENTS_PER_CITIZEN"]:
        raise ApiError(409, "vault_full", "Your vault is full. Delete a document first.")
    if not get_scanner().scan(data):
        audit.record("document.rejected_by_scanner", actor_id=citizen.id)
        db.session.commit()
        raise ApiError(422, "file_rejected", "The file failed the security scan.")

    document = Document(citizen_id=citizen.id, category=category,
                        filename=_clean_name(file.filename or "", extension), mime_type=mime,
                        size_bytes=len(data), sha256=digest, expires_on=expires_on,
                        object_key=f"documents/{citizen.id}/{uuid.uuid4().hex}{extension}")
    key = document.object_key
    get_storage().put(key, data, mime)
    try:
        db.session.add(document)
        db.session.flush()
        audit.record("document.uploaded", actor_id=citizen.id, target=f"document:{document.id}")
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        get_storage().delete(key)
        raise duplicate from exc
    except Exception:
        db.session.rollback()
        get_storage().delete(key)
        raise
    return document


def _may_view(user: User, document: Document) -> bool:
    if user.role == "CITIZEN":
        return document.citizen_id == user.id
    if user.role == "OFFICER" and user.officer_profile:
        # Needs live consent for an attached document on a submitted application of own department.
        return db.session.scalar(
            select(DocumentAccessConsent.id)
            .join(Application, Application.id == DocumentAccessConsent.application_id)
            .join(ApplicationDocument,
                  (ApplicationDocument.application_id == Application.id)
                  & (ApplicationDocument.document_id == DocumentAccessConsent.document_id))
            .where(DocumentAccessConsent.document_id == document.id,
                   DocumentAccessConsent.revoked_at.is_(None),
                   Application.status != ApplicationStatus.DRAFT,
                   Application.department_id == user.officer_profile.department_id)
            .limit(1)) is not None
    return False  # administrators have no access to citizen documents


def get_viewable(user: User, document_id: int) -> Document:
    document = db.session.get(Document, document_id)
    if not document or not _may_view(user, document):
        if document:
            audit.record("document.access_denied", actor_id=user.id,
                         target=f"document:{document_id}")
            db.session.commit()
        # Same answer whether it does not exist or is not yours.
        raise ApiError(404, "not_found", "Document not found.")
    return document


def owned(citizen: User, document_id: int, *, lock: bool = False) -> Document:
    query = select(Document).where(Document.id == document_id, Document.citizen_id == citizen.id)
    document = db.session.scalar(query.with_for_update() if lock else query)
    if not document:
        raise ApiError(404, "not_found", "Document not found.")
    return document


def _editable(citizen: User, document_id: int) -> Document:
    """Extraction data must not change once an officer may be relying on it."""
    document = owned(citizen, document_id, lock=True)
    submitted = db.session.scalar(
        select(ApplicationDocument.id)
        .join(Application, Application.id == ApplicationDocument.application_id)
        .where(ApplicationDocument.document_id == document.id,
               Application.status.notin_(EDITABLE)).limit(1))
    if submitted or document.status in (DocumentStatus.VERIFIED, DocumentStatus.REJECTED):
        raise ApiError(409, "document_locked",
                       "This document is part of a submitted application and cannot change.")
    return document


def extract(citizen: User, document_id: int) -> Document:
    document = _editable(citizen, document_id)
    if not _readers.acquire(timeout=5):
        raise ApiError(503, "busy", "Document reading is busy. Try again in a minute.")
    try:
        result = ai.ocr().read(get_storage().get(document.object_key), document.mime_type)
    except OcrError as exc:
        raise ApiError(422, "extraction_failed", str(exc)) from exc
    finally:
        _readers.release()
    if not result.text.strip():
        raise ApiError(422, "no_text", "No readable text was found in this document.")
    document.extracted_fields = {
        "ocr": extraction.extract_fields(result.text), "confirmed": None,
        "suggested_category": extraction.suggest_category(result.text),
        "engine": result.engine, "truncated": result.truncated,
        "text": extraction.mask_numbers(result.text)[:5000]}
    document.status = DocumentStatus.EXTRACTED
    audit.record("document.extracted", actor_id=citizen.id, target=f"document:{document.id}")
    db.session.commit()
    return document


def confirm(citizen: User, document_id: int, fields: dict) -> Document:
    """The citizen's statement that the values are right. It is not verification."""
    document = _editable(citizen, document_id)
    if document.status == DocumentStatus.UPLOADED:
        raise ApiError(409, "not_extracted", "Read the document before confirming its details.")
    document.extracted_fields = {**document.extracted_fields, "confirmed": fields}
    document.status = DocumentStatus.CITIZEN_CONFIRMED
    audit.record("document.confirmed", actor_id=citizen.id, target=f"document:{document.id}")
    db.session.commit()
    return document


def delete(citizen: User, document_id: int) -> None:
    document = owned(citizen, document_id, lock=True)
    links = db.session.execute(
        select(ApplicationDocument, Application.status)
        .join(Application, Application.id == ApplicationDocument.application_id)
        .where(ApplicationDocument.document_id == document.id)).all()
    if any(status != ApplicationStatus.DRAFT for _, status in links):
        raise ApiError(409, "document_in_use",
                       "This document belongs to a submitted application. "
                       "You can revoke access to it instead.")
    for link, _ in links:
        db.session.delete(link)
    key = document.object_key
    audit.record("document.deleted", actor_id=citizen.id, target=f"document:{document.id}")
    db.session.flush()
    db.session.delete(document)
    db.session.commit()
    get_storage().delete(key)
