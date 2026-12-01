import logging

from flasgger import Swagger
from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from .adapters.scanner import ScannerUnavailable, build_scanner
from .adapters.storage import build_storage
from .config import load_config
from .errors import error_response, register_error_handlers
from .extensions import db, jwt, limiter, migrate


def create_app(overrides: dict | None = None) -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = Flask(__name__)
    app.config.update(load_config())
    app.config.update(overrides or {})
    from .services.deployment import config_problems

    if app.config["APP_ENV"] == "production" and (problems := config_problems(app.config)):
        raise RuntimeError("Unsafe production settings: " + " ".join(problems))
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=int(app.config.get("TRUSTED_PROXIES", 1)))  # type: ignore[method-assign]

    from . import models  # noqa: F401  (register tables for migrations)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    limiter.init_app(app)
    register_error_handlers(app)
    app.extensions["storage"] = build_storage(app.config)
    app.extensions["scanner"] = build_scanner(app.config)

    @app.errorhandler(ScannerUnavailable)
    def scanner_down(_):
        app.logger.error("Malware scanner unavailable; upload refused")
        return error_response(503, "scanner_unavailable",
                              "Uploads are paused because files cannot be scanned. Try later.")

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Cache-Control", "no-store")
        if app.config["APP_ENV"] == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    from .api import register_blueprints
    from .cli import register_cli
    from .security import rbac  # noqa: F401  (register JWT callbacks)
    from .tasks import celery

    celery.conf.broker_url = app.config["REDIS_URL"]

    register_blueprints(app)
    register_cli(app)
    if app.config["APP_ENV"] != "production":  # no public API explorer on live systems
        Swagger(app, config={
            "headers": [],
            "specs": [{"endpoint": "apispec", "route": "/api/docs/apispec.json"}],
            "static_url_path": "/api/docs/static",
            "swagger_ui": True,
            "specs_route": "/api/docs/",
        }, template={
            "info": {"title": "JanSetu AI API", "version": "0.1.0"},
            "securityDefinitions": {
                "Bearer": {"type": "apiKey", "name": "Authorization", "in": "header"}
            },
        })
    return app
