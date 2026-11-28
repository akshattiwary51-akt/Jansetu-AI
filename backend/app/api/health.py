from flask import Blueprint, jsonify
from sqlalchemy import text

from ..extensions import db, limiter

bp = Blueprint("health", __name__)
limiter.exempt(bp)


@bp.get("/health")
def health():
    """Process is running.
    ---
    responses: {200: {description: OK}}
    """
    return jsonify(status="ok")


@bp.get("/ready")
def ready():
    """Database is reachable.
    ---
    responses: {200: {description: Ready}, 503: {description: Not ready}}
    """
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:
        return jsonify(status="unavailable"), 503
    return jsonify(status="ready")
