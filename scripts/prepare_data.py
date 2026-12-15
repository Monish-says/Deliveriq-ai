"""Canonical data cleaning, causal SQL-equivalent feature computation, and chronological splitting.

Combines the public Zomato dataset (allenborochin/zomato_delivery_EDA) and
stochastically generated synthetic records into a single canonical schema,
computes strictly leakage-safe as-of historical features, and saves:
- data/processed/historical_orders.parquet
- data/processed/train.parquet
- data/processed/val.parquet
- data/processed/sealed_test_features.parquet  (no target labels!)
- data/processed/sealed_test_labels.parquet    (kept strictly separate)
- data/processed/festival_shift_eval.parquet
- data/metadata/split_manifest.json
- data/metadata/data_quality_report.json
"""

from __future__ import annotations

import argparse
import heapq
import json
import sys
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.ml.features import LEAKAGE_AND_ID_COLUMNS, TARGET_COLUMN
from app.ml.geo import assign_spatial_zones_vectorized, normalize_urbanization_category, resolve_canonical_city
from scripts.generate_data import CITY_CATALOG


def _parse_zomato_time_series(date_series: pd.Series, time_series: pd.Series) -> pd.Series:
    """Parse DD-MM-YYYY date + messy Zomato time strings (HH:MM, 24:xx, Excel day fractions)."""
    base_dates = pd.to_datetime(date_series, format="%d-%m-%Y", errors="coerce")
    result = pd.Series(pd.NaT, index=date_series.index, dtype="datetime64[ns, Asia/Kolkata]")

    valid_mask = base_dates.notna() & time_series.notna()
    if not valid_mask.any():
        return result

    t_vals = time_series[valid_mask].astype(str).str.strip()
    total_minutes = np.full(len(t_vals), np.nan, dtype=np.float64)

    # 1. Standard HH:MM or HH:MM:SS (including 24:xx rollover)
    hms_mask = t_vals.str.match(r"^\d{1,2}:\d{2}(:\d{2})?$")
    if hms_mask.any():
        parts = t_vals[hms_mask].str.split(":", expand=True)
        hrs = pd.to_numeric(parts[0], errors="coerce").to_numpy()
        mins = pd.to_numeric(parts[1], errors="coerce").to_numpy()
        secs = pd.to_numeric(parts[2], errors="coerce").fillna(0).to_numpy() if parts.shape[1] > 2 else 0.0
        total_minutes[hms_mask.to_numpy()] = hrs * 60.0 + mins + secs / 60.0

    # 2. Excel serial day fraction (e.g., 0.833333333 -> 20:00, 1 -> 24:00)
    frac_mask = ~hms_mask
    if frac_mask.any():
        fracs = pd.to_numeric(t_vals[frac_mask], errors="coerce").to_numpy()
        total_minutes[frac_mask.to_numpy()] = np.round(fracs * 1440.0)

    valid_min_mask = np.isfinite(total_minutes)
    out_ts = pd.DatetimeIndex(base_dates[valid_mask]).tz_localize("Asia/Kolkata")
    delta = pd.to_timedelta(np.where(valid_min_mask, total_minutes, 0.0), unit="m")
    combined = out_ts + delta
    combined_series = pd.Series(combined, index=t_vals.index)
    combined_series[~valid_min_mask] = pd.NaT
    result.loc[valid_mask] = combined_series
    return result


def transform_zomato_to_canonical(raw_df: pd.DataFrame, seed: int = 42) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Convert raw Zomato CSV records into canonical DeliverIQ schema without leakage."""
    rng = np.random.default_rng(seed)
    n_raw = len(raw_df)

    order_ts = _parse_zomato_time_series(raw_df["Order_Date"], raw_df["Time_Orderd"])
    dropped_missing_ts = int(order_ts.isna().sum())
    keep_mask = order_ts.notna()
    df = raw_df.loc[keep_mask].copy().reset_index(drop=True)
    order_ts = order_ts.loc[keep_mask].reset_index(drop=True)

    pickup_ts = _parse_zomato_time_series(df["Order_Date"], df["Time_Order_picked"])
    # Handle midnight wrap when picked happens just after midnight
    rollover_mask = pickup_ts.notna() & (pickup_ts < order_ts)
    pickup_ts.loc[rollover_mask] = pickup_ts.loc[rollover_mask] + pd.Timedelta(days=1)

    actual_prep_min = ((pickup_ts - order_ts).dt.total_seconds() / 60.0).round(1)
    actual_prep_min = actual_prep_min.where((actual_prep_min >= 0) & (actual_prep_min <= 60), np.nan)

    city_codes = df["Delivery_person_ID"].astype(str).str.strip().str.extract(r"^([A-Z]+)RES")[0]
    raw_city_tier = df["City"].astype(str).str.strip()
    raw_city_name = city_codes.fillna("UNK") + " | " + raw_city_tier
    city_names = city_codes.map(resolve_canonical_city)
    urban_tier = raw_city_tier.map(normalize_urbanization_category)
    r_lat = pd.to_numeric(df["Restaurant_latitude"], errors="coerce").round(6)
    r_lon = pd.to_numeric(df["Restaurant_longitude"], errors="coerce").round(6)
    city_zone = assign_spatial_zones_vectorized(city_names, r_lat, r_lon)

    rest_code = df["Delivery_person_ID"].astype(str).str.strip().str.extract(r"^([A-Z]+RES\d+)")[0]
    restaurant_id = "ZOM-" + rest_code.fillna("UNKNOWN")
    rider_id = "ZOM-" + df["Delivery_person_ID"].astype(str).str.strip()

    order_hour = order_ts.dt.hour.astype(int)
    order_day = order_ts.dt.day_of_week.astype(int)
    is_weekend = order_day >= 5
    is_peak_hour = order_hour.isin([12, 13, 14, 19, 20, 21, 22])
    is_festival = df["Festival"].astype(str).str.strip().str.lower() == "yes"
    order_type = df["Type_of_order"].astype(str).str.strip().str.title()

    # Prediction-time estimated prep duration computed ONLY from pre-acceptance priors
    base_prep = order_type.map({"Drinks": 6.5, "Snack": 9.0, "Meal": 12.5, "Buffet": 15.5}).fillna(11.0)
    est_prep = np.round(
        np.clip(
            base_prep.to_numpy()
            + 1.8 * is_peak_hour.to_numpy(dtype=np.float64)
            + 3.5 * is_festival.to_numpy(dtype=np.float64)
            + rng.normal(0.0, 1.5, len(df)),
            4.0,
            30.0,
        ),
        1,
    )

    # Prediction point at order acceptance (+30s)
    prediction_ts = order_ts + pd.Timedelta(seconds=30)
    target_min = pd.to_numeric(df["Time_taken (min)"], errors="coerce").astype(float)
    delivered_at = order_ts + pd.to_timedelta(target_min, unit="m")

    # Documented mapping: multiple_deliveries is additional stops (0-3),
    # so active_rider_orders = current order + additional stops (1-4).
    mult_deliv = pd.to_numeric(df["multiple_deliveries"], errors="coerce").fillna(0).astype(int)
    active_rider_orders = np.clip(mult_deliv + 1, 1, 6)

    canonical = pd.DataFrame(
        {
            "order_id": "ZOM-" + df["ID"].astype(str).str.strip(),
            "order_timestamp": order_ts,
            "prediction_timestamp": prediction_ts,
            "city": city_names,
            "raw_city_name": raw_city_name,
            "canonical_city_name": city_names,
            "urbanization_category": urban_tier,
            "city_zone": city_zone,
            "restaurant_id": restaurant_id,
            "rider_id": rider_id,
            "latitude": r_lat,
            "longitude": r_lon,
            "location_precision": np.where(
                r_lat.notna() & r_lon.notna(),
                "observed_gps",
                "simulated_city_centroid_offset",
            ),
            "restaurant_lat": r_lat,
            "restaurant_lon": r_lon,
            "customer_lat": pd.to_numeric(df["Delivery_location_latitude"], errors="coerce").round(6),
            "customer_lon": pd.to_numeric(df["Delivery_location_longitude"], errors="coerce").round(6),
            "distance_km": pd.to_numeric(df["distance_km"], errors="coerce").round(3),
            "estimated_prep_time_min": est_prep,
            "actual_prep_time_min": actual_prep_min,
            "pickup_timestamp": pickup_ts,
            "delivered_at": delivered_at,
            "weather_condition": df["Weather_conditions"].astype(str).str.strip().str.title(),
            "temperature_c": np.nan,  # Public CSV has no sensor temperature reading
            "rainfall_mm": np.nan,    # Public CSV has no rainfall mm measurement
            "traffic_level": df["Road_traffic_density"].astype(str).str.strip().str.title(),
            "rider_rating": pd.to_numeric(df["Delivery_person_Ratings"], errors="coerce"),
            "rider_age": pd.to_numeric(df["Delivery_person_Age"], errors="coerce"),
            "active_rider_orders": active_rider_orders,
            "vehicle_type": df["Type_of_vehicle"].astype(str).str.strip().str.lower(),
            "vehicle_condition": pd.to_numeric(df["Vehicle_condition"], errors="coerce").fillna(1).astype(int),
            "order_type": order_type,
            "order_hour": order_hour,
            "order_day": order_day,
            "is_weekend": is_weekend,
            "is_peak_hour": is_peak_hour,
            "is_festival": is_festival,
            "festival_name": np.where(is_festival, "Zomato Observed Festival", None),
            "actual_delivery_time_min": target_min,
            "data_source": "zomato_hf_allenborochin",
            "is_synthetic": False,
        }
    )

    stats = {
        "raw_public_rows": int(n_raw),
        "dropped_missing_order_timestamp": dropped_missing_ts,
        "retained_public_rows": int(len(canonical)),
        "normalized_metropolitian_typos": int((raw_df["City"].astype(str).str.strip() == "Metropolitian").sum()),
        "midnight_pickup_rollovers_fixed": int(rollover_mask.sum()),
    }
    return canonical, stats


def clean_synthetic_df(syn_df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Standardize whitespace/casing in synthetic records and collect raw quality metrics."""
    df = syn_df.copy()
    weather_cleaned = df["weather_condition"].astype(str).str.strip().str.title()
    traffic_cleaned = df["traffic_level"].astype(str).str.strip().str.title()

    dirty_weather = int((df["weather_condition"].astype(str) != weather_cleaned).sum())
    dirty_traffic = int((df["traffic_level"].astype(str) != traffic_cleaned).sum())

    df["weather_condition"] = weather_cleaned
    df["traffic_level"] = traffic_cleaned
    df["vehicle_type"] = df["vehicle_type"].astype(str).str.strip().str.lower()
    df["order_type"] = df["order_type"].astype(str).str.strip().str.title()
    if "canonical_city_name" not in df.columns:
        df["canonical_city_name"] = df["city"].map(resolve_canonical_city)
    if "urbanization_category" not in df.columns:
        df["urbanization_category"] = (
            df["city_zone"].astype(str).str.split(" - ").str[-1].map(normalize_urbanization_category)
        )
    if "raw_city_name" not in df.columns:
        df["raw_city_name"] = df["city"].astype(str) + " | " + df["urbanization_category"].astype(str)
    if "latitude" not in df.columns:
        df["latitude"] = df["restaurant_lat"]
    if "longitude" not in df.columns:
        df["longitude"] = df["restaurant_lon"]
    if "location_precision" not in df.columns:
        df["location_precision"] = "simulated_city_centroid_offset"
    df["city_zone"] = assign_spatial_zones_vectorized(df["canonical_city_name"], df["latitude"], df["longitude"])
    df["order_timestamp"] = pd.to_datetime(df["order_timestamp"], utc=False)
    if df["order_timestamp"].dt.tz is None:
        df["order_timestamp"] = df["order_timestamp"].dt.tz_localize("Asia/Kolkata")
    df["prediction_timestamp"] = pd.to_datetime(df["prediction_timestamp"], utc=False)
    if df["prediction_timestamp"].dt.tz is None:
        df["prediction_timestamp"] = df["prediction_timestamp"].dt.tz_localize("Asia/Kolkata")
    df["pickup_timestamp"] = pd.to_datetime(df["pickup_timestamp"], utc=False)
    if df["pickup_timestamp"].dt.tz is None:
        df["pickup_timestamp"] = df["pickup_timestamp"].dt.tz_localize("Asia/Kolkata")
    df["delivered_at"] = pd.to_datetime(df["delivered_at"], utc=False)
    if df["delivered_at"].dt.tz is None:
        df["delivered_at"] = df["delivered_at"].dt.tz_localize("Asia/Kolkata")

    stats = {
        "raw_synthetic_rows": int(len(df)),
        "normalized_weather_casing_whitespace": dirty_weather,
        "normalized_traffic_casing_whitespace": dirty_traffic,
    }
    return df, stats


def compute_causal_history_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal as-of rider and zone historical features.

    An earlier order contributes to rider/zone history ONLY if:
      prior.delivered_at < current.prediction_timestamp
    Equivalent to PostgreSQL as-of completion window in sql/features.sql.
    """
    ordered = df.sort_values(["prediction_timestamp", "order_id"]).reset_index(drop=True)
    n = len(ordered)

    pred_ns = ordered["prediction_timestamp"].dt.tz_convert("UTC").dt.as_unit("ns").astype("int64").to_numpy()
    deliv_ns = ordered["delivered_at"].dt.tz_convert("UTC").dt.as_unit("ns").astype("int64").to_numpy()
    rider_ids = ordered["rider_id"].to_numpy()
    zones = ordered["city_zone"].to_numpy()
    targets = ordered["actual_delivery_time_min"].to_numpy(dtype=np.float64)

    one_hour_ns = np.int64(3600 * 1_000_000_000)

    rider_hist_avg = np.full(n, np.nan, dtype=np.float64)
    rider_hist_cnt = np.zeros(n, dtype=np.int32)
    zone_prev_avg = np.full(n, np.nan, dtype=np.float64)
    zone_prev_cnt = np.zeros(n, dtype=np.int32)

    rider_windows: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=20))
    rider_totals: Dict[str, int] = defaultdict(int)
    zone_windows: Dict[str, Deque[Tuple[int, float]]] = defaultdict(deque)
    zone_sums: Dict[str, float] = defaultdict(float)

    # Min-heap keyed by (delivered_at_ns, idx) for in-flight orders
    in_flight: List[Tuple[int, int]] = []

    for i in range(n):
        t_pred = int(pred_ns[i])

        # Drain all orders whose completion occurred strictly before t_pred
        while in_flight and in_flight[0][0] < t_pred:
            d_ns, j = heapq.heappop(in_flight)
            val = float(targets[j])
            r_id = rider_ids[j]
            z_id = zones[j]
            rider_windows[r_id].append(val)
            rider_totals[r_id] += 1
            zone_windows[z_id].append((d_ns, val))
            zone_sums[z_id] += val

        r_cur = rider_ids[i]
        rw = rider_windows.get(r_cur)
        if rw:
            rider_hist_avg[i] = round(sum(rw) / len(rw), 2)
        rider_hist_cnt[i] = rider_totals.get(r_cur, 0)

        z_cur = zones[i]
        zw = zone_windows.get(z_cur)
        if zw:
            cutoff = t_pred - one_hour_ns
            while zw and zw[0][0] < cutoff:
                _, old_val = zw.popleft()
                zone_sums[z_cur] -= old_val
            if zw:
                zone_prev_avg[i] = round(zone_sums[z_cur] / len(zw), 2)
                zone_prev_cnt[i] = len(zw)

        heapq.heappush(in_flight, (int(deliv_ns[i]), i))

    ordered["rider_hist_avg_20"] = rider_hist_avg
    ordered["rider_hist_order_count"] = rider_hist_cnt
    ordered["zone_prev_hour_avg_delivery"] = zone_prev_avg
    ordered["zone_prev_hour_order_count"] = zone_prev_cnt
    return ordered


def chronological_split(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Perform strict chronological 70% / 15% / >=15% split with timestamp boundaries."""
    ordered = df.sort_values(["prediction_timestamp", "order_id"]).reset_index(drop=True)
    n = len(ordered)
    if n < 100:
        raise ValueError(f"Need at least 100 rows to split cleanly, got {n}")

    train_idx = int(n * 0.70)
    val_idx = int(n * 0.85)
    # Guarantee sealed_test contains at least 15% of eligible records
    if (n - val_idx) / n < 0.15:
        val_idx = n - int(np.ceil(0.15 * n))

    # Shift boundaries outward if duplicate prediction_timestamps sit across boundary
    val_cutoff_ts = ordered.loc[train_idx, "prediction_timestamp"]
    while train_idx > 0 and ordered.loc[train_idx - 1, "prediction_timestamp"] == val_cutoff_ts:
        train_idx -= 1

    test_cutoff_ts = ordered.loc[val_idx, "prediction_timestamp"]
    while val_idx > train_idx and ordered.loc[val_idx - 1, "prediction_timestamp"] == test_cutoff_ts:
        val_idx -= 1

    ordered["split"] = "sealed_test"
    ordered.iloc[:train_idx, ordered.columns.get_loc("split")] = "train"
    ordered.iloc[train_idx:val_idx, ordered.columns.get_loc("split")] = "val"

    train_df = ordered[ordered["split"] == "train"].copy()
    val_df = ordered[ordered["split"] == "val"].copy()
    test_df = ordered[ordered["split"] == "sealed_test"].copy()

    assert len(test_df) / n >= 0.15, "Sealed test must contain >= 15% of records"
    assert train_df["prediction_timestamp"].max() < val_df["prediction_timestamp"].min()
    assert val_df["prediction_timestamp"].max() < test_df["prediction_timestamp"].min()

    manifest = {
        "total_records": int(n),
        "train_count": int(len(train_df)),
        "val_count": int(len(val_df)),
        "sealed_test_count": int(len(test_df)),
        "sealed_test_pct": round(100.0 * len(test_df) / n, 2),
        "train_start": str(train_df["prediction_timestamp"].min()),
        "train_end": str(train_df["prediction_timestamp"].max()),
        "val_start": str(val_df["prediction_timestamp"].min()),
        "val_end": str(val_df["prediction_timestamp"].max()),
        "sealed_test_start": str(test_df["prediction_timestamp"].min()),
        "sealed_test_end": str(test_df["prediction_timestamp"].max()),
        "train_public_count": int((~train_df["is_synthetic"]).sum()),
        "train_synthetic_count": int(train_df["is_synthetic"].sum()),
    }
    return train_df, val_df, test_df, manifest


def build_festival_eval_slice(val_df: pd.DataFrame, seed: int = 42) -> pd.DataFrame:
    """Create festival-shift evaluation slice from validation data (never sealed_test).

    Includes:
    - observed_validation_normal: non-festival validation records
    - observed_validation_festival: festival records present in validation
    - synthetic_festival_stress_shift: controlled stress-shift simulation on normal
      validation orders (+traffic bump, +workload, +prep time, +congestion delay)
      explicitly labeled as simulated festival scenario assumptions.
    """
    rng = np.random.default_rng(seed)
    normal_val = val_df[~val_df["is_festival"]].copy()
    normal_val["eval_slice_type"] = "observed_validation_normal"
    normal_val["is_simulated_shift"] = False

    fest_val = val_df[val_df["is_festival"]].copy()
    fest_val["eval_slice_type"] = "observed_validation_festival"
    fest_val["is_simulated_shift"] = False

    # Sample up to 6,000 normal validation orders and apply documented festival stress shift
    sample_n = min(6000, len(normal_val))
    stress = normal_val.sample(n=sample_n, random_state=seed).copy()
    stress["is_festival"] = True
    stress["festival_name"] = "Simulated Festival Stress Shift"
    stress["eval_slice_type"] = "synthetic_festival_stress_shift"
    stress["is_simulated_shift"] = True

    # Documented simulation shift assumptions:
    # - Traffic shifts one tier heavier (Low->Medium, Medium->High, High->Jam)
    traffic_upgrade = {"Low": "Medium", "Medium": "High", "High": "Jam", "Jam": "Jam"}
    stress["traffic_level"] = stress["traffic_level"].map(traffic_upgrade).fillna("High")
    stress["active_rider_orders"] = np.clip(stress["active_rider_orders"] + 1, 1, 5)
    stress["estimated_prep_time_min"] = np.round(stress["estimated_prep_time_min"] + rng.uniform(2.5, 6.0, sample_n), 1)
    # Associated realization shift in delivery duration under heavy festival congestion
    stress[TARGET_COLUMN] = np.round(
        np.clip(stress[TARGET_COLUMN] + rng.normal(10.5, 3.8, sample_n), 12.0, 95.0),
        1,
    )

    return pd.concat([normal_val.sample(n=min(10000, len(normal_val)), random_state=seed), fest_val, stress], ignore_index=True)


def prepare_all(scale: Optional[str] = None, seed: Optional[int] = None) -> Dict[str, Any]:
    settings = get_settings()
    scale = scale or settings.dataset_scale
    seed = seed if seed is not None else settings.random_seed

    data_dir = settings.resolve_path(settings.data_dir)
    raw_dir = data_dir / "raw"
    proc_dir = data_dir / "processed"
    meta_dir = data_dir / "metadata"
    proc_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    public_csv = raw_dir / "zomato_cleaned.csv"
    synthetic_pq = raw_dir / "synthetic_orders.parquet"
    if not public_csv.exists():
        raise FileNotFoundError(f"Missing public CSV at {public_csv}. Run scripts/download_data.py first.")
    if not synthetic_pq.exists():
        raise FileNotFoundError(f"Missing synthetic dataset at {synthetic_pq}. Run scripts/generate_data.py first.")

    raw_pub = pd.read_csv(public_csv)
    pub_df, pub_stats = transform_zomato_to_canonical(raw_pub, seed=seed)

    if scale == "dev" and len(pub_df) > 15000:
        pub_df = pub_df.sort_values("prediction_timestamp").head(15000).copy()

    raw_syn = pd.read_parquet(synthetic_pq)
    syn_df, syn_stats = clean_synthetic_df(raw_syn)

    combined = pd.concat([pub_df, syn_df], ignore_index=True)
    before_dedup = len(combined)
    combined = combined.drop_duplicates(subset=["order_id"], keep="first").reset_index(drop=True)
    dups_removed = before_dedup - len(combined)

    # Validate bounds
    valid_mask = (
        combined["distance_km"].notna()
        & (combined["distance_km"] > 0)
        & combined[TARGET_COLUMN].notna()
        & (combined[TARGET_COLUMN] > 0)
    )
    invalid_removed = int((~valid_mask).sum())
    combined = combined.loc[valid_mask].reset_index(drop=True)

    print(f"Computing strictly causal as-of historical features on {len(combined):,} orders...")
    combined = compute_causal_history_features(combined)

    print("Applying strict chronological train / validation / sealed_test split...")
    train_df, val_df, test_df, split_manifest = chronological_split(combined)
    # Persist split label back onto combined for DB inspection
    split_lookup = pd.concat(
        [
            train_df[["order_id"]].assign(split="train"),
            val_df[["order_id"]].assign(split="val"),
            test_df[["order_id"]].assign(split="sealed_test"),
        ],
        ignore_index=True,
    )
    combined = combined.merge(split_lookup, on="order_id", how="left")

    festival_eval_df = build_festival_eval_slice(val_df, seed=seed)

    # Save canonical & split datasets
    combined.to_parquet(proc_dir / "historical_orders.parquet", index=False)
    train_df.to_parquet(proc_dir / "train.parquet", index=False)
    val_df.to_parquet(proc_dir / "val.parquet", index=False)

    # Sealed test: strictly separate features from labels!
    drop_from_test_features = [c for c in LEAKAGE_AND_ID_COLUMNS if c in test_df.columns and c not in {"order_id", "prediction_timestamp", "order_timestamp", "city", "city_zone"}]
    # Keep only order_id + prediction_timestamp + prediction-time columns in sealed_test_features
    allowed_test_cols = [c for c in test_df.columns if c not in {"actual_prep_time_min", "pickup_timestamp", "delivered_at", "actual_delivery_time_min", "split", "festival_name"}]
    test_features_df = test_df[allowed_test_cols].copy()
    test_labels_df = test_df[["order_id", "prediction_timestamp", TARGET_COLUMN]].copy()

    test_features_df.to_parquet(proc_dir / "sealed_test_features.parquet", index=False)
    test_labels_df.to_parquet(proc_dir / "sealed_test_labels.parquet", index=False)
    festival_eval_df.to_parquet(proc_dir / "festival_shift_eval.parquet", index=False)

    missing_summary = [
        {
            "column": col,
            "missing_count": int(combined[col].isna().sum()),
            "missing_pct": round(100.0 * combined[col].isna().sum() / len(combined), 3),
        }
        for col in combined.columns
        if int(combined[col].isna().sum()) > 0
    ]

    quality_report = {
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "scale": scale,
        "seed": seed,
        "total_canonical_orders": int(len(combined)),
        "public_orders": int((~combined["is_synthetic"]).sum()),
        "synthetic_orders": int(combined["is_synthetic"].sum()),
        "duplicates_removed": int(dups_removed),
        "invalid_rows_removed": invalid_removed,
        "public_cleaning_stats": pub_stats,
        "synthetic_cleaning_stats": syn_stats,
        "missing_summary": missing_summary,
        "split_manifest": split_manifest,
    }
    (meta_dir / "split_manifest.json").write_text(json.dumps(split_manifest, indent=2), encoding="utf-8")
    (meta_dir / "data_quality_report.json").write_text(json.dumps(quality_report, indent=2), encoding="utf-8")

    print(
        f"Prepared {len(combined):,} canonical rows: "
        f"train={len(train_df):,}, val={len(val_df):,}, sealed_test={len(test_df):,} "
        f"({split_manifest['sealed_test_pct']}%)"
    )
    return quality_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare canonical dataset and chronological splits.")
    parser.add_argument("--scale", choices=["dev", "full"], default=None)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()
    prepare_all(scale=args.scale, seed=args.seed)


if __name__ == "__main__":
    main()
