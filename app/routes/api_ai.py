from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user

from app.services.ai_service import AIService
from app.services.financial_data_service import FinancialDataService
from app.services.notification_service import NotificationService
from app.services.transaction_service import TransactionService
from app.services.budget_service import BudgetService
from app.services.pipeline_service import PipelineService

ai_bp = Blueprint("ai_api", __name__, url_prefix="/api/ai")


@ai_bp.post("/assistant")
@login_required
def assistant():
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    txs = TransactionService.as_dataclass(current_user)
    pipeline = PipelineService.get_pipeline(current_user)
    anomaly_count = 0
    if getattr(pipeline.anomaly_detector, "_is_fitted", False):
        anomaly_count = len(pipeline.anomaly_detector.detect_anomalies(txs[-30:]))
    finance_score = NotificationService.finance_score(
        txs,
        current_user.monthly_income,
        BudgetService.get_user_budgets(current_user),
        anomaly_count=anomaly_count,
    )
    context = FinancialDataService.ai_context(current_user, txs, finance_score)
    result = AIService.answer_question(question, context)
    status = 200 if result.get("ok") else 502
    return jsonify(result), status
