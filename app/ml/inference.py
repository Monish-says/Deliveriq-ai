"""Safe model loading, single-order inference, and local SHAP explanation."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import joblib
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.ml.explain import explain_single_prediction
from app.ml.features import FEATURE_SOURCE_CLASSIFICATION, assert_no_leakage_columns
from app.schemas.prediction import ExplainResponse, PredictionRequest, PredictionResponse


class ModelUnavailableError(RuntimeError):
    """Raised when the trained model artifact is missing or cannot be loaded."""


class ModelInferenceService:
    """Thread-safe inference & explanation wrapper around the persisted model bundle."""

    def __init__(self, artifact_path: Optional[Path] = None) -> None:
        settings = get_settings()
        self.artifact_path = artifact_path or settings.resolve_path(settings.model_artifact_path)
        self.delay_threshold_min = float(settings.delay_threshold_min)
        self._lock = threading.Lock()
        self._bundle: Optional[Dict[str, Any]] = None
        self._load_error: Optional[str] = None

    def load(self, force: bool = False) -> Dict[str, Any]:
        with self._lock:
            if self._bundle is not None and not force:
                return self._bundle
            if not self.artifact_path.exists():
                self._load_error = f"Model bundle not found at {self.artifact_path}"
                raise ModelUnavailableError(self._load_error)
            try:
                bundle = joblib.load(self.artifact_path)
                assert_no_leakage_columns(bundle.get("feature_columns", []))
                self._bundle = bundle
                self._load_error = None
                return self._bundle
            except Exception as exc:
                self._load_error = f"Failed to load model bundle: {exc}"
                raise ModelUnavailableError(self._load_error) from exc

    @property
    def is_loaded(self) -> bool:
        return self._bundle is not None

    @property
    def model_version(self) -> str:
        if self._bundle is not None:
            return str(self._bundle.get("model_version", "unknown"))
        return "unavailable"

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error

    def _request_to_raw_df(self, req: PredictionRequest, baseline_min: float) -> tuple[pd.DataFrame, Dict[str, Any]]:
        is_weekend = req.is_weekend if req.is_weekend is not None else (req.order_day >= 5)
        is_peak = req.order_hour in {12, 13, 14, 19, 20, 21, 22}
        rider_hist_avg = req.rider_hist_avg_20 if req.rider_hist_avg_20 is not None else baseline_min
        zone_prev_avg = (
            req.zone_prev_hour_avg_delivery if req.zone_prev_hour_avg_delivery is not None else baseline_min
        )
        row = {
            "city": req.city,
            "canonical_city_name": req.city,
            "urbanization_category": req.urbanization_category,
            "city_zone": req.city_zone,
            "distance_km": req.distance_km,
            "estimated_prep_time_min": req.estimated_prep_time_min,
            "order_hour": req.order_hour,
            "order_day": req.order_day,
            "is_weekend": is_weekend,
            "is_peak_hour": is_peak,
            "is_festival": req.is_festival,
            "weather_condition": req.weather_condition,
            "temperature_c": req.temperature_c,
            "rainfall_mm": req.rainfall_mm,
            "traffic_level": req.traffic_level,
            "rider_rating": req.rider_rating,
            "active_rider_orders": req.active_rider_orders,
            "vehicle_type": req.vehicle_type,
            "vehicle_condition": req.vehicle_condition,
            "order_type": req.order_type,
            "rider_hist_avg_20": rider_hist_avg,
            "rider_hist_order_count": req.rider_hist_order_count,
            "zone_prev_hour_avg_delivery": zone_prev_avg,
            "zone_prev_hour_order_count": req.zone_prev_hour_order_count,
        }
        return pd.DataFrame([row]), row

    def _predict_and_transform(self, req: PredictionRequest) -> tuple[Dict[str, Any], float, pd.DataFrame, Dict[str, Any]]:
        bundle = self.load()
        baseline_min = float(bundle.get("default_baseline_min", 26.0))
        raw_df, raw_display = self._request_to_raw_df(req, baseline_min)
        cb_prep = bundle["cb_preprocessor"]
        transformed = cb_prep.transform(raw_df)

        if bundle["selected_model"] == "CatBoost":
            pred = float(bundle["model"].predict(transformed)[0])
        else:
            mat = bundle["rf_preprocessor"].transform(transformed)
            pred = float(bundle["model"].predict(mat)[0])

        pred = float(np.clip(pred, 6.0, 120.0))
        return bundle, pred, transformed, raw_display

    @staticmethod
    def _build_input_summary(transformed: pd.DataFrame) -> Dict[str, Any]:
        row = transformed.iloc[0]
        summary: Dict[str, Any] = {}
        for col in transformed.columns:
            val = row[col]
            if isinstance(val, (np.floating, float)):
                summary[col] = round(float(val), 4)
            elif isinstance(val, (np.integer, int)):
                summary[col] = int(val)
            else:
                summary[col] = str(val)
        return summary

    def predict(self, req: PredictionRequest) -> PredictionResponse:
        bundle, pred, transformed, raw_display = self._predict_and_transform(req)
        _, _, contributions, summary = explain_single_prediction(bundle, transformed, raw_display, pred)

        q15 = float(bundle.get("residual_q15_min", -4.5))
        q85 = float(bundle.get("residual_q85_min", 4.5))
        low_min = max(5.0, round(pred + q15, 1))
        high_min = max(low_min + 1.0, round(pred + q85, 1))

        if pred >= self.delay_threshold_min:
            risk = "high"
        elif pred >= self.delay_threshold_min - 7.0:
            risk = "moderate"
        else:
            risk = "low"

        ts = req.prediction_timestamp or datetime.now(timezone.utc)
        feature_cols = list(transformed.columns)
        feature_sources = {
            col: FEATURE_SOURCE_CLASSIFICATION.get(col, "derived")
            for col in feature_cols
        }

        return PredictionResponse(
            prediction_id=f"pred-{uuid.uuid4().hex[:12]}",
            predicted_delivery_time_min=round(pred, 2),
            expected_range_low_min=low_min,
            expected_range_high_min=high_min,
            delay_risk_level=risk,
            is_likely_delayed=pred >= self.delay_threshold_min,
            delay_threshold_min=self.delay_threshold_min,
            model_name=str(bundle["selected_model"]),
            model_version=str(bundle["model_version"]),
            prediction_timestamp=ts,
            input_source=req.input_source,
            weather_source=req.weather_source,
            input_summary=self._build_input_summary(transformed),
            feature_sources=feature_sources,
            top_factors=contributions[:6],
            summary_explanation=summary,
        )

    def explain(self, req: PredictionRequest) -> ExplainResponse:
        bundle, pred, transformed, raw_display = self._predict_and_transform(req)
        base_val, method, contributions, summary = explain_single_prediction(
            bundle, transformed, raw_display, pred
        )
        return ExplainResponse(
            predicted_delivery_time_min=round(pred, 2),
            base_value_min=base_val,
            model_name=str(bundle["selected_model"]),
            model_version=str(bundle["model_version"]),
            method=method,
            contributions=contributions,
            summary_explanation=summary,
        )


_service_singleton: Optional[ModelInferenceService] = None


def get_inference_service() -> ModelInferenceService:
    global _service_singleton
    if _service_singleton is None:
        _service_singleton = ModelInferenceService()
    return _service_singleton
