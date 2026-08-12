from datetime import datetime
from typing import Dict, List, Optional

from src.data_models import Transaction
from src.budget_manager import BudgetManager
from app.extensions import db
from app.models import Budget, User


class BudgetService:
    @staticmethod
    def get_user_budgets(user: User) -> Dict[str, float]:
        rows = Budget.query.filter_by(user_id=user.id).all()
        return {row.category: float(row.limit_amount) for row in rows}

    @staticmethod
    def set_user_budgets(user: User, budgets: Dict[str, float]) -> Dict[str, float]:
        normalized = {}
        for key, value in (budgets or {}).items():
            cat = (key or "").strip().lower()
            if not cat:
                continue
            try:
                limit = float(value)
            except (TypeError, ValueError):
                continue
            if limit <= 0:
                continue
            normalized[cat] = limit

        Budget.query.filter_by(user_id=user.id).delete()
        for cat, limit in sorted(normalized.items()):
            db.session.add(Budget(user_id=user.id, category=cat, limit_amount=limit))
        db.session.commit()
        return normalized

    @staticmethod
    def calculate_category_spending(
        transactions: List[Transaction],
        month=None,
    ) -> Dict[str, float]:
        return BudgetManager.calculate_category_spending(transactions, month=month)

    @staticmethod
    def budget_summary(user: User, transactions: List[Transaction], focus_month) -> List[dict]:
        budgets = BudgetService.get_user_budgets(user)
        category_spending = BudgetService.calculate_category_spending(transactions, month=focus_month)
        summary = []
        for cat, limit in budgets.items():
            spent = float(category_spending.get(cat, 0.0))
            summary.append(
                {
                    "category": cat,
                    "spent": spent,
                    "limit": float(limit),
                    "remaining": float(limit) - spent,
                    "exceeded": spent > float(limit),
                    "nearing": spent >= 0.8 * float(limit) and spent <= float(limit),
                }
            )
        summary.sort(key=lambda x: x["category"])
        return summary
