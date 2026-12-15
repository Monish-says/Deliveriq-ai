"""Tests for chronological splitting, leakage prevention, causal history, and ML inference."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from app.core.config import get_settings
from app.ml.features import (
    FEATURE_SOURCE_CLASSIFICATION,
    LEAKAGE_AND_ID_COLUMNS,
    MODEL_FEATURE_COLUMNS,
    assert_no_leakage_columns,
)
from app.ml.inference import ModelInferenceService
from app.schemas.prediction import PredictionRequest
from scripts.generate_data import generate_synthetic_orders
from scripts.prepare_data import chronological_split, clean_synthetic_df, compute_causal_history_features


def test_leakage_guard_rejects_post_prediction_columns():
    for forbidden in [
        "actual_prep_time_min",
        "pickup_timestamp",
        "delivered_at",
        "actual_delivery_time_min",
    ]:
        with pytest.raises(ValueError, match="Leakage guard"):
            assert_no_leakage_columns(["distance_km", forbidden])
    assert_no_leakage_columns(MODEL_FEATURE_COLUMNS)


def test_chronological_split_preserves_ordering_and_sealed_test_size():
    syn, _ = clean_synthetic_df(generate_synthetic_orders(n_rows=400, seed=42))
    syn = compute_causal_history_features(syn)
    train_df, val_df, test_df, manifest = chronological_split(syn)

    assert len(test_df) / len(syn) >= 0.15
    assert manifest["sealed_test_pct"] >= 15.0
    assert train_df["prediction_timestamp"].max() < val_df["prediction_timestamp"].min()
    assert val_df["prediction_timestamp"].max() < test_df["prediction_timestamp"].min()
    assert set(train_df["order_id"]).isdisjoint(val_df["order_id"])
    assert set(val_df["order_id"]).isdisjoint(test_df["order_id"])


def test_causal_history_sweep_excludes_in_flight_and_future_orders():
    base = pd.Timestamp("2022-06-01 18:00:00+05:30")
    df = pd.DataFrame(
        [
            # Order 1: placed 18:00, finishes 18:45 (45 min) -> still in flight at 18:35!
            {
                "order_id": "O1",
                "prediction_timestamp": base,
                "delivered_at": base + pd.Timedelta(minutes=45),
                "rider_id": "R1",
                "city_zone": "Mumbai - Metropolitan",
                "actual_delivery_time_min": 45.0,
            },
            # Order 2: placed 18:10, finishes 18:30 (20 min) -> completed BEFORE 18:35!
            {
                "order_id": "O2",
                "prediction_timestamp": base + pd.Timedelta(minutes=10),
                "delivered_at": base + pd.Timedelta(minutes=30),
                "rider_id": "R1",
                "city_zone": "Mumbai - Metropolitan",
                "actual_delivery_time_min": 20.0,
            },
            # Order 3: placed 18:35 -> MUST see ONLY O2 (20.0), NOT O1 (45.0)!
            {
                "order_id": "O3",
                "prediction_timestamp": base + pd.Timedelta(minutes=35),
                "delivered_at": base + pd.Timedelta(minutes=65),
                "rider_id": "R1",
                "city_zone": "Mumbai - Metropolitan",
                "actual_delivery_time_min": 30.0,
            },
            # Order 4: placed 18:50 -> sees both O2 and O1 (avg = 32.5)
            {
                "order_id": "O4",
                "prediction_timestamp": base + pd.Timedelta(minutes=50),
                "delivered_at": base + pd.Timedelta(minutes=75),
                "rider_id": "R1",
                "city_zone": "Mumbai - Metropolitan",
                "actual_delivery_time_min": 25.0,
            },
        ]
    )
    out = compute_causal_history_features(df).set_index("order_id")
    assert pd.isna(out.loc["O1", "rider_hist_avg_20"])
    assert out.loc["O1", "rider_hist_order_count"] == 0

    assert pd.isna(out.loc["O2", "rider_hist_avg_20"])
    assert out.loc["O2", "rider_hist_order_count"] == 0

    assert out.loc["O3", "rider_hist_order_count"] == 1
    assert out.loc["O3", "rider_hist_avg_20"] == 20.0

    assert out.loc["O4", "rider_hist_order_count"] == 2
    assert out.loc["O4", "rider_hist_avg_20"] == 32.5


def test_sealed_test_features_contain_no_target_columns():
    settings = get_settings()
    feat_path = settings.resolve_path(settings.data_dir) / "processed" / "sealed_test_features.parquet"
    if not feat_path.exists():
        pytest.skip("Prepared dataset not generated yet")
    cols = set(pd.read_parquet(feat_path).columns)
    for forbidden in {"actual_delivery_time_min", "actual_prep_time_min", "delivered_at", "pickup_timestamp"}:
        assert forbidden not in cols


def test_trained_model_inference_and_shap_additivity():
    settings = get_settings()
    bundle_path = settings.resolve_path(settings.model_artifact_path)
    if not bundle_path.exists():
        pytest.skip("Trained model bundle not yet persisted")

    svc = ModelInferenceService(artifact_path=bundle_path)
    req = PredictionRequest(
        city="Mumbai",
        urbanization_category="Metropolitan",
        city_zone="Mumbai - Central",
        distance_km=6.2,
        estimated_prep_time_min=14.0,
        order_hour=20,
        order_day=5,
        weather_condition="Rainy",
        temperature_c=23.0,
        rainfall_mm=4.5,
        traffic_level="High",
        rider_rating=4.7,
        active_rider_orders=2,
        vehicle_type="motorcycle",
        vehicle_condition=1,
        order_type="Meal",
        is_festival=False,
    )
    pred = svc.predict(req)
    exp = svc.explain(req)

    assert 5.0 <= pred.predicted_delivery_time_min <= 120.0
    assert pred.expected_range_low_min <= pred.predicted_delivery_time_min <= pred.expected_range_high_min
    assert pred.prediction_id.startswith("pred-")
    assert len(pred.input_summary) == len(MODEL_FEATURE_COLUMNS)
    assert len(pred.top_factors) > 0
    assert len(exp.contributions) == len(MODEL_FEATURE_COLUMNS)
    # SHAP attributions should reconstruct predicted duration cleanly
    shap_sum = exp.base_value_min + sum(c.contribution_min for c in exp.contributions)
    assert abs(shap_sum - exp.predicted_delivery_time_min) < 0.6


def test_prediction_feature_classification_and_metadata_consistency():
    import json

    assert set(MODEL_FEATURE_COLUMNS).issubset(set(FEATURE_SOURCE_CLASSIFICATION.keys()))
    assert set(MODEL_FEATURE_COLUMNS).isdisjoint(LEAKAGE_AND_ID_COLUMNS)

    settings = get_settings()
    comp_path = settings.resolve_path(settings.artifacts_dir) / "model_comparison.json"
    if not comp_path.exists():
        pytest.skip("model_comparison.json not yet generated")
    report = json.loads(comp_path.read_text(encoding="utf-8"))
    # Verify RF n_estimators reported matches actual estimator config
    assert report["training_config"]["rf_params"]["n_estimators"] == 80
    assert "evaluation_provenance" in report
    assert "synthetic_chronological_validation" in report["evaluation_provenance"]
