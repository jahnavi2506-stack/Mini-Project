from flask import Blueprint, jsonify
from sqlalchemy import text

from app.extensions import db
from app.services.pipeline_service import PipelineService

health_bp = Blueprint("health", __name__)


@health_bp.get("/health")
def health():
    return jsonify({"status": "ok", "service": "IntelliBank"})


@health_bp.get("/health/ready")
def ready():
    checks = {"database": False, "models": False}
    try:
        db.session.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception as exc:
        return jsonify({"status": "not_ready", "checks": checks, "error": str(exc)}), 503

    meta = PipelineService.get_model_metadata()
    checks["models"] = PipelineService.artifacts_present()
    status = "ready" if checks["database"] else "not_ready"
    code = 200 if status == "ready" else 503
    return jsonify({"status": status, "checks": checks, "model_metadata": meta}), code
