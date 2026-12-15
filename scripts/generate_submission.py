"""Generate sealed-test predictions using the trained DeliverIQ model bundle.

Reads ONLY `data/processed/sealed_test_features.parquet` (never sealed_test_labels)
and saves `submissions/sealed_test_predictions.csv` preserving exact order_id mapping.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.database.repository import AnalyticsRepository
from app.ml.features import assert_no_leakage_columns, compute_engineered_features


def generate_predictions(output_path: Path | None = None, use_postgres: bool = True) -> Path:
    settings = get_settings()
    data_dir = settings.resolve_path(settings.data_dir)
    sub_dir = settings.resolve_path(settings.submissions_dir)
    sub_dir.mkdir(parents=True, exist_ok=True)

    features_path = data_dir / "processed" / "sealed_test_features.parquet"
    bundle_path = settings.resolve_path(settings.model_artifact_path)

    if not bundle_path.exists():
        raise FileNotFoundError(f"Missing trained model bundle at {bundle_path}")

    if use_postgres:
        repo = AnalyticsRepository()
        test_df = repo.extract_sealed_test_features_from_postgres()
        if test_df.empty:
            raise RuntimeError("No sealed_test rows found in PostgreSQL historical_orders.")
        if features_path.exists():
            pq_ids = pd.read_parquet(features_path, columns=["order_id"])["order_id"].astype(str).to_numpy()
            pg_ids = test_df["order_id"].astype(str).to_numpy()
            if len(pq_ids) != len(pg_ids) or not (pq_ids == pg_ids).all():
                raise RuntimeError(
                    "PostgreSQL sealed_test order_id sequence diverges from sealed_test_features.parquet. "
                    "Synchronize splits before generating submission."
                )
        source_label = "postgresql"
    else:
        if not features_path.exists():
            raise FileNotFoundError(f"Missing sealed test features at {features_path}")
        test_df = pd.read_parquet(features_path)
        source_label = "parquet"

    bundle = joblib.load(bundle_path)
    assert_no_leakage_columns(bundle["feature_columns"])

    baseline_min = float(bundle["default_baseline_min"])
    if bundle["selected_model"] == "CatBoost":
        x_mat = bundle["cb_preprocessor"].transform(test_df)
        preds = bundle["model"].predict(x_mat)
    else:
        feat_df = compute_engineered_features(test_df, default_baseline_min=baseline_min)
        x_mat = bundle["rf_preprocessor"].transform(feat_df)
        preds = bundle["model"].predict(x_mat)

    preds = np.round(np.clip(np.asarray(preds, dtype=np.float64), 5.0, 120.0), 2)

    out_df = pd.DataFrame(
        {
            "order_id": test_df["order_id"].astype(str),
            "predicted_delivery_time_min": preds,
        }
    )

    dest = output_path or (sub_dir / "sealed_test_predictions.csv")
    out_df.to_csv(dest, index=False)
    print(
        f"Generated {len(out_df):,} sealed-test predictions -> {dest} "
        f"(model={bundle['model_version']}, source={source_label})"
    )
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate sealed-test predictions CSV.")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument(
        "--from-parquet",
        action="store_true",
        help="Read sealed_test_features.parquet instead of extracting from PostgreSQL.",
    )
    args = parser.parse_args()
    generate_predictions(output_path=args.output, use_postgres=not args.from_parquet)


if __name__ == "__main__":
    main()
