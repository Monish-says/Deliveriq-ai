"""Validate sealed-test prediction submission integrity without exposing test labels."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings


def validate_submission_file(pred_path: Path, features_path: Path) -> dict:
    if not pred_path.exists():
        raise FileNotFoundError(f"Prediction file not found: {pred_path}")
    if not features_path.exists():
        raise FileNotFoundError(f"Sealed test features file not found: {features_path}")

    preds = pd.read_csv(pred_path)
    feats = pd.read_parquet(features_path, columns=["order_id"])

    required_cols = {"order_id", "predicted_delivery_time_min"}
    if not required_cols.issubset(preds.columns):
        raise ValueError(f"Missing required columns {required_cols - set(preds.columns)}")

    if len(preds) != len(feats):
        raise ValueError(f"Row count mismatch: predictions={len(preds)} vs sealed_test={len(feats)}")

    if preds["order_id"].duplicated().any():
        dup_cnt = int(preds["order_id"].duplicated().sum())
        raise ValueError(f"Found {dup_cnt} duplicate order_ids in predictions")

    if not (preds["order_id"].astype(str).to_numpy() == feats["order_id"].astype(str).to_numpy()).all():
        raise ValueError("Row ordering / order_id mapping mismatch against sealed_test_features.parquet")

    vals = pd.to_numeric(preds["predicted_delivery_time_min"], errors="coerce")
    if vals.isna().any():
        raise ValueError(f"Found {int(vals.isna().sum())} missing or non-numeric predictions")
    if not np.isfinite(vals.to_numpy()).all():
        raise ValueError("Found Inf/-Inf values in predictions")
    if (vals <= 0).any():
        raise ValueError(f"Found {int((vals <= 0).sum())} non-positive (<=0) predicted durations")

    summary = {
        "valid": True,
        "prediction_file": str(pred_path),
        "row_count": int(len(preds)),
        "min_pred_min": round(float(vals.min()), 2),
        "median_pred_min": round(float(vals.median()), 2),
        "mean_pred_min": round(float(vals.mean()), 2),
        "max_pred_min": round(float(vals.max()), 2),
    }
    print("Submission validation PASSED:", json.dumps(summary, indent=2))
    return summary


def main() -> None:
    settings = get_settings()
    sub_dir = settings.resolve_path(settings.submissions_dir)
    data_dir = settings.resolve_path(settings.data_dir)

    parser = argparse.ArgumentParser(description="Validate sealed-test predictions CSV.")
    parser.add_argument("--predictions", type=Path, default=sub_dir / "sealed_test_predictions.csv")
    parser.add_argument("--features", type=Path, default=data_dir / "processed" / "sealed_test_features.parquet")
    args = parser.parse_args()
    validate_submission_file(args.predictions, args.features)


if __name__ == "__main__":
    main()
