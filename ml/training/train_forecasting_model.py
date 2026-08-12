"""Train spending forecast regressor from monthly expense totals."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "sample_transactions.csv"
OUT = ROOT / "ml" / "models"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    df = pd.read_csv(DATA)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df[df["amount"] < 0].copy()
    df["month"] = df["timestamp"].dt.to_period("M").astype(str)
    monthly = df.groupby("month")["amount"].apply(lambda s: np.abs(s).sum()).sort_index()
    values = monthly.values.astype(float)
    if len(values) < 3:
        raise SystemExit("Need at least 3 months of expense data for forecasting.")

    X = []
    y = []
    for i in range(2, len(values)):
        X.append([i, values[i - 1], np.mean(values[:i])])
        y.append(values[i])
    X = np.array(X)
    y = np.array(y)

    model = LinearRegression()
    model.fit(X, y)
    preds = model.predict(X)
    metrics = {
        "mae": float(mean_absolute_error(y, preds)),
        "r2": float(r2_score(y, preds)),
        "train_size": int(len(y)),
    }

    bundle = {"model": model, "monthly_totals": values.tolist(), "metrics": metrics}
    joblib.dump(bundle, OUT / "spending_forecast_model.joblib")

    metadata = json.loads((OUT / "metadata.json").read_text(encoding="utf-8")) if (OUT / "metadata.json").exists() else {}
    metadata["spending_forecast_model"] = {
        "version": "1.0.0",
        "trained_at": datetime.utcnow().isoformat(),
        "dataset": str(DATA),
        "metrics": metrics,
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
