from datetime import datetime

from app.services.chart_service import parse_month
from app.services.financial_data_service import FinancialDataService
from src.data_models import Transaction
from src.finance_score import FinanceScoreCalculator


def _tx(amount, description="Purchase", category="food"):
    return Transaction(
        amount=amount,
        description=description,
        timestamp=datetime.now(),
        category=category,
        user_id="u1",
    )


def test_finance_score_stays_within_bounds():
    result = FinanceScoreCalculator.calculate_score([], 50000, {})
    assert 0 <= result["score"] <= 100
    assert isinstance(result["insights"], list)


def test_high_savings_rate_scores_better_than_overspending():
    healthy = FinanceScoreCalculator.calculate_score(
        [_tx(-2000, category="food")],
        50000,
        {"food": 8000},
    )
    strained = FinanceScoreCalculator.calculate_score(
        [_tx(-48000, category="shopping")],
        50000,
        {"shopping": 5000},
    )
    assert healthy["score"] > strained["score"]


def test_over_budget_adds_insight():
    result = FinanceScoreCalculator.calculate_score(
        [_tx(-9000, category="food")],
        50000,
        {"food": 1000},
    )
    assert any("exceeded" in insight.lower() for insight in result["insights"])


def test_anomalies_reduce_score():
    clean = FinanceScoreCalculator.calculate_score([], 50000, {}, anomaly_count=0)
    noisy = FinanceScoreCalculator.calculate_score([], 50000, {}, anomaly_count=4)
    assert noisy["score"] < clean["score"]


def test_ai_context_uses_only_this_users_actual_activity(app):
    from app.models import User
    from app.extensions import db

    with app.app_context():
        user = User(
            email="ai@example.com",
            username="aiuser",
            password_hash="hashed",
            monthly_income=80000,
        )
        db.session.add(user)
        db.session.commit()
        context = FinancialDataService.ai_context(user, [], None)
        assert context["username"] == "aiuser"
        assert context["monthly_summary"]["has_activity"] is False
        assert context["monthly_summary"]["monthly_savings"] is None
        assert context["goals"] == []


def test_profile_income_is_not_treated_as_received_income():
    summary = FinancialDataService.monthly_summary([], 50000)
    assert summary["has_activity"] is False
    assert summary["monthly_savings"] is None
    assert summary["stated_monthly_income"] == 50000


def test_income_only_and_expense_only_months():
    income_only = FinancialDataService.monthly_summary([_tx(8000, "Salary", "income")], 0)
    assert income_only["monthly_savings"] == 8000
    expense_only = FinancialDataService.monthly_summary([_tx(-2500, "Rent", "bills")], 90000)
    assert expense_only["monthly_income"] == 0
    assert expense_only["monthly_savings"] == -2500


def test_forecast_hidden_without_personal_history():
    from app.services.forecast_service import ForecastService

    result = ForecastService.spending_forecast([])
    assert result["available"] is False


def test_monthly_summary_uses_current_month_transactions():
    txs = [_tx(50000, "Salary", "income"), _tx(-4000, "Groceries", "food")]
    summary = FinancialDataService.monthly_summary(txs, 50000)
    assert summary["monthly_income"] == 50000
    assert summary["monthly_expenses"] == 4000
    assert summary["monthly_savings"] == 46000
    assert summary["savings_rate"] == 0.92


def test_parse_month_accepts_valid_and_rejects_invalid_values():
    from datetime import date

    assert parse_month("2026-09") == date(2026, 9, 1)
    assert parse_month("2026-13") is None
    assert parse_month("not-a-month") is None
    assert parse_month("") is None
