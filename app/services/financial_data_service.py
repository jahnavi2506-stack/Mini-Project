from datetime import datetime
from typing import Dict, List, Optional

from src.data_models import Transaction
from app.models import User, FinancialGoal
from app.services.budget_service import BudgetService
from app.services.chart_service import ChartService, month_start
from src.notifications import PatternMiner


class FinancialDataService:
    """Aggregates user financial data for dashboards and AI context."""

    @staticmethod
    def monthly_summary(transactions: List[Transaction], monthly_income: Optional[float]) -> Dict:
        today = datetime.now().date()
        start = month_start(today)
        month_expenses = 0.0
        month_income = 0.0
        for t in transactions:
            d = ChartService.tx_date(t)
            if d.year != today.year or d.month != today.month:
                continue
            amt = float(t.amount or 0.0)
            if amt >= 0:
                month_income += amt
            else:
                month_expenses += abs(amt)

        has_activity = month_income > 0 or month_expenses > 0
        if not has_activity:
            return {
                "monthly_income": 0.0,
                "monthly_expenses": 0.0,
                "monthly_savings": None,
                "savings_rate": None,
                "has_activity": False,
                "stated_monthly_income": round(float(monthly_income or 0.0), 2),
            }

        savings = month_income - month_expenses
        savings_rate = (savings / month_income) if month_income > 0 else None
        return {
            "monthly_income": round(month_income, 2),
            "monthly_expenses": round(month_expenses, 2),
            "monthly_savings": round(savings, 2),
            "savings_rate": round(savings_rate, 4) if savings_rate is not None else None,
            "has_activity": True,
            "stated_monthly_income": round(float(monthly_income or 0.0), 2),
        }

    @staticmethod
    def category_breakdown(transactions: List[Transaction]) -> Dict[str, float]:
        return BudgetService.calculate_category_spending(transactions)

    @staticmethod
    def recurring_expenses(transactions: List[Transaction]) -> List[Dict]:
        miner = PatternMiner()
        patterns = miner._extract_recurring_patterns(transactions)
        out = []
        for p in patterns[:10]:
            monthly_cost = float(p["amount"])
            if p.get("pattern_type") == "weekly":
                monthly_cost *= 4.0
            elif p.get("pattern_type") == "quarterly":
                monthly_cost /= 3.0
            out.append(
                {
                    "merchant": p.get("merchant"),
                    "category": p.get("category"),
                    "expected_amount": round(float(p["amount"]), 2),
                    "frequency": p.get("pattern_type"),
                    "monthly_recurring_cost": round(monthly_cost, 2),
                    "next_expected": p.get("last_occurrence"),
                }
            )
        return out

    @staticmethod
    def goals_summary(user: User) -> List[Dict]:
        goals = FinancialGoal.query.filter_by(user_id=user.id).all()
        result = []
        for goal in goals:
            remaining = max(0.0, float(goal.target_amount) - float(goal.current_amount))
            progress = (float(goal.current_amount) / float(goal.target_amount) * 100) if goal.target_amount else 0
            required_monthly = None
            if goal.target_date and remaining > 0:
                months_left = max(
                    1,
                    (goal.target_date.date() - datetime.utcnow().date()).days // 30,
                )
                required_monthly = round(remaining / months_left, 2)
            result.append(
                {
                    "id": goal.id,
                    "name": goal.name,
                    "target_amount": float(goal.target_amount),
                    "current_amount": float(goal.current_amount),
                    "remaining_amount": round(remaining, 2),
                    "progress_percent": round(progress, 1),
                    "target_date": goal.target_date.isoformat() if goal.target_date else None,
                    "required_monthly_savings": required_monthly,
                }
            )
        return result

    @classmethod
    def ai_context(cls, user: User, transactions: List[Transaction], finance_score: Optional[Dict] = None) -> Dict:
        summary = cls.monthly_summary(transactions, user.monthly_income)
        return {
            "username": user.username,
            "monthly_summary": summary,
            "category_breakdown": cls.category_breakdown(transactions),
            "budgets": BudgetService.get_user_budgets(user),
            "current_balance": float(user.current_balance or 0.0),
            "low_balance_threshold": float(user.low_balance_threshold or 0.0),
            "finance_health_score": finance_score,
            "recurring_expenses": cls.recurring_expenses(transactions),
            "goals": cls.goals_summary(user),
        }
