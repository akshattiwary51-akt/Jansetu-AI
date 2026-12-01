"""Refuse unsafe production settings, and report data left over from a demo setup."""
from sqlalchemy import func, select

from ..extensions import db
from ..models import GovernmentService, Role, User


def config_problems(config) -> list[str]:
    problems = []
    if not config["JWT_COOKIE_SECURE"]:
        problems.append("COOKIE_SECURE must be true (serve the site over HTTPS).")
    if config["TASKS_MODE"] != "celery":
        problems.append("TASKS_MODE must be celery.")
    if not config["REDIS_URL"].startswith(("redis://", "rediss://")):
        problems.append("REDIS_URL must point to Redis (rate limits are shared through it).")
    if not config["RATELIMIT_ENABLED"]:
        problems.append("RATELIMIT_ENABLED must not be false.")
    if config["SCANNER"] == "none" and not config["ALLOW_UNSCANNED_UPLOADS"]:
        problems.append("Set SCANNER=clamav, or ALLOW_UNSCANNED_UPLOADS=true to accept the risk.")
    return problems


def data_problems() -> list[str]:
    problems = []
    demo = db.session.scalar(select(func.count()).where(
        User.is_active, User.email.like("%@demo.example")))
    if demo:
        problems.append(f"{demo} active demo account(s) (@demo.example). Disable them.")
    samples = db.session.scalar(select(func.count()).where(
        GovernmentService.is_active, GovernmentService.is_sample))
    if samples:
        problems.append(f"{samples} open service(s) are labelled sample data.")
    if not db.session.scalar(select(User.id).where(User.is_active, User.role == Role.ADMIN)
                             .limit(1)):
        problems.append("No active administrator. Run: flask --app wsgi create-admin")
    return problems
