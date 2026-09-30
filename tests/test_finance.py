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
