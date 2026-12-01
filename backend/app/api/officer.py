"""Officer workspace, always scoped to the officer's own department."""
from datetime import UTC, date, datetime, time, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user
from sqlalchemy import func, select

from ..errors import ApiError
from ..extensions import db
from ..models import (
    Application,
    ApplicationComment,
    ApplicationDecision,
    ApplicationStatus,
    ApplicationStatusHistory,
    DocumentAccessConsent,
    GovernmentService,
    OfficerAssignment,
    Role,
    User,
    VerificationReport,
)
from ..schemas import Assign, Comment, MakeDecision, Priority
from ..security.rbac import roles_required
from ..services import audit
from ..services import officer as service
from ..services.analytics import workload
from ..services.applications import attached
from ..services.verification import latest_report, report_json
from . import body, page_args

bp = Blueprint("officer", __name__)


def _scope():
    return (select(Application, GovernmentService)
            .join(GovernmentService, GovernmentService.id == Application.service_id)
            .where(Application.department_id == service.department_of(current_user),
                   Application.status != ApplicationStatus.DRAFT, ~Application.is_simulated))


def _assigned_to(officer_id):
    return select(OfficerAssignment.application_id).where(
        OfficerAssignment.officer_id == officer_id, OfficerAssignment.unassigned_at.is_(None))


def _date_arg(name):
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise ApiError(422, "invalid_date", "Dates are YYYY-MM-DD.") from None


def _summaries(rows) -> list[dict]:
    """Queue entries with two extra queries in total, however long the page is."""
    ids = [a.id for a, _ in rows]
    newest = (select(func.max(VerificationReport.id))
              .where(VerificationReport.application_id.in_(ids))
              .group_by(VerificationReport.application_id))
    reports = {r.application_id: r for r in db.session.scalars(
        select(VerificationReport).where(VerificationReport.id.in_(newest)))}
    assignees = {application_id: (officer_id, name) for application_id, officer_id, name in
                 db.session.execute(
                     select(OfficerAssignment.application_id, User.id, User.full_name)
                     .join(User, User.id == OfficerAssignment.officer_id)
                     .where(OfficerAssignment.application_id.in_(ids),
                            OfficerAssignment.unassigned_at.is_(None)))}
    result = []
    for a, s in rows:
        report = reports.get(a.id)
        officer_id, name = assignees.get(a.id, (None, None))
        result.append({
            "id": a.id, "reference": a.reference, "service_name": s.name,
            "status": a.status.value, "priority": a.priority,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "deadline_at": a.deadline_at.isoformat() if a.deadline_at else None,
            "escalated": a.escalated_at is not None,
            "assigned_to_me": officer_id == current_user.id, "assigned_to": name,
            "completeness": report.completeness if report else None,
            "missing_documents": report.missing_documents if report else [],
            "service_slug": s.slug, "redacted": a.redacted_at is not None})
    return result


@bp.get("/officer/summary")
@roles_required(Role.OFFICER)
def summary():
    """Counts and workload for own department.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    department = service.department_of(current_user)
    counts = dict(db.session.execute(
        select(Application.status, func.count()).where(
            Application.department_id == department, Application.status != "DRAFT",
            ~Application.is_simulated).group_by(Application.status)).all())
    services = db.session.execute(select(GovernmentService.slug, GovernmentService.name).where(
        GovernmentService.department_id == department).order_by(GovernmentService.name))
    return jsonify(counts={s.value: c for s, c in counts.items()},
                   workload=workload(department),
                   services=[{"slug": s, "name": n} for s, n in services])


@bp.get("/officer/applications")
@roles_required(Role.OFFICER)
def queue():
    """Submitted applications of own department, most urgent first.
    ---
    security: [{Bearer: []}]
    parameters:
      - {in: query, name: status, type: string}
      - {in: query, name: service, type: string}
      - {in: query, name: assigned, type: string, enum: [me, none]}
      - {in: query, name: from, type: string, format: date}
      - {in: query, name: to, type: string, format: date}
    responses: {200: {description: OK}}
    """
    page, size = page_args()
    query = _scope()
    if status := request.args.get("status"):
        if status not in ApplicationStatus.__members__:
            raise ApiError(422, "invalid_status", "Unknown status.")
        query = query.where(Application.status == ApplicationStatus(status))
    if slug := request.args.get("service"):
        query = query.where(GovernmentService.slug == slug)
    assigned = request.args.get("assigned")
    if assigned == "me":
        query = query.where(Application.id.in_(_assigned_to(current_user.id)))
    elif assigned == "none":
        query = query.where(Application.id.notin_(select(OfficerAssignment.application_id).where(
            OfficerAssignment.unassigned_at.is_(None))))
    if start := _date_arg("from"):
        query = query.where(Application.submitted_at >= datetime.combine(start, time.min, UTC))
    if end := _date_arg("to"):
        query = query.where(Application.submitted_at
                            < datetime.combine(end + timedelta(days=1), time.min, UTC))
    total = db.session.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.session.execute(
        query.order_by(Application.priority.desc(), Application.submitted_at, Application.id)
        .offset((page - 1) * size).limit(size)).all()
    return jsonify(items=_summaries(rows), page=page, total=total)


def _review(application_id: int, *, viewed: bool = False):
    row = db.session.execute(_scope().where(Application.id == application_id)).first()
    if not row:
        raise ApiError(404, "not_found", "Application not found.")
    a, s = row
    allowed = set(db.session.scalars(select(DocumentAccessConsent.document_id).where(
        DocumentAccessConsent.application_id == a.id,
        DocumentAccessConsent.revoked_at.is_(None))))
    # While a correction is open the citizen is editing: show nothing unsent.
    open_for_edit = a.status == ApplicationStatus.CORRECTION_REQUIRED
    documents = [] if open_for_edit else [
        {"id": d.id, "category": d.category, "mime_type": d.mime_type,
         "status": d.status.value, "accessible": d.id in allowed,
         "filename": d.filename if d.id in allowed else "Consent withdrawn"}
        for d in attached(a)]
    report = latest_report(a.id)
    if viewed:
        audit.record("application.viewed", actor_id=current_user.id,
                     target=f"application:{a.id}")
        db.session.commit()
    comments = db.session.execute(
        select(ApplicationComment, User.full_name)
        .join(User, User.id == ApplicationComment.author_id)
        .where(ApplicationComment.application_id == a.id).order_by(ApplicationComment.id))
    decisions = db.session.execute(
        select(ApplicationDecision, User.full_name)
        .join(User, User.id == ApplicationDecision.officer_id)
        .where(ApplicationDecision.application_id == a.id).order_by(ApplicationDecision.id))
    history = db.session.scalars(select(ApplicationStatusHistory).where(
        ApplicationStatusHistory.application_id == a.id).order_by(ApplicationStatusHistory.id))
    return jsonify(application={
        **_summaries([(a, s)])[0], "documents": documents,
        "form_data": {} if open_for_edit else a.form_data,
        "form_fields": [] if a.redacted_at else s.form_fields,
        "report": report_json(report, a.reference) | {"id": report.id} if report else None,
        "comments": [{"author": n, "body": c.body, "is_internal": c.is_internal,
                      "at": c.created_at.isoformat()} for c, n in comments],
        "decisions": [{"officer": n, "decision": d.decision.value, "reason": d.reason,
                       "at": d.created_at.isoformat()} for d, n in decisions],
        "history": [{"status": h.to_status.value, "at": h.created_at.isoformat()}
                    for h in history]})


@bp.get("/officer/applications/<int:application_id>")
@roles_required(Role.OFFICER)
def review(application_id):
    """Application, documents, report, comments and decision history.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}, 404: {description: Not in your department}}
    """
    return _review(application_id, viewed=True)


@bp.post("/officer/applications/<int:application_id>/assign")
@roles_required(Role.OFFICER)
def assign(application_id):
    """Assign to an officer of the department.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    service.assign(current_user, application_id, body(Assign).officer_id)
    return _review(application_id)


@bp.post("/officer/applications/<int:application_id>/priority")
@roles_required(Role.OFFICER)
def priority(application_id):
    """Set priority 0 (normal) to 2 (urgent).
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    service.set_priority(current_user, application_id, body(Priority).priority)
    return _review(application_id)


@bp.post("/officer/applications/<int:application_id>/comments")
@roles_required(Role.OFFICER)
def comment(application_id):
    """Add an internal note or a message to the citizen.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    data = body(Comment)
    service.comment(current_user, application_id, data.body, data.is_internal)
    return _review(application_id)


@bp.post("/officer/applications/<int:application_id>/decision")
@roles_required(Role.OFFICER)
def decision(application_id):
    """Approve, reject or request a correction. Assigned officer only.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: Recorded}, 409: {description: Not allowed or stale}}
    """
    service.decide(current_user, application_id, **body(MakeDecision).model_dump())
    return _review(application_id)


@bp.post("/officer/applications/<int:application_id>/complete")
@roles_required(Role.OFFICER)
def complete(application_id):
    """Close a decided application.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: application_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    service.complete(current_user, application_id)
    return _review(application_id)
