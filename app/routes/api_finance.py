from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_login import login_required, current_user

from app.models import FinancialGoal
from app.extensions import db
from app.services.transaction_service import TransactionService
from app.services.budget_service import BudgetService
from app.services.chart_service import ChartService, parse_month
from app.services.pipeline_service import PipelineService
from app.services.notification_service import NotificationService
from app.services.forecast_service import ForecastService
from app.services.financial_data_service import FinancialDataService
from app.config import Config

transactions_bp = Blueprint("transactions_api", __name__, url_prefix="/api/transactions")
budgets_bp = Blueprint("budgets_api", __name__, url_prefix="/api/budgets")
insights_bp = Blueprint("insights_api", __name__, url_prefix="/api/insights")
goals_bp = Blueprint("goals_api", __name__, url_prefix="/api/goals")
alerts_bp = Blueprint("alerts_api", __name__, url_prefix="/api/alerts")


def _scope_valid(scope: str) -> str:
    return scope if scope in {"this_month", "3months", "6months", "all"} else "6months"


@transactions_bp.get("")
@login_required
def list_transactions():
    limit = min(int(request.args.get("limit", Config.TRANSACTIONS_DISPLAY_LIMIT)), 200)
    rows = TransactionService.list_for_user(current_user, limit=limit)
    return jsonify({"ok": True, "transactions": [TransactionService.to_payload(r) for r in rows]})


@transactions_bp.post("")
@login_required
def create_transaction():
    payload = request.get_json(silent=True) or {}
    try:
        raw_kind = (payload.get("kind") or "").strip().lower()
        raw_date = payload.get("transaction_date") or payload.get("date")
        row = TransactionService.create(
            current_user,
            amount=float(payload.get("amount", 0)),
            description=(payload.get("description") or "").strip(),
            category=(payload.get("category") or "").strip(),
            merchant=(payload.get("merchant") or "").strip(),
            kind=raw_kind or "expense",
            transaction_date=TransactionService.parse_transaction_date(raw_date),
            kind_explicit=bool(raw_kind),
        )
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "transaction": TransactionService.to_payload(row)}), 201


@budgets_bp.get("")
@login_required
def get_budgets():
    return jsonify({"ok": True, "budgets": BudgetService.get_user_budgets(current_user)})


@budgets_bp.put("")
@login_required
def set_budgets():
    payload = request.get_json(silent=True) or {}
    budgets = payload.get("budgets")
    if not isinstance(budgets, dict):
        return jsonify({"ok": False, "error": "Expected { budgets: {category: limit} }"}), 400
    saved = BudgetService.set_user_budgets(current_user, budgets)
    return jsonify({"ok": True, "budgets": saved})


@insights_bp.get("/dashboard")
@login_required
def dashboard_snapshot():
    txs = TransactionService.as_dataclass(current_user)
    month_param = request.args.get("month", "").strip()
    scope = _scope_valid(request.args.get("scope", "6months").strip().lower())
    focus_month = parse_month(month_param) or ChartService.latest_transaction_month(txs)
    charts = ChartService.chart_data_for_user(txs, focus_month=focus_month, scope=scope)
    pipeline = PipelineService.get_pipeline(current_user)
    return jsonify(
        {
            "ok": True,
            "transaction_count": len(txs),
            "is_trained": bool(getattr(pipeline, "_is_trained", False)),
            "charts": charts,
            "recent_transactions": [TransactionService.to_payload(r) for r in TransactionService.list_for_user(current_user, limit=Config.TRANSACTIONS_DISPLAY_LIMIT)],
            "summary": FinancialDataService.monthly_summary(txs, current_user.monthly_income),
            "forecast": ForecastService.cashflow_forecast(txs, current_user.monthly_income),
            "recurring_expenses": FinancialDataService.recurring_expenses(txs),
        }
    )


@insights_bp.get("/financial")
@login_required
def financial_insights():
    txs = TransactionService.as_dataclass(current_user)
    month_param = request.args.get("month", "").strip()
    scope = _scope_valid(request.args.get("scope", "6months").strip().lower())
    focus_month = parse_month(month_param) or ChartService.latest_transaction_month(txs)
    charts = ChartService.chart_data_for_user(txs, focus_month=focus_month, scope=scope)
    return jsonify({"ok": True, "charts": charts})


@goals_bp.get("")
@login_required
def list_goals():
    return jsonify({"ok": True, "goals": FinancialDataService.goals_summary(current_user)})


@goals_bp.post("")
@login_required
def create_goal():
    payload = request.get_json(silent=True) or {}
    name = (payload.get("name") or "").strip()
    target_amount = float(payload.get("target_amount") or 0)
    current_amount = float(payload.get("current_amount") or 0)
    target_date = payload.get("target_date")
    if not name or target_amount <= 0:
        return jsonify({"ok": False, "error": "name and target_amount are required"}), 400
    goal = FinancialGoal(
        user_id=current_user.id,
        name=name,
        target_amount=target_amount,
        current_amount=current_amount,
        target_date=datetime.fromisoformat(target_date) if target_date else None,
    )
    db.session.add(goal)
    db.session.commit()
    return jsonify({"ok": True, "goal": FinancialDataService.goals_summary(current_user)[-1]}), 201


@goals_bp.patch("/<int:goal_id>")
@login_required
def update_goal(goal_id):
    goal = FinancialGoal.query.filter_by(id=goal_id, user_id=current_user.id).first()
    if not goal:
        return jsonify({"ok": False, "error": "Goal not found"}), 404
    payload = request.get_json(silent=True) or {}
    if "current_amount" in payload:
        goal.current_amount = float(payload["current_amount"])
    if "target_amount" in payload:
        goal.target_amount = float(payload["target_amount"])
    if "name" in payload:
        goal.name = (payload["name"] or goal.name).strip()
    db.session.commit()
    return jsonify({"ok": True, "goal": next(g for g in FinancialDataService.goals_summary(current_user) if g["id"] == goal.id)})


@alerts_bp.get("")
@login_required
def list_alerts():
    rows = NotificationService.list_alerts(current_user, unread_only=request.args.get("unread") == "1")
    return jsonify(
        {
            "ok": True,
            "alerts": [
                {
                    "id": a.id,
                    "type": a.alert_type,
                    "message": a.message,
                    "severity": a.severity,
                    "is_read": a.is_read,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in rows
            ],
        }
    )


@alerts_bp.patch("/<int:alert_id>/read")
@login_required
def mark_alert_read(alert_id):
    ok = NotificationService.mark_read(current_user, alert_id)
    if not ok:
        return jsonify({"ok": False, "error": "Alert not found"}), 404
    return jsonify({"ok": True})
