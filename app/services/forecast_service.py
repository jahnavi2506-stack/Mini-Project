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

    @classmethod
    def spending_forecast(cls, transactions) -> Dict:
        bundle = cls._load_bundle("spending_forecast_model")
        if not bundle:
            return {"available": False, "reason": "Forecast model not trained yet."}

        monthly = bundle.get("monthly_totals") or []
        if len(monthly) < 2:
            return {"available": False, "reason": "Insufficient historical data."}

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

        income = float(monthly_income or 0.0)
        projected_expenses = spending["next_month_spending"]
        projected_savings = max(0.0, income - projected_expenses)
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
