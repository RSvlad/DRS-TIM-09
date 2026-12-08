from flask import jsonify
from sqlalchemy import text

from ...extensions import db
from ...redis_client import get_redis
from . import bp


@bp.get("/health")
def health():
    """Provera da su baza i Redis dostupni (koristi se i za docker healthcheck)."""
    checks = {}
    try:
        db.session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
    try:
        get_redis().ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"

    healthy = all(v == "ok" for v in checks.values())
    return jsonify({"status": "ok" if healthy else "degraded", **checks}), 200 if healthy else 503
