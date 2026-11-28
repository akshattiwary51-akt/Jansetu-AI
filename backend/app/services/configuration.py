"""Administration of departments, services and versioned eligibility rules."""
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..extensions import db
from ..models import Department, EligibilityRule, GovernmentService, ServicePolicy, User
from . import audit


def _commit(conflict: str) -> None:
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise ApiError(409, "conflict", conflict) from exc


def save_department(admin: User, department_id: int | None, code: str, name: str) -> Department:
    if department_id:
        department = db.session.get(Department, department_id)
        if not department:
            raise ApiError(404, "not_found", "Department not found.")
        if department.code != code:
            raise ApiError(409, "code_fixed", "A department code cannot change.")
        department.name = name
    else:
        department = Department(code=code, name=name)
        db.session.add(department)
    audit.record("admin.department_saved", actor_id=admin.id, target=f"department:{code}")
    _commit("That department code already exists.")
    return department


def check_rules(rules: list[dict], form_fields: list[dict]) -> None:
    """A rule must refer to a form field and compare it in a way that field type supports."""
    types = {f["name"]: f["type"] for f in form_fields}
    for index, rule in enumerate(rules):
        kind, op, value = types.get(rule["field"]), rule["operator"], rule["value"]
        number = isinstance(value, int | float) and not isinstance(value, bool)
        valid = (kind == "boolean" and op == "eq" and isinstance(value, bool)) or (
            kind == "number" and op in ("eq", "gte", "lte") and number)
        if not valid:
            raise ApiError(422, "invalid_rule",
                           f"Rule {index + 1} does not fit a yes/no or number form field.")


def _add_policy(service: GovernmentService, title: str, source: str, rules: list[dict]):
    version = (db.session.scalar(select(func.max(ServicePolicy.version)).where(
        ServicePolicy.service_id == service.id)) or 0) + 1
    policy = ServicePolicy(service_id=service.id, version=version, title=title, source=source)
    db.session.add(policy)
    db.session.flush()
    db.session.add_all([EligibilityRule(service_id=service.id, policy_id=policy.id, **r)
                        for r in rules])
    service.eligibility = [r["message"] for r in rules]
    return policy


def _validate_fields(data: dict) -> None:
    names = [f["name"] for f in data["form_fields"]]
    if len(names) != len(set(names)):
        raise ApiError(422, "duplicate_field", "Form field names must be unique.")
    if data.get("fee_amount") is not None and not data.get("fee_source"):
        raise ApiError(422, "fee_source_required", "State the official source of the fee.")


def create_service(admin: User, data: dict) -> GovernmentService:
    _validate_fields(data)
    policy = data.pop("policy")
    check_rules(policy["rules"], data["form_fields"])
    if not db.session.get(Department, data["department_id"]):
        raise ApiError(422, "unknown_department", "Department not found.")
    if db.session.scalar(select(GovernmentService.id).where(
            GovernmentService.slug == data["slug"])):
        raise ApiError(409, "conflict", "That service identifier already exists.")
    service = GovernmentService(**data, eligibility=[])
    db.session.add(service)
    db.session.flush()
    _add_policy(service, **policy)
    audit.record("admin.service_created", actor_id=admin.id, target=f"service:{service.slug}")
    _commit("That service identifier already exists.")
    return service


def _get(slug: str) -> GovernmentService:
    service = db.session.scalar(select(GovernmentService).where(
        GovernmentService.slug == slug).with_for_update())
    if not service:
        raise ApiError(404, "not_found", "Service not found.")
    return service


def update_service(admin: User, slug: str, changes: dict) -> GovernmentService:
    service = _get(slug)
    merged = {"form_fields": service.form_fields, "fee_amount": service.fee_amount,
              "fee_source": service.fee_source, **changes}
    _validate_fields(merged)
    if "form_fields" in changes:
        # Existing applications and older rule versions refer to these names and types.
        kept = {(f["name"], f["type"]) for f in changes["form_fields"]}
        if any((f["name"], f["type"]) not in kept for f in service.form_fields):
            raise ApiError(422, "field_in_use",
                           "Existing form fields cannot be removed or change type.")
    for key, value in changes.items():
        setattr(service, key, value)
    audit.record("admin.service_updated", actor_id=admin.id, target=f"service:{slug}",
                 changed=sorted(changes))
    db.session.commit()
    return service


def new_policy_version(admin: User, slug: str, title: str, source: str,
                       rules: list[dict]) -> ServicePolicy:
    """Rules are never edited in place: applications stay tied to the version they used."""
    service = _get(slug)
    check_rules(rules, service.form_fields)
    policy = _add_policy(service, title, source, rules)
    audit.record("admin.policy_version", actor_id=admin.id, target=f"service:{slug}",
                 version=policy.version)
    _commit("Another change happened at the same time.")
    db.session.expire(service, ["policies"])
    return policy


def rules_of(policy_id: int) -> list[dict]:
    return [{"field": r.field, "operator": r.operator, "value": r.value, "message": r.message}
            for r in db.session.scalars(select(EligibilityRule).where(
                EligibilityRule.policy_id == policy_id).order_by(EligibilityRule.id))]
