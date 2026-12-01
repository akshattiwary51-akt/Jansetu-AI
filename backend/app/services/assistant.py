"""Citizen assistant. Intent and service matching are keyword rules; eligibility is the rule
engine; policy statements come from the catalogue or retrieved passages. Nothing is stored."""
import re

from sqlalchemy import select

from ..extensions import db
from ..models import (
    Application,
    ApplicationDecision,
    Decision,
    EligibilityRule,
    GovernmentService,
    User,
)
from . import knowledge
from .assistant_text import (
    ALIASES,
    CATEGORY_NAMES,
    INTENTS,
    NO,
    STATUS_NAMES,
    TEXT,
    YES,
)
from .eligibility import evaluate
from .grounding import model_answer


def _services() -> list[GovernmentService]:
    return list(db.session.scalars(select(GovernmentService).where(GovernmentService.is_active)
                                   .order_by(GovernmentService.name)))


def _names(service: GovernmentService) -> list[str]:
    return [service.name.lower(), *ALIASES.get(service.slug, [])]


def find_service(message: str, services) -> GovernmentService | None:
    low = message.lower()
    matches = [(len(name), s) for s in services for name in _names(s) if name in low]
    return max(matches, key=lambda m: m[0])[1] if matches else None


def detect_intent(message: str) -> str:
    low = message.lower()
    for intent, pattern in INTENTS:
        if re.search(pattern, low):
            return intent
    return "question"


def _reply(text, *, intent, service=None, sources=(), confidence=None, context=None,
           suggestions=(), mode="rules"):
    return {"reply": text, "intent": intent, "sources": list(sources), "confidence": confidence,
            "service": {"slug": service.slug, "name": service.name} if service else None,
            "context": context or ({"service_slug": service.slug} if service else {}),
            "suggestions": list(suggestions), "mode": mode}


def _catalogue_source(service, section):
    policy = service.policies[-1] if service.policies else None
    return [{"document": policy.title, "version": policy.version, "section": section,
             "page": None, "sample": service.is_sample, "excerpt": None}] if policy else []


def _status(user, t, language):
    rows = db.session.execute(
        select(Application, GovernmentService.name)
        .join(GovernmentService, GovernmentService.id == Application.service_id)
        .where(Application.citizen_id == user.id).order_by(Application.id.desc()).limit(10)).all()
    if not rows:
        return _reply(t["no_applications"], intent="status")
    lines = [f"{a.reference}, {name}: {STATUS_NAMES[language][a.status.value]}" for a, name in rows]
    return _reply(t["status"] + "\n" + "\n".join(lines), intent="status")


def _reasons(user, t):
    rows = db.session.execute(
        select(ApplicationDecision, Application.reference)
        .join(Application, Application.id == ApplicationDecision.application_id)
        .where(Application.citizen_id == user.id,
               ApplicationDecision.decision.in_([Decision.REJECTED,
                                                 Decision.CORRECTION_REQUIRED]))
        .order_by(ApplicationDecision.id.desc()).limit(5)).all()
    if not rows:
        return _reply(t["no_decision"], intent="reason")
    lines = [f"{reference} ({d.decision.value}): {d.reason}" for d, reference in rows]
    return _reply(t["recorded_reason"] + "\n" + "\n".join(lines), intent="reason")


def _question_for(service, field, t):
    label = next((f["label"] for f in service.form_fields if f["name"] == field), field)
    return t["ask"].format(label=label)


def _rule_fields(service):
    policy = service.policies[-1] if service.policies else None
    if not policy:
        return []
    return list(db.session.scalars(select(EligibilityRule.field).where(
        EligibilityRule.policy_id == policy.id).order_by(EligibilityRule.id)))


def _parse_answer(service, field, message):
    kind = next((f["type"] for f in service.form_fields if f["name"] == field), None)
    low = message.strip().lower().strip(".!।")
    if kind == "boolean":
        return True if low in YES else False if low in NO else None
    if kind == "number" and re.fullmatch(r"(?:₹|rs\.?|inr)?\s*\d[\d,]*", low):
        return int(re.sub(r"\D", "", low))
    return None


def _continue_eligibility(service, answers, t):
    for field in _rule_fields(service):
        if field not in answers:
            return _reply(
                _question_for(service, field, t), intent="eligibility", service=service,
                context={"service_slug": service.slug, "pending": field, "answers": answers},
                suggestions=[t["yes"], t["no"]] if any(
                    f["name"] == field and f["type"] == "boolean"
                    for f in service.form_fields) else [])
    result = evaluate(service, answers)
    lines = [f"{t['check'][c['status']]}: {c['rule']}" for c in result["checks"]]
    text = "\n".join([t["outcome"][result["outcome"]], *lines, t["guidance"]])
    return _reply(text, intent="eligibility", service=service,
                  sources=_catalogue_source(service, "Eligibility criteria"))


def respond(user: User, message: str, language: str, context: dict) -> dict:
    t = TEXT[language]
    services = _services()
    named = find_service(message, services)
    service = named or next(
        (s for s in services if s.slug == context.get("service_slug")), None)
    intent = detect_intent(message)

    pending = context.get("pending")
    if pending and service and not named:
        value = _parse_answer(service, pending, message)
        if value is not None:
            answers = {**(context.get("answers") or {}), pending: value}
            return _continue_eligibility(service, answers, t)
        if intent == "question" and not message.strip().endswith("?"):
            return _reply(t["not_understood"] + " " + _question_for(service, pending, t),
                          intent="eligibility", service=service, context=context)

    if intent == "reason":
        return _reasons(user, t)
    if intent == "status":
        return _status(user, t, language)
    if intent == "greeting" and not named:
        return _reply(t["hello"], intent="greeting", suggestions=[s.name for s in services][:6])
    if intent in ("eligibility", "documents", "apply") and not service:
        return _reply(t["which_service"], intent=intent, suggestions=[s.name for s in services])

    if intent == "eligibility":
        if not _rule_fields(service):
            return _reply(t["no_information"], intent=intent, service=service, confidence="none")
        return _continue_eligibility(service, {}, t)
    if intent == "documents" and service:
        names = [CATEGORY_NAMES[language].get(c, c) for c in service.required_documents]
        return _reply(t["documents"].format(service=service.name) + "\n" + "\n".join(
            f"- {n}" for n in names), intent=intent, service=service,
            sources=_catalogue_source(service, "Required documents"))
    if intent == "apply" and service:
        text = "\n".join([t["apply"].format(service=service.name), service.instructions,
                          " → ".join(service.processing_stages)])
        return _reply(text, intent=intent, service=service,
                      sources=_catalogue_source(service, "Application instructions"))

    # Free question: retrieve. Words naming the service only filter; they do not count as support.
    query = message
    if named:
        for name in _names(named):
            query = re.sub(re.escape(name), " ", query, flags=re.I)
    if not knowledge.terms(query):
        if not service:
            return _reply(t["which_service"], intent=intent,
                          suggestions=[s.name for s in services])
        return _reply(f"{service.name}: {service.description}\n{t['what_next']}",
                      intent="overview", service=service,
                      sources=_catalogue_source(service, "Description"),
                      suggestions=[t["q_eligibility"], t["q_documents"], t["q_apply"]])
    results = knowledge.retrieve(query, service_id=service.id if service else None,
                                 department_id=service.department_id if service else None)
    if not results:
        return _reply(t["no_information"], intent="question", service=service, confidence="none")
    sources = [{k: r[k] for k in ("document", "version", "section", "page", "sample")}
               | {"excerpt": r["text"]} for r in results]
    worded = model_answer(message, results, language)
    text = worded or t["quoting"] + "\n" + "\n\n".join(
        f"[{i}] {r['text']}" for i, r in enumerate(results, 1))
    return _reply(text, intent="question", service=service, sources=sources,
                  confidence=knowledge.confidence(results), mode="model" if worded else "quote")
