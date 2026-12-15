import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import joblib

from src.pipeline import FinanceMLPipeline
from app.services.data_loader import DatabaseDataLoader

logger = logging.getLogger(__name__)

_pipeline_cache: Dict[int, FinanceMLPipeline] = {}


class PipelineService:
    @staticmethod
    def get_pipeline(user) -> FinanceMLPipeline:
        user_key = user.id
        if user_key not in _pipeline_cache:
            loader = DatabaseDataLoader(user)
            pipeline = FinanceMLPipeline(
                data_loader=loader,
                anomaly_contamination=0.05,
                z_score_threshold=3.0,
                expense_n_clusters=3,
                categorization_classifier="logistic_regression",
                random_state=42,
            )
            PipelineService._load_pretrained_models(pipeline)
            txs = loader.load_transactions()
            if len(txs) >= 2:
                try:
                    pipeline.train(user_id=user.username)
                except Exception as exc:
                    logger.warning("Pipeline train skipped for user %s: %s", user.username, exc)
            _pipeline_cache[user_key] = pipeline
        return _pipeline_cache[user_key]

    @staticmethod
    def invalidate(user_id: int) -> None:
        _pipeline_cache.pop(user_id, None)

    @staticmethod
    def _load_pretrained_models(pipeline: FinanceMLPipeline) -> None:
        models_dir = Path(__file__).resolve().parents[2] / "ml" / "models"
        category_path = models_dir / "category_model.joblib"
        anomaly_path = models_dir / "anomaly_model.joblib"

        if category_path.exists():
            try:
                bundle = joblib.load(category_path)
                categorizer = pipeline.transaction_categorizer
                categorizer.vectorizer = bundle["vectorizer"]
                categorizer.classifier = bundle["classifier"]
                categorizer.label_encoder = bundle["label_encoder"]
                categorizer._is_fitted = True
            except Exception as exc:
                logger.warning("Failed to load category model: %s", exc)

        if anomaly_path.exists():
            try:
                bundle = joblib.load(anomaly_path)
                detector = pipeline.anomaly_detector
                detector._isolation_forest = bundle["model"]
                detector._amount_mean = bundle.get("amount_mean", 0.0)
                detector._amount_std = bundle.get("amount_std", 1.0)
                detector._is_fitted = True
            except Exception as exc:
                logger.warning("Failed to load anomaly model: %s", exc)

    @staticmethod
    def artifacts_present() -> bool:
        models_dir = Path(__file__).resolve().parents[2] / "ml" / "models"
        required = (
            "category_model.joblib",
            "anomaly_model.joblib",
            "spending_forecast_model.joblib",
        )
        return all((models_dir / name).is_file() for name in required)

    @staticmethod
    def get_model_metadata() -> Dict[str, Any]:
        meta_path = Path(__file__).resolve().parents[2] / "ml" / "models" / "metadata.json"
        if not meta_path.exists():
            return {}
        try:
            return json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
