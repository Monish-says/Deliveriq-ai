"""Training pipeline: Naive Median Baseline, Random Forest, and CatBoost Regressor.

Canonical data source: PostgreSQL `historical_orders` table (via AnalyticsRepository),
with explicit fingerprint verification, separated synthetic vs public evaluation
reporting, exact fitted parameter metadata, and comparison against archived v1.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor, Pool
from sklearn.ensemble import RandomForestRegressor

from app.core.config import get_settings
from app.database.repository import AnalyticsRepository
from app.ml.evaluate import (
    compute_grouped_error_breakdown,
    compute_regression_metrics,
    compute_residual_histogram,
    evaluate_festival_distribution_shift,
    sample_actual_vs_predicted,
)
from app.ml.explain import compute_catboost_global_importance, compute_rf_global_importance
from app.ml.features import (
    CATEGORICAL_FEATURES,
    MODEL_FEATURE_COLUMNS,
    TARGET_COLUMN,
    assert_no_leakage_columns,
    compute_engineered_features,
)
from app.ml.preprocessing import CatBoostTabularPreprocessor, prepare_rf_matrices
from scripts.prepare_data import build_festival_eval_slice


def _run_public_zomato_sanity_check(
    public_df: pd.DataFrame,
    seed: int,
    threads: int,
) -> Dict[str, Any]:
    """Run an internal chronological 70/15 validation check on real Zomato records only."""
    pub = public_df.sort_values(["prediction_timestamp", "order_id"]).reset_index(drop=True)
    if len(pub) < 500:
        return {"available": False, "reason": "Insufficient public rows"}

    n = len(pub)
    t_end = int(n * 0.70)
    v_end = int(n * 0.85)
    tr, va = pub.iloc[:t_end].copy(), pub.iloc[t_end:v_end].copy()
    y_tr = tr[TARGET_COLUMN].to_numpy(dtype=np.float64)
    y_va = va[TARGET_COLUMN].to_numpy(dtype=np.float64)
    median_val = float(np.median(y_tr))

    cb_prep = CatBoostTabularPreprocessor(default_baseline_min=median_val)
    x_tr = cb_prep.fit_transform(tr)
    x_va = cb_prep.transform(va)
    cb = CatBoostRegressor(
        iterations=350,
        learning_rate=0.08,
        depth=6,
        loss_function="MAE",
        eval_metric="MAE",
        random_seed=seed,
        thread_count=threads,
        allow_writing_files=False,
        verbose=0,
    )
    cb.fit(
        Pool(x_tr, y_tr, cat_features=CATEGORICAL_FEATURES),
        eval_set=Pool(x_va, y_va, cat_features=CATEGORICAL_FEATURES),
        early_stopping_rounds=40,
        verbose=False,
    )
    cb_pred = cb.predict(x_va)
    base_pred = np.full(len(y_va), median_val, dtype=np.float64)
    return {
        "available": True,
        "label": "Public-Source Zomato Chronological Holdout (2022-02-11 to 2022-04-06)",
        "public_train_count": int(len(tr)),
        "public_val_count": int(len(va)),
        "train_end": str(tr["prediction_timestamp"].max()),
        "val_start": str(va["prediction_timestamp"].min()),
        "val_end": str(va["prediction_timestamp"].max()),
        "baseline_val_metrics": compute_regression_metrics(y_va, base_pred),
        "catboost_val_metrics": compute_regression_metrics(y_va, cb_pred),
    }


def train_and_evaluate(
    seed: int | None = None,
    use_postgres: bool = True,
) -> Dict[str, Any]:
    """Train baseline + RF + CatBoost from canonical PostgreSQL data and persist winner."""
    settings = get_settings()
    seed = seed if seed is not None else settings.random_seed
    threads = settings.max_cpu_threads

    data_dir = settings.resolve_path(settings.data_dir)
    proc_dir = data_dir / "processed"
    meta_dir = data_dir / "metadata"
    artifacts_dir = settings.resolve_path(settings.artifacts_dir)
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    # Canonical extraction directly from PostgreSQL (ML-2 fix)
    lineage_manifest: Dict[str, Any]
    if use_postgres:
        repo = AnalyticsRepository()
        print("Extracting canonical train & validation datasets directly from PostgreSQL...", flush=True)
        train_df, val_df, lineage_manifest = repo.extract_training_dataset_from_postgres()
        public_df = repo.extract_public_orders_from_postgres()
        # Cache verified DB snapshot tagged with PostgreSQL fingerprint
        pg_cache_path = proc_dir / "pg_training_cache.parquet"
        pd.concat([train_df, val_df], ignore_index=True).to_parquet(pg_cache_path, index=False)
        (meta_dir / "training_lineage_manifest.json").write_text(
            json.dumps(lineage_manifest, indent=2), encoding="utf-8"
        )
        print(
            f"PostgreSQL extraction verified: total_db={lineage_manifest['total_db_rows']:,}, "
            f"train={len(train_df):,}, val={len(val_df):,}, fingerprint={lineage_manifest['dataset_fingerprint_sha256_16']}",
            flush=True,
        )
    else:
        train_path = proc_dir / "train.parquet"
        val_path = proc_dir / "val.parquet"
        hist_path = proc_dir / "historical_orders.parquet"
        if not train_path.exists() or not val_path.exists():
            raise FileNotFoundError("Processed train/val splits missing. Run scripts/prepare_data.py first.")
        train_df = pd.read_parquet(train_path)
        val_df = pd.read_parquet(val_path)
        hist_df = pd.read_parquet(hist_path) if hist_path.exists() else pd.concat([train_df, val_df])
        public_df = hist_df[~hist_df["is_synthetic"]].copy()
        lineage_manifest = {
            "canonical_source": "parquet_explicit_override",
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "dataset_fingerprint_sha256_16": "parquet-override",
        }

    assert_no_leakage_columns(MODEL_FEATURE_COLUMNS)

    y_train = train_df[TARGET_COLUMN].to_numpy(dtype=np.float64)
    y_val = val_df[TARGET_COLUMN].to_numpy(dtype=np.float64)
    train_median = float(np.median(y_train))

    # 1. Naive Median Baseline
    t0 = time.time()
    baseline_val_pred = np.full(len(y_val), train_median, dtype=np.float64)
    baseline_metrics = compute_regression_metrics(y_val, baseline_val_pred)
    baseline_time = round(time.time() - t0, 2)
    print(f"[1/3] Naive Median Baseline ({train_median:.1f} min) -> Val MAE: {baseline_metrics['mae']:.3f} min", flush=True)

    # 2. Random Forest Regressor
    t0 = time.time()
    rf_preproc, x_tr_rf, x_va_rf, rf_feat_names = prepare_rf_matrices(
        train_df, val_df, default_baseline_min=train_median
    )
    max_rf_samples = min(100000, len(train_df))
    rf_model = RandomForestRegressor(
        n_estimators=80,
        max_depth=16,
        min_samples_leaf=8,
        max_features=0.65,
        max_samples=max_rf_samples,
        n_jobs=threads,
        random_state=seed,
    )
    rf_model.fit(x_tr_rf, y_train)
    rf_val_pred = rf_model.predict(x_va_rf)
    rf_metrics = compute_regression_metrics(y_val, rf_val_pred)
    rf_time = round(time.time() - t0, 2)
    rf_actual_params = rf_model.get_params()
    print(f"[2/3] Random Forest Regressor ({rf_time}s) -> Val MAE: {rf_metrics['mae']:.3f} min, R2: {rf_metrics['r2']:.4f}", flush=True)

    # 3. CatBoost Regressor (optimizing MAE directly)
    t0 = time.time()
    cb_prep = CatBoostTabularPreprocessor(default_baseline_min=train_median)
    x_tr_cb = cb_prep.fit_transform(train_df)
    x_va_cb = cb_prep.transform(val_df)

    cb_model = CatBoostRegressor(
        iterations=550,
        learning_rate=0.085,
        depth=6,
        l2_leaf_reg=4.0,
        loss_function="MAE",
        eval_metric="MAE",
        random_seed=seed,
        thread_count=threads,
        allow_writing_files=False,
        verbose=150,
    )
    cb_model.fit(
        Pool(x_tr_cb, y_train, cat_features=CATEGORICAL_FEATURES),
        eval_set=Pool(x_va_cb, y_val, cat_features=CATEGORICAL_FEATURES),
        early_stopping_rounds=50,
        verbose=150,
    )
    cb_val_pred = cb_model.predict(x_va_cb)
    cb_metrics = compute_regression_metrics(y_val, cb_val_pred)
    cb_time = round(time.time() - t0, 2)
    print(f"[3/3] CatBoost Regressor ({cb_time}s) -> Val MAE: {cb_metrics['mae']:.3f} min, R2: {cb_metrics['r2']:.4f}", flush=True)

    # Select winner strictly by lowest validation MAE
    candidates = [
        {"model": "Naive median baseline", "train_seconds": baseline_time, **baseline_metrics},
        {"model": "Random Forest", "train_seconds": rf_time, **rf_metrics},
        {"model": "CatBoost", "train_seconds": cb_time, **cb_metrics},
    ]
    if cb_metrics["mae"] <= rf_metrics["mae"]:
        selected_name = "CatBoost"
        selected_pred = cb_val_pred
        selected_metrics = cb_metrics
    else:
        selected_name = "Random Forest"
        selected_pred = rf_val_pred
        selected_metrics = rf_metrics

    residuals = y_val - selected_pred
    err_q15 = float(np.quantile(residuals, 0.15))
    err_q85 = float(np.quantile(residuals, 0.85))

    print(f"Computing global + permutation importance for selected model: {selected_name}...", flush=True)
    if selected_name == "CatBoost":
        global_imp, perm_imp = compute_catboost_global_importance(cb_model, x_va_cb, y_val, seed=seed)
    else:
        x_va_eng = compute_engineered_features(val_df, default_baseline_min=train_median)
        global_imp, perm_imp = compute_rf_global_importance(
            rf_model, rf_preproc, rf_feat_names, x_va_eng, y_val, seed=seed
        )

    error_by_zone = compute_grouped_error_breakdown(val_df, y_val, selected_pred, "city_zone", top_n=25)
    error_by_traffic = compute_grouped_error_breakdown(val_df, y_val, selected_pred, "traffic_level", top_n=10)
    error_by_weather = compute_grouped_error_breakdown(val_df, y_val, selected_pred, "weather_condition", top_n=10)
    residual_hist = compute_residual_histogram(y_val, selected_pred, bins=20)
    avp_sample = sample_actual_vs_predicted(val_df, y_val, selected_pred, n_samples=220, seed=seed)

    # Festival shift evaluation derived directly from canonical PostgreSQL val_df
    fest_df = build_festival_eval_slice(val_df, seed=seed)
    if selected_name == "CatBoost":
        fest_pred = cb_model.predict(cb_prep.transform(fest_df))
    else:
        fest_pred = rf_model.predict(rf_preproc.transform(compute_engineered_features(fest_df, train_median)))
    festival_report = evaluate_festival_distribution_shift(fest_df, fest_pred)

    # Separate real public Zomato chronological sanity check
    public_sanity = _run_public_zomato_sanity_check(public_df, seed=seed, threads=threads)

    # Explicit evaluation provenance separation (ML-3 fix)
    val_synth_pct = round(100.0 * float(val_df["is_synthetic"].mean()), 2)
    train_pub_cnt = int((~train_df["is_synthetic"]).sum())
    train_syn_cnt = int(train_df["is_synthetic"].sum())
    evaluation_provenance = {
        "canonical_training_source": lineage_manifest.get("canonical_source"),
        "dataset_fingerprint": lineage_manifest.get("dataset_fingerprint_sha256_16"),
        "combined_training_provenance": {
            "total_train_rows": int(len(train_df)),
            "public_zomato_rows": train_pub_cnt,
            "synthetic_rows": train_syn_cnt,
            "train_window": f"{train_df['prediction_timestamp'].min()} -> {train_df['prediction_timestamp'].max()}",
        },
        "synthetic_chronological_validation": {
            "label": "Synthetic-Source Chronological Validation (2022-10-10 to 2022-12-06)",
            "val_rows": int(len(val_df)),
            "synthetic_pct": val_synth_pct,
            "public_rows": int((~val_df["is_synthetic"]).sum()),
            "metrics": selected_metrics,
            "disclaimer": (
                "Because public Zomato records end on 2022-04-06, the chronological validation split "
                "contains synthetic observations only and measures model accuracy on the synthetic distribution."
            ),
        },
        "public_zomato_chronological_holdout": public_sanity,
    }

    # Compare against preserved v1 baseline if archived
    v1_comparison = {}
    v1_comp_path = artifacts_dir / "archive_v1" / "model_comparison.json"
    if v1_comp_path.exists():
        v1_data = json.loads(v1_comp_path.read_text(encoding="utf-8"))
        v1_cb = next((r for r in v1_data.get("model_comparison", []) if r.get("model") == "CatBoost"), {})
        if v1_cb:
            v1_comparison = {
                "v1_model_version": v1_data.get("model_version"),
                "v1_val_mae": v1_cb.get("mae"),
                "v1_val_rmse": v1_cb.get("rmse"),
                "v1_val_r2": v1_cb.get("r2"),
                "remediated_val_mae": selected_metrics["mae"],
                "remediated_val_rmse": selected_metrics["rmse"],
                "remediated_val_r2": selected_metrics["r2"],
                "mae_delta": round(selected_metrics["mae"] - float(v1_cb["mae"]), 4),
            }

    split_manifest = {
        "total_records": int(lineage_manifest.get("total_db_rows", len(train_df) + len(val_df))),
        "train_count": int(len(train_df)),
        "val_count": int(len(val_df)),
        "sealed_test_count": int(lineage_manifest.get("sealed_test_excluded_rows", 75000)),
        "train_start": str(train_df["prediction_timestamp"].min()),
        "train_end": str(train_df["prediction_timestamp"].max()),
        "val_start": str(val_df["prediction_timestamp"].min()),
        "val_end": str(val_df["prediction_timestamp"].max()),
        "train_public_count": train_pub_cnt,
        "train_synthetic_count": train_syn_cnt,
    }

    model_version = f"deliveriq-{selected_name.lower().replace(' ', '_')}-v1.1.0"
    bundle: Dict[str, Any] = {
        "selected_model": selected_name,
        "model_version": model_version,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "feature_columns": list(MODEL_FEATURE_COLUMNS),
        "categorical_features": list(CATEGORICAL_FEATURES),
        "default_baseline_min": train_median,
        "residual_q15_min": round(err_q15, 3),
        "residual_q85_min": round(err_q85, 3),
        "validation_metrics": selected_metrics,
        "lineage_manifest": lineage_manifest,
        "model": cb_model if selected_name == "CatBoost" else rf_model,
        "cb_preprocessor": cb_prep,
        "rf_preprocessor": rf_preproc if selected_name == "Random Forest" else None,
        "rf_feature_names": rf_feat_names if selected_name == "Random Forest" else [],
    }
    bundle_path = settings.resolve_path(settings.model_artifact_path)
    joblib.dump(bundle, bundle_path, compress=3)
    print(f"Saved model bundle to {bundle_path}", flush=True)

    comparison_payload = {
        "model_version": model_version,
        "selected_model": selected_name,
        "trained_at_utc": bundle["trained_at_utc"],
        "lineage_manifest": lineage_manifest,
        "evaluation_provenance": evaluation_provenance,
        "v1_baseline_comparison": v1_comparison,
        "training_config": {
            "seed": seed,
            "threads": threads,
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "feature_count": len(MODEL_FEATURE_COLUMNS),
            "catboost_params": {
                "iterations": 550,
                "best_iteration": int(cb_model.get_best_iteration() or 550),
                "learning_rate": 0.085,
                "depth": 6,
                "loss_function": "MAE",
            },
            # ML-1 fix: exact fitted RandomForest parameters
            "rf_params": {
                "n_estimators": int(rf_actual_params["n_estimators"]),
                "max_depth": rf_actual_params["max_depth"],
                "min_samples_leaf": rf_actual_params["min_samples_leaf"],
                "max_features": rf_actual_params["max_features"],
                "max_samples": rf_actual_params["max_samples"],
            },
        },
        "split_summary": split_manifest,
        "model_comparison": candidates,
        "public_zomato_chronological_check": public_sanity,
        "error_by_zone": error_by_zone,
        "error_by_traffic": error_by_traffic,
        "error_by_weather": error_by_weather,
        "residual_histogram": residual_hist,
        "actual_vs_predicted_sample": avp_sample,
    }
    (artifacts_dir / "model_comparison.json").write_text(json.dumps(comparison_payload, indent=2), encoding="utf-8")

    explain_payload = {
        "selected_model": selected_name,
        "model_version": model_version,
        "global_feature_importance": global_imp,
        "permutation_importance": perm_imp,
    }
    (artifacts_dir / "explainability.json").write_text(json.dumps(explain_payload, indent=2), encoding="utf-8")
    (artifacts_dir / "festival_shift_report.json").write_text(json.dumps(festival_report, indent=2), encoding="utf-8")
    print(f"Training complete. Winner: {selected_name} (Synthetic Val MAE: {selected_metrics['mae']:.3f} min)", flush=True)
    return comparison_payload
