"""Deterministic rule evaluation. No model is involved, and the result is never a decision."""
import operator

from sqlalchemy import select

from ..extensions import db
from ..models import EligibilityRule, GovernmentService

OPERATORS = {"eq": operator.eq, "gte": operator.ge, "lte": operator.le,
             "in": lambda a, b: a in b}


def _check(rule: EligibilityRule, value) -> str:
    if value is None or value == "":
        return "not_answered"
    expected = rule.value
    if isinstance(expected, bool):
        if not isinstance(value, bool):
            return "not_answered"
    elif rule.operator in ("gte", "lte"):
        if isinstance(value, bool) or not isinstance(value, int | float):
            return "not_answered"
    if rule.operator not in OPERATORS:
        return "needs_review"
    return "met" if OPERATORS[rule.operator](value, expected) else "not_met"


def evaluate(service: GovernmentService, answers: dict, policy_id: int | None = None) -> dict:
    """`policy_id` pins the policy version an application was made under."""
    policy = next((p for p in service.policies if p.id == policy_id), None) if policy_id else (
        service.policies[-1] if service.policies else None)
    rules = [] if not policy else db.session.scalars(select(EligibilityRule).where(
        EligibilityRule.policy_id == policy.id).order_by(EligibilityRule.id)).all()
    checks = [{"field": r.field, "rule": r.message, "status": _check(r, answers.get(r.field))}
              for r in rules]
    statuses = {c["status"] for c in checks}
    if not checks:
        outcome = "no_rules_configured"
    elif "not_met" in statuses:
        outcome = "conditions_not_met"
    elif statuses == {"met"}:
        outcome = "conditions_met"
    else:
        outcome = "more_information_needed"
    return {"outcome": outcome, "checks": checks, "is_sample": service.is_sample,
            "policy": {"title": policy.title, "version": policy.version,
                       "source": policy.source} if policy else None,
            "note": "Guidance only. An authorised officer makes the official decision."}
