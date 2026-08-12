"""Train anomaly detection model from transaction amounts."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "sample_transactions.csv"
OUT = ROOT / "ml" / "models"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    df = pd.read_csv(DATA)
    amounts = np.abs(df["amount"].astype(float).values).reshape(-1, 1)
    model = IsolationForest(contamination=0.05, random_state=42)
    model.fit(amounts)

    scores = -model.score_samples(amounts)
    metrics = {
        "train_size": int(len(amounts)),
        "mean_anomaly_score": float(np.mean(scores)),
        "std_anomaly_score": float(np.std(scores)),
    }

    bundle = {
        "model": model,
        "amount_mean": float(np.mean(amounts)),
        "amount_std": float(np.std(amounts) or 1.0),
        "metrics": metrics,
    }
    joblib.dump(bundle, OUT / "anomaly_model.joblib")

    metadata = json.loads((OUT / "metadata.json").read_text(encoding="utf-8")) if (OUT / "metadata.json").exists() else {}
    metadata["anomaly_model"] = {
        "version": "1.0.0",
        "trained_at": datetime.utcnow().isoformat(),
        "dataset": str(DATA),
        "metrics": metrics,
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
