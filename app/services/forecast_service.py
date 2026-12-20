import json
from pathlib import Path
from typing import Dict, Optional

import joblib
import numpy as np


class ForecastService:
    @staticmethod
    def _load_bundle(name: str) -> Optional[dict]:
        path = Path(__file__).resolve().parents[2] / "ml" / "models" / f"{name}.joblib"
        if not path.exists():
            return None
        return joblib.load(path)

    @staticmethod
    def _personal_expense_months(transactions) -> list:
        buckets = {}
        for item in transactions or []:
            amount = float(getattr(item, "amount", 0) or 0)
            if amount >= 0:
                continue
            stamp = getattr(item, "timestamp", None)
            if stamp is None:
                continue
            key = (stamp.year, stamp.month)
            buckets[key] = buckets.get(key, 0.0) + abs(amount)
        return [buckets[key] for key in sorted(buckets)]

    @staticmethod
    def _latest_month_income(transactions) -> float:
        latest = None
        total = 0.0
        for item in transactions or []:
            stamp = getattr(item, "timestamp", None)
            if stamp is None:
                continue
            key = (stamp.year, stamp.month)
            amount = float(getattr(item, "amount", 0) or 0)
            if latest is None or key > latest:
                latest = key
                total = amount if amount > 0 else 0.0
            elif key == latest and amount > 0:
                total += amount
        return total

    @classmethod
    def spending_forecast(cls, transactions) -> Dict:
        monthly = cls._personal_expense_months(transactions)
        if len(monthly) < 2:
            return {"available": False, "reason": "Not enough personal transaction history."}

        bundle = cls._load_bundle("spending_forecast_model")
        if not bundle or "model" not in bundle:
            return {"available": False, "reason": "Forecast model not trained yet."}

        model = bundle["model"]
        X = np.array([[len(monthly), monthly[-1], np.mean(monthly)]])
        pred = float(model.predict(X)[0])
        return {
            "available": True,
            "next_month_spending": round(max(0.0, pred), 2),
            "historical_months": len(monthly),
            "metrics": bundle.get("metrics", {}),
        }

    @classmethod
    def cashflow_forecast(cls, transactions, monthly_income: float) -> Dict:
        spending = cls.spending_forecast(transactions)
        if not spending.get("available"):
            return spending

        income = cls._latest_month_income(transactions)
        projected_expenses = spending["next_month_spending"]
        projected_savings = income - projected_expenses
        return {
            "available": True,
            "projected_income": round(income, 2),
            "projected_expenses": projected_expenses,
            "projected_savings": round(projected_savings, 2),
            "projected_balance_change": round(projected_savings, 2),
            "metrics": spending.get("metrics", {}),
        }

    @staticmethod
    def metadata() -> Dict:
        meta_path = Path(__file__).resolve().parents[2] / "ml" / "models" / "metadata.json"
        if not meta_path.exists():
            return {}
        return json.loads(meta_path.read_text(encoding="utf-8"))
