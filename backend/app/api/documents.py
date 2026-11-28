from io import BytesIO

from flask import Blueprint, jsonify, request, send_file
from flask_jwt_extended import current_user
from sqlalchemy import select

from ..adapters.storage import get_storage
from ..errors import ApiError
from ..extensions import db, limiter
from ..models import Application, Document, DocumentAccessConsent, Role
from ..schemas import Confirm, DocumentMeta
from ..security.rbac import roles_required
from ..services import audit
from ..services import documents as service
from ..services.applications import set_consent
from . import body
from .serializers import document_json

bp = Blueprint("documents", __name__)


@bp.get("/documents")
@roles_required(Role.CITIZEN)
def list_documents():
    """Own documents.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    rows = db.session.scalars(select(Document).where(Document.citizen_id == current_user.id)
                              .order_by(Document.id.desc()))
    return jsonify(items=[document_json(d) for d in rows])


@bp.post("/documents")
@limiter.limit("20 per minute")
@roles_required(Role.CITIZEN)
def upload():
    """Upload a PDF, PNG or JPEG (10 MB). Status is UPLOADED, never verified.
    ---
    security: [{Bearer: []}]
    consumes: [multipart/form-data]
    parameters:
      - {in: formData, name: file, type: file, required: true}
      - {in: formData, name: category, type: string, required: true}
      - {in: formData, name: expires_on, type: string, format: date}
    responses: {201: {description: Stored}, 409: {description: Duplicate}, 415: {description: Type}}
    """
    file = request.files.get("file")
    if not file:
        raise ApiError(422, "missing_file", "Choose a file to upload.")
    fields = {k: v for k, v in request.form.items() if v != ""}
    meta = DocumentMeta.model_validate(fields)
    document = service.upload(current_user, file, meta.category, meta.expires_on)
    return jsonify(document=document_json(document)), 201


@bp.get("/documents/<int:document_id>/content")
@roles_required(Role.CITIZEN, Role.OFFICER)
def content(document_id):
    """File bytes. Owner, or an officer with live consent in their department.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {200: {description: File}, 404: {description: Not found or not permitted}}
    """
    document = service.get_viewable(current_user, document_id)
    data = get_storage().get(document.object_key)
    audit.record("document.viewed", actor_id=current_user.id, target=f"document:{document.id}")
    db.session.commit()
    response = send_file(BytesIO(data), mimetype=document.mime_type, as_attachment=True,
                         download_name=document.filename)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "sandbox"
    return response


def _with_text(document):
    data = document_json(document)
    if data["extraction"]:
        data["extraction"]["text"] = document.extracted_fields.get("text", "")
    return jsonify(document=data)


@bp.post("/documents/<int:document_id>/extract")
@limiter.limit("10 per minute")
@roles_required(Role.CITIZEN)
def extract(document_id):
    """Read text from an own document (OCR). Does not establish authenticity.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {200: {description: Extracted}, 422: {description: Unreadable}}
    """
    return _with_text(service.extract(current_user, document_id))


@bp.get("/documents/<int:document_id>/extraction")
@roles_required(Role.CITIZEN)
def extraction(document_id):
    """Extracted text and fields of an own document.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    return _with_text(service.owned(current_user, document_id))


@bp.post("/documents/<int:document_id>/confirm")
@roles_required(Role.CITIZEN)
def confirm(document_id):
    """Citizen confirms or corrects extracted fields.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {200: {description: Confirmed}, 409: {description: Locked or not extracted}}
    """
    fields = body(Confirm).fields.model_dump(mode="json", exclude_none=True)
    return _with_text(service.confirm(current_user, document_id, fields))


@bp.delete("/documents/<int:document_id>")
@roles_required(Role.CITIZEN)
def delete(document_id):
    """Delete an own document that no submitted application uses.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {204: {description: Deleted}, 409: {description: In use}}
    """
    service.delete(current_user, document_id)
    return "", 204


def _consent_json(consent, filename, reference):
    return {"id": consent.id, "document_id": consent.document_id, "filename": filename,
            "application_id": consent.application_id, "reference": reference,
            "granted_at": consent.granted_at.isoformat(),
            "revoked_at": consent.revoked_at.isoformat() if consent.revoked_at else None}


@bp.get("/consents")
@roles_required(Role.CITIZEN)
def consents():
    """Who may see which of your documents.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    rows = db.session.execute(
        select(DocumentAccessConsent, Document.filename, Application.reference)
        .join(Document, Document.id == DocumentAccessConsent.document_id)
        .join(Application, Application.id == DocumentAccessConsent.application_id)
        .where(Document.citizen_id == current_user.id)
        .order_by(DocumentAccessConsent.id.desc()))
    return jsonify(items=[_consent_json(*row) for row in rows])


@bp.post("/consents/<int:consent_id>/<any(grant, revoke):action>")
@roles_required(Role.CITIZEN)
def change_consent(consent_id, action):
    """Grant again or revoke.
    ---
    security: [{Bearer: []}]
    parameters:
      - {in: path, name: consent_id, type: integer, required: true}
      - {in: path, name: action, type: string, enum: [grant, revoke], required: true}
    responses: {200: {description: OK}, 404: {description: Not found}}
    """
    consent = set_consent(current_user, consent_id, granted=action == "grant")
    return jsonify(id=consent.id, active=consent.revoked_at is None)
