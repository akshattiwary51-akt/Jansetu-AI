import logging

from flask import jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

log = logging.getLogger(__name__)


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, fields: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.fields = status, code, message, fields


def error_response(status: int, code: str, message: str, fields: dict | None = None):
    body: dict[str, object] = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    return jsonify(error=body), status


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def api_error(e):
        return error_response(e.status, e.code, e.message, e.fields)

    @app.errorhandler(ValidationError)
    def validation_error(e):
        fields = {".".join(str(p) for p in err["loc"]) or "body": err["msg"] for err in e.errors()}
        return error_response(422, "validation_error", "Check the highlighted fields.", fields)

    @app.errorhandler(HTTPException)
    def http_error(e):
        return error_response(e.code, e.name.lower().replace(" ", "_"), e.description)

    @app.errorhandler(Exception)
    def unexpected(e):
        log.exception("Unhandled error")
        return error_response(500, "internal_error", "Something went wrong.")
