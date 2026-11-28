from datetime import UTC, date, datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import current_user
from sqlalchemy import func, select

from ..errors import ApiError
from ..extensions import db
from ..models import (
    AuditLog,
    Department,
    GovernmentService,
    OfficerProfile,
    Role,
    User,
)
from ..schemas import (
    AdminCreateUser,
    AdminUpdateUser,
    DepartmentInput,
    PolicyInput,
    ServiceCreate,
    ServiceUpdate,
)
from ..security.rbac import roles_required
from ..services import analytics, audit, configuration
from ..services.auth import new_user
from . import body, page_args
from .serializers import service_json, user_json

bp = Blueprint("admin", __name__)


def _paginate(model, serialise, order):
    page, size = page_args()
    total = db.session.scalar(select(func.count()).select_from(model))
    rows = db.session.scalars(select(model).order_by(order).offset((page - 1) * size).limit(size))
    return jsonify(items=[serialise(r) for r in rows], total=total, page=page)


@bp.get("/admin/users")
@roles_required(Role.ADMIN)
def users():
    """List users.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}, 403: {description: Forbidden}}
    """
    return _paginate(User, user_json, User.id)


@bp.post("/admin/users")
@roles_required(Role.ADMIN)
def create_user():
    """Create an officer or administrator.
    ---
    security: [{Bearer: []}]
    responses: {201: {description: Created}, 422: {description: Invalid}}
    """
    data = body(AdminCreateUser)
    if data.role == Role.CITIZEN:
        raise ApiError(422, "invalid_role", "Citizens register themselves.")
    if data.role == Role.OFFICER:
        if not data.department_id or not data.employee_code:
            raise ApiError(422, "missing_fields", "Officers need a department and employee code.")
        if not db.session.get(Department, data.department_id):
            raise ApiError(422, "unknown_department", "Department not found.")
        if db.session.scalar(select(OfficerProfile.id).where(
                OfficerProfile.employee_code == data.employee_code)):
            raise ApiError(409, "employee_code_taken", "Employee code already in use.")
    user = new_user(email=data.email, password=data.password, full_name=data.full_name,
                    role=data.role)
    if data.role == Role.OFFICER:
        db.session.add(OfficerProfile(user=user, department_id=data.department_id,
                                      employee_code=data.employee_code))
    audit.record("admin.user_created", actor_id=current_user.id, target=f"user:{user.id}",
                 role=data.role.value)
    db.session.commit()
    return jsonify(user=user_json(user)), 201


@bp.patch("/admin/users/<int:user_id>")
@roles_required(Role.ADMIN)
def update_user(user_id):
    """Activate or deactivate an account.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: user_id, type: integer, required: true}]
    responses: {200: {description: Updated}, 404: {description: Not found}}
    """
    data = body(AdminUpdateUser)
    user = db.session.get(User, user_id)
    if not user:
        raise ApiError(404, "not_found", "User not found.")
    if user.id == current_user.id:
        raise ApiError(409, "self_change", "You cannot change your own account status.")
    user.is_active = data.is_active
    user.token_version += 1
    audit.record("admin.user_status", actor_id=current_user.id, target=f"user:{user.id}",
                 is_active=data.is_active)
    db.session.commit()
    return jsonify(user=user_json(user))


@bp.get("/admin/departments")
@roles_required(Role.ADMIN)
def departments():
    """List departments.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    return _paginate(Department, lambda d: {"id": d.id, "code": d.code, "name": d.name},
                     Department.name)


@bp.get("/admin/audit-logs")
@roles_required(Role.ADMIN)
def audit_logs():
    """Audit trail, newest first.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    return _paginate(AuditLog, lambda a: {
        "id": a.id, "actor_id": a.actor_id, "action": a.action, "target": a.target,
        "ip_address": a.ip_address, "created_at": a.created_at.isoformat(),
    }, AuditLog.id.desc())


@bp.post("/admin/departments")
@roles_required(Role.ADMIN)
def create_department():
    """Create a department.
    ---
    security: [{Bearer: []}]
    responses: {201: {description: Created}, 409: {description: Code exists}}
    """
    data = body(DepartmentInput)
    d = configuration.save_department(current_user, None, data.code, data.name)
    return jsonify(id=d.id, code=d.code, name=d.name), 201


@bp.put("/admin/departments/<int:department_id>")
@roles_required(Role.ADMIN)
def rename_department(department_id):
    """Rename a department.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: department_id, type: integer, required: true}]
    responses: {200: {description: OK}}
    """
    data = body(DepartmentInput)
    d = configuration.save_department(current_user, department_id, data.code, data.name)
    return jsonify(id=d.id, code=d.code, name=d.name)


def _service_admin_json(s):
    policy = s.policies[-1] if s.policies else None
    return {**service_json(s, detail=True), "department_id": s.department_id,
            "processing_target_days": s.processing_target_days,
            "versions": [{"version": p.version, "title": p.title, "source": p.source}
                         for p in s.policies],
            "rules": configuration.rules_of(policy.id) if policy else []}


@bp.get("/admin/services")
@roles_required(Role.ADMIN)
def list_services():
    """All services including inactive ones, with current rules.
    ---
    security: [{Bearer: []}]
    responses: {200: {description: OK}}
    """
    rows = db.session.scalars(select(GovernmentService).order_by(GovernmentService.name))
    return jsonify(items=[_service_admin_json(s) for s in rows])


@bp.post("/admin/services")
@roles_required(Role.ADMIN)
def create_service():
    """Create a service with its first policy version.
    ---
    security: [{Bearer: []}]
    responses: {201: {description: Created}, 422: {description: Invalid}}
    """
    created = configuration.create_service(current_user, body(ServiceCreate).model_dump())
    return jsonify(service=_service_admin_json(created)), 201


@bp.patch("/admin/services/<slug>")
@roles_required(Role.ADMIN)
def update_service(slug):
    """Change service details or deactivate it.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: slug, type: string, required: true}]
    responses: {200: {description: OK}}
    """
    changes = body(ServiceUpdate).model_dump(exclude_unset=True)
    updated = configuration.update_service(current_user, slug, changes)
    return jsonify(service=_service_admin_json(updated))


@bp.post("/admin/services/<slug>/policies")
@roles_required(Role.ADMIN)
def new_policy(slug):
    """Publish a new rule version.
    ---
    security: [{Bearer: []}]
    parameters: [{in: path, name: slug, type: string, required: true}]
    responses: {201: {description: Created}}
    """
    data = body(PolicyInput).model_dump()
    policy = configuration.new_policy_version(current_user, slug, **data)
    return jsonify(version=policy.version), 201


@bp.get("/admin/analytics")
@roles_required(Role.ADMIN)
def analytics_report():
    """Aggregated metrics.
    ---
    security: [{Bearer: []}]
    parameters:
      - {in: query, name: from, type: string, format: date}
      - {in: query, name: to, type: string, format: date}
      - {in: query, name: department_id, type: integer}
      - {in: query, name: include_simulated, type: boolean}
    responses: {200: {description: OK}}
    """
    try:
        end = date.fromisoformat(request.args["to"]) if request.args.get("to") else (
            datetime.now(UTC).date())
        start = date.fromisoformat(request.args["from"]) if request.args.get("from") else (
            end - timedelta(days=29))
    except ValueError:
        raise ApiError(422, "invalid_date", "Dates are YYYY-MM-DD.") from None
    if not 0 <= (end - start).days <= 366:
        raise ApiError(422, "invalid_range", "Choose a range of up to one year.")
    return jsonify(analytics.report(
        start, end, request.args.get("department_id", type=int),
        request.args.get("include_simulated") == "true"))
