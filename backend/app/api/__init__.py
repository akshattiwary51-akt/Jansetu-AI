from flask import request

from ..errors import ApiError


def body(schema):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "Send a JSON object.")
    return schema.model_validate(data)


def page_args() -> tuple[int, int]:
    page = max(request.args.get("page", 1, type=int), 1)
    size = min(max(request.args.get("page_size", 20, type=int), 1), 100)
    return page, size


def register_blueprints(app):
    from . import (
        admin,
        applications,
        assistant,
        auth,
        documents,
        health,
        me,
        notifications,
        officer,
        services,
    )

    for module in (health, auth, me, services, admin, documents, applications,
                   notifications, assistant, officer):
        app.register_blueprint(module.bp, url_prefix="/api/v1")
