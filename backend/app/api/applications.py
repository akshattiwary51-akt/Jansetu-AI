from flask import Blueprint, jsonify
from flask_jwt_extended import current_user
from sqlalchemy import select

from ..extensions import db
from ..models import (
    Application,
    ApplicationComment,
    ApplicationDecision,
    ApplicationStatusHistory,
    GovernmentService,
    Role,
)
from ..schemas import ApplicationUpdate, AttachDocument, NewApplication, Submit
from ..security.rbac import roles_required
from ..services import applications as service
from ..services.verification import latest_report
from ..services.workflow import EDITABLE
from ..tasks import dispatch_verification
from . import body
from .serializers import document_json

bp = Blueprint("applications", __name__)


def _summary(a: Application, s: GovernmentService) -> dict:
    return {"id": a.id, "reference": a.reference, "status": a.status.value,
            "service_name": s.name, "service_slug": s.slug,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "created_at": a.created_at.isoformat()}


def _detail(a: Application):
    s = db.session.get_one(GovernmentService, a.service_id)
    history = db.session.scalars(select(ApplicationStatusHistory).where(
        ApplicationStatusHistory.application_id == a.id).order_by(ApplicationStatusHistory.id))
    draft = a.status in EDITABLE
    report = latest_report(a.id)
    return jsonify(application={
        **_summary(a, s), "form_data": a.form_data, "form_fields": s.form_fields,
        "required_documents": s.required_documents,
        "documents": [document_json(d) for d in service.attached(a)],
        "missing": service.missing(a) if draft else None,
        "history": [{"status": h.to_status.value, "at": h.created_at.isoformat()}
                    for h in history],
        "decisions": [{"decision": d.decision.value, "reason": d.reason,
                       "at": d.created_at.isoformat()} for d in db.session.scalars(
            select(ApplicationDecision).where(ApplicationDecision.application_id == a.id)
            .order_by(ApplicationDecision.id))],
        "messages": [{"body": c.body, "at": c.created_at.isoformat()}
                     for c in db.session.scalars(select(ApplicationComment).where(
                         ApplicationComment.application_id == a.id,
                         ~ApplicationComment.is_internal).order_by(ApplicationComment.id))],
        # Citizens see completeness only; flags such as shared files are for officers.
        "verification": {"completeness": report.completeness,
                         "missing_documents": report.missing_documents,
                         "checked_at": report.created_at.isoformat()} if report else None,
    })


@bp.get("/applications")
@roles_required(Role.CITIZEN)
def list_applications():
    """Own applications.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    rows = db.session.execute(
        select(Application, GovernmentService)
        .join(GovernmentService, GovernmentService.id == Application.service_id)
        .where(Application.citizen_id == current_user.id).order_by(Application.id.desc()))
    return jsonify(items=[_summary(a, s) for a, s in rows])


@bp.post("/applications")
@roles_required(Role.CITIZEN)
def create():
    """Start a draft (returns the existing draft for the same service).
    ---
    security: [{Bearer: []}]
    responses: {201: {description: Draft}, 404: {description: Unknown service}}
    """
    return _detail(service.create(current_user, body(NewApplication).service_slug)), 201


@bp.get("/applications/<int:application_id>")
@roles_required(Role.CITIZEN)
def get(application_id):
    """Own application with status history.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}, 404: {description: Not found}}
    """
    return _detail(service.owned(current_user, application_id))


@bp.patch("/applications/<int:application_id>")
@roles_required(Role.CITIZEN)
def update(application_id):
    """Save the draft form.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: Saved}, 409: {description: Not editable}}
    """
    data = body(ApplicationUpdate)
    return _detail(service.update_form(current_user, application_id, data.form_data))


@bp.delete("/applications/<int:application_id>")
@roles_required(Role.CITIZEN)
def discard(application_id):
    """Discard a draft.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {204: {description: Discarded}, 409: {description: Already submitted}}
    """
    service.discard(current_user, application_id)
    return "", 204


@bp.post("/applications/<int:application_id>/documents")
@roles_required(Role.CITIZEN)
def attach(application_id):
    """Attach a vault document to a draft. Grants no access until submission.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: Attached}, 404: {description: Not found}}
    """
    data = body(AttachDocument)
    return _detail(service.attach(current_user, application_id, data.document_id))


@bp.delete("/applications/<int:application_id>/documents/<int:document_id>")
@roles_required(Role.CITIZEN)
def detach(application_id, document_id):
    """Remove a document from a draft.
    ---
    security: [{Bearer: []}]
    parameters:
      - {in: path, name: application_id, type: integer, required: true}
      - {in: path, name: document_id, type: integer, required: true}
    responses: {200: {description: Removed}}
    """
    return _detail(service.detach(current_user, application_id, document_id))


@bp.post("/applications/<int:application_id>/submit")
@roles_required(Role.CITIZEN)
def submit(application_id):
    """Submit with explicit consent to share the attached documents.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: Submitted}, 422: {description: Incomplete or no consent}}
    """
    application = service.submit(current_user, application_id, body(Submit).consent)
    dispatch_verification(application.id)
    db.session.refresh(application)
    return _detail(application)
