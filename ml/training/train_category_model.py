"""Train transaction categorization model from labeled CSV data."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "sample_transactions.csv"
OUT = ROOT / "ml" / "models"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    df = pd.read_csv(DATA)
    df = df[df["category"].notna() & (df["category"].astype(str).str.strip() != "")]
    df["text"] = (df["description"].fillna("") + " " + df["merchant"].fillna("")).str.lower()

    X_train, X_test, y_train, y_test = train_test_split(
        df["text"], df["category"], test_size=0.2, random_state=42, stratify=df["category"]
    )

    vectorizer = TfidfVectorizer(max_features=1000, min_df=1)
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    encoder = LabelEncoder()
    y_train_enc = encoder.fit_transform(y_train)
    y_test_enc = encoder.transform(y_test)

    model = LogisticRegression(max_iter=1000, random_state=42)
    model.fit(X_train_vec, y_train_enc)
    preds = model.predict(X_test_vec)

    metrics = {
        "accuracy": float(accuracy_score(y_test_enc, preds)),
        "f1_weighted": float(f1_score(y_test_enc, preds, average="weighted")),
        "report": classification_report(y_test_enc, preds, output_dict=True),
        "train_size": int(len(X_train)),
        "test_size": int(len(X_test)),
    }

    bundle = {"vectorizer": vectorizer, "classifier": model, "label_encoder": encoder, "metrics": metrics}
    joblib.dump(bundle, OUT / "category_model.joblib")

    metadata = json.loads((OUT / "metadata.json").read_text(encoding="utf-8")) if (OUT / "metadata.json").exists() else {}
    metadata["category_model"] = {
        "version": "1.0.0",
        "trained_at": datetime.utcnow().isoformat(),
        "dataset": str(DATA),
        "metrics": metrics,
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
