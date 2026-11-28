from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_, select

from ..errors import ApiError
from ..extensions import db, limiter
from ..models import Department, GovernmentService
from ..schemas import EligibilityAnswers
from ..services.eligibility import evaluate
from . import body, page_args
from .serializers import service_json

bp = Blueprint("services", __name__)


def _active_service(slug: str) -> GovernmentService:
    service = db.session.scalar(select(GovernmentService).where(
        GovernmentService.slug == slug, GovernmentService.is_active))
    if not service:
        raise ApiError(404, "not_found", "Service not found.")
    return service


@bp.get("/services")
def list_services():
    """Search active services.
    ---
    parameters:
      - {in: query, name: q, type: string}
      - {in: query, name: department, type: string}
    responses: {200: {description: OK}}
    """
    page, size = page_args()
    query = select(GovernmentService).join(Department).where(GovernmentService.is_active)
    term = request.args.get("q", "").strip()[:100]
    if term:
        query = query.where(or_(GovernmentService.name.icontains(term, autoescape=True),
                                GovernmentService.description.icontains(term, autoescape=True)))
    if code := request.args.get("department"):
        query = query.where(Department.code == code)
    total = db.session.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.session.scalars(query.order_by(GovernmentService.name)
                              .offset((page - 1) * size).limit(size))
    return jsonify(items=[service_json(s) for s in rows], total=total, page=page)


@bp.post("/services/<slug>/eligibility-check")
@limiter.limit("30 per minute")
def eligibility_check(slug):
    """Check answers against the configured rules. Informational only; nothing is stored.
    ---
    parameters: [{in: path, name: slug, type: string, required: true}]
    responses: {200: {description: Result}, 404: {description: Not found}}
    """
    service = _active_service(slug)
    return jsonify(evaluate(service, body(EligibilityAnswers).answers))


@bp.get("/services/<slug>")
def get_service(slug):
    """Service detail with policy source.
    ---
    parameters: [{in: path, name: slug, type: string, required: true}]
    responses: {200: {description: OK}, 404: {description: Not found}}
    """
    return jsonify(service=service_json(_active_service(slug), detail=True))
