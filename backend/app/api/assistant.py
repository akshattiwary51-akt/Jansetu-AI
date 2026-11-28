from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user
from sqlalchemy import select

from ..errors import ApiError
from ..extensions import db, limiter
from ..models import Department, GovernmentService, KnowledgeDocument, Role
from ..schemas import AssistantMessage, KnowledgeMeta, KnowledgeStatus
from ..security.rbac import roles_required
from ..services import assistant, audit, knowledge
from . import body

bp = Blueprint("assistant", __name__)


@bp.post("/assistant/messages")
@limiter.limit("30 per minute")
@roles_required(Role.CITIZEN)
def message():
    """Ask the assistant. Conversation state travels in `context`; nothing is stored.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: Reply with sources}}
    """
    data = body(AssistantMessage)
    return jsonify(assistant.respond(current_user, data.message, data.language,
                                     data.context.model_dump(exclude_none=True)))


def _json(d: KnowledgeDocument, current: set[int]) -> dict:
    return {"id": d.id, "title": d.title, "version": d.version, "filename": d.filename,
            "pages": d.page_count, "chunks": len(d.chunks),
            "flagged": sum(c.flagged for c in d.chunks), "is_active": d.is_active,
            "is_sample": d.is_sample, "in_use": d.id in current}


@bp.get("/admin/knowledge-documents")
@roles_required(Role.ADMIN)
def list_documents():
    """All policy documents and versions.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    current = {d.id for d in knowledge.current_documents()}
    rows = db.session.scalars(select(KnowledgeDocument).order_by(
        KnowledgeDocument.title, KnowledgeDocument.version.desc()))
    return jsonify(items=[_json(d, current) for d in rows])


@bp.post("/admin/knowledge-documents")
@limiter.limit("20 per minute")
@roles_required(Role.ADMIN)
def upload():
    """Upload a policy PDF. A repeated title creates a new version.
    ---
    security: [{Bearer: []}]
    consumes: [multipart/form-data]
    parameters:
      - {in: formData, name: file, type: file, required: true}
      - {in: formData, name: title, type: string, required: true}
      - {in: formData, name: department_id, type: integer, required: true}
      - {in: formData, name: service_slug, type: string}
    responses: {201: {description: Indexed}, 409: {description: Duplicate}}
    """
    file = request.files.get("file")
    if not file:
        raise ApiError(422, "missing_file", "Choose a PDF to upload.")
    meta = KnowledgeMeta.model_validate({k: v for k, v in request.form.items() if v != ""})
    if not db.session.get(Department, meta.department_id):
        raise ApiError(422, "unknown_department", "Department not found.")
    service_id = None
    if meta.service_slug:
        service = db.session.scalar(select(GovernmentService).where(
            GovernmentService.slug == meta.service_slug))
        if not service or service.department_id != meta.department_id:
            raise ApiError(422, "unknown_service", "That service is not in this department.")
        service_id = service.id
    data = file.stream.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise ApiError(413, "file_too_large", "The file is larger than 10 MB.")
    document = knowledge.ingest(current_user, data, filename=file.filename or "policy.pdf",
                                title=meta.title, department_id=meta.department_id,
                                service_id=service_id)
    return jsonify(document=_json(document, {document.id})), 201


@bp.patch("/admin/knowledge-documents/<int:document_id>")
@roles_required(Role.ADMIN)
def set_status(document_id):
    """Withdraw or restore a document version.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: document_id, type: integer, required: true}]
    responses: {200: {description: Updated}, 404: {description: Not found}}
    """
    data = body(KnowledgeStatus)
    document = db.session.get(KnowledgeDocument, document_id)
    if not document:
        raise ApiError(404, "not_found", "Document not found.")
    document.is_active = data.is_active
    audit.record("knowledge.status", actor_id=current_user.id,
                 target=f"knowledge:{document.id}", is_active=data.is_active)
    db.session.commit()
    return jsonify(document=_json(document, {d.id for d in knowledge.current_documents()}))
