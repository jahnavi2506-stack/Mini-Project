from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user

from app.services.pipeline_service import PipelineService
from app.services.forecast_service import ForecastService
from app.services.transaction_service import TransactionService
from src.category_predictor import predict_category

ml_bp = Blueprint("ml_api", __name__, url_prefix="/api/ml")


@ml_bp.post("/categorize")
@login_required
def categorize():
    payload = request.get_json(silent=True) or {}
    description = (payload.get("description") or "").strip()
    merchant = (payload.get("merchant") or "").strip()
    if not description:
        return jsonify({"ok": False, "error": "description is required"}), 400

    category = predict_category(description, merchant)
    confidence = 1.0 if category != "other" else 0.0
    method = "rule_based"

    if category == "other":
        pipeline = PipelineService.get_pipeline(current_user)
        if pipeline.transaction_categorizer._is_fitted:
            from src.data_models import Transaction
            from datetime import datetime

            pred = pipeline.transaction_categorizer.predict(
                Transaction(amount=-1.0, description=description, timestamp=datetime.now(), merchant=merchant)
            )
            if pred.confidence >= 0.75 and pred.predicted_category not in ("", "uncategorized", "other"):
                category = pred.predicted_category
                confidence = pred.confidence
                method = "ml_model"

    return jsonify({"ok": True, "category": category, "confidence": confidence, "method": method})


@ml_bp.get("/anomalies")
@login_required
def anomalies():
    txs = TransactionService.as_dataclass(current_user)
    pipeline = PipelineService.get_pipeline(current_user)
    alerts = []
    if getattr(pipeline.anomaly_detector, "_is_fitted", False):
        alerts = [
            {
                "amount": a.transaction.amount,
                "description": a.transaction.description,
                "score": a.anomaly_score,
                "reason": a.reason,
                "method": a.method,
            }
            for a in pipeline.anomaly_detector.detect_anomalies(txs[-30:])
        ]
    return jsonify({"ok": True, "alerts": alerts})


@ml_bp.get("/forecast")
@login_required
def forecast():
    txs = TransactionService.as_dataclass(current_user)
    return jsonify(
        {
            "ok": True,
            "spending": ForecastService.spending_forecast(txs),
            "cashflow": ForecastService.cashflow_forecast(txs, current_user.monthly_income),
            "metadata": ForecastService.metadata(),
        }
    )


@ml_bp.get("/metrics")
@login_required
def metrics():
    return jsonify({"ok": True, "metadata": PipelineService.get_model_metadata()})
