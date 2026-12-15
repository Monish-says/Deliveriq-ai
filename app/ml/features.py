"""Canonical prediction-time features, leakage guards, and feature engineering."""

from __future__ import annotations

import logging
from typing import Dict, List

import numpy as np
import pandas as pd

logger = logging.getLogger("deliveriq.ml.features")

TARGET_COLUMN = "actual_delivery_time_min"

# Columns that MUST NEVER enter model features (post-prediction outcomes or identifiers)
LEAKAGE_AND_ID_COLUMNS = frozenset(
    {
        "order_id",
        "order_timestamp",
        "prediction_timestamp",
        "pickup_timestamp",
        "delivered_at",
        "actual_prep_time_min",
        "actual_delivery_time_min",
        "restaurant_id",
        "rider_id",
        "festival_name",
        "data_source",
        "is_synthetic",
        "delivery_speed",
        "split",
        "raw_city_name",
        "location_precision",
    }
)

RAW_NUMERIC_FEATURES: List[str] = [
    "distance_km",
    "estimated_prep_time_min",
    "order_hour",
    "order_day",
    "is_weekend",
    "is_peak_hour",
    "is_festival",
    "temperature_c",
    "rainfall_mm",
    "rider_rating",
    "active_rider_orders",
    "vehicle_condition",
    "rider_hist_avg_20",
    "rider_hist_order_count",
    "zone_prev_hour_avg_delivery",
    "zone_prev_hour_order_count",
]

ENGINEERED_NUMERIC_FEATURES: List[str] = [
    "weather_severity_score",
    "traffic_severity_score",
    "hour_sin",
    "hour_cos",
    "distance_x_traffic",
    "prep_plus_workload",
    "rider_experience_log",
]

CATEGORICAL_FEATURES: List[str] = [
    "city",
    "urbanization_category",
    "city_zone",
    "weather_condition",
    "traffic_level",
    "vehicle_type",
    "order_type",
    "distance_band",
    "prep_time_category",
]

MODEL_FEATURE_COLUMNS: List[str] = (
    RAW_NUMERIC_FEATURES + ENGINEERED_NUMERIC_FEATURES + CATEGORICAL_FEATURES
)

# Explicit provenance classification for all 32 model features
FEATURE_SOURCE_CLASSIFICATION: Dict[str, str] = {
    "distance_km": "user_provided",
    "estimated_prep_time_min": "user_provided",
    "order_hour": "user_provided",
    "order_day": "user_provided",
    "is_weekend": "automatically_derived",
    "is_peak_hour": "automatically_derived",
    "is_festival": "user_provided",
    "temperature_c": "api_enriched_or_user",
    "rainfall_mm": "api_enriched_or_user",
    "rider_rating": "user_provided",
    "active_rider_orders": "user_provided",
    "vehicle_condition": "user_provided",
    "rider_hist_avg_20": "database_derived_or_user",
    "rider_hist_order_count": "user_provided",
    "zone_prev_hour_avg_delivery": "database_derived_or_user",
    "zone_prev_hour_order_count": "database_derived_or_user",
    "weather_severity_score": "automatically_derived",
    "traffic_severity_score": "automatically_derived",
    "hour_sin": "automatically_derived",
    "hour_cos": "automatically_derived",
    "distance_x_traffic": "automatically_derived",
    "prep_plus_workload": "automatically_derived",
    "rider_experience_log": "automatically_derived",
    "city": "user_provided",
    "urbanization_category": "user_provided",
    "city_zone": "user_provided",
    "weather_condition": "api_enriched_or_user",
    "traffic_level": "api_enriched_or_user",
    "vehicle_type": "user_provided",
    "order_type": "user_provided",
    "distance_band": "automatically_derived",
    "prep_time_category": "automatically_derived",
}

WEATHER_SEVERITY_MAP: Dict[str, float] = {
    "Sunny": 0.0,
    "Cloudy": 1.0,
    "Windy": 1.5,
    "Fog": 2.2,
    "Rainy": 2.5,
    "Sandstorms": 2.8,
    "Stormy": 3.0,
}

TRAFFIC_SEVERITY_MAP: Dict[str, float] = {
    "Low": 1.0,
    "Medium": 2.0,
    "High": 3.0,
    "Jam": 4.0,
}

FEATURE_DISPLAY_NAMES: Dict[str, str] = {
    "distance_km": "Delivery Distance (km)",
    "estimated_prep_time_min": "Est. Preparation Time (min)",
    "order_hour": "Order Hour",
    "order_day": "Day of Week",
    "is_weekend": "Weekend Order",
    "is_peak_hour": "Peak Hour Surge",
    "is_festival": "Festival Period",
    "temperature_c": "Temperature (°C)",
    "rainfall_mm": "Rainfall (mm)",
    "rider_rating": "Rider Rating",
    "active_rider_orders": "Active Rider Orders",
    "vehicle_condition": "Vehicle Condition",
    "rider_hist_avg_20": "Rider Trailing 20-Order Avg (min)",
    "rider_hist_order_count": "Rider Completed Order Count",
    "zone_prev_hour_avg_delivery": "Zone Prev-Hour Avg Duration (min)",
    "zone_prev_hour_order_count": "Zone Prev-Hour Volume",
    "weather_severity_score": "Weather Severity Score",
    "traffic_severity_score": "Traffic Severity Score",
    "hour_sin": "Time-of-Day Cyclical (Sin)",
    "hour_cos": "Time-of-Day Cyclical (Cos)",
    "distance_x_traffic": "Distance × Traffic Interaction",
    "prep_plus_workload": "Prep Time + Workload Index",
    "rider_experience_log": "Rider Experience (Log Orders)",
    "city": "Canonical City",
    "urbanization_category": "Urbanization Category",
    "city_zone": "Spatial Delivery Zone",
    "weather_condition": "Weather Condition",
    "traffic_level": "Traffic Density",
    "vehicle_type": "Vehicle Type",
    "order_type": "Order Category",
    "distance_band": "Distance Band",
    "prep_time_category": "Preparation Tier",
}


def compute_engineered_features(
    df: pd.DataFrame,
    default_baseline_min: float = 26.0,
) -> pd.DataFrame:
    """Compute leakage-safe prediction-time engineered features on a sanitized copy."""
    forbidden_present = [c for c in df.columns if c in LEAKAGE_AND_ID_COLUMNS]
    if forbidden_present:
        logger.debug("Stripping non-prediction columns from feature input: %s", sorted(forbidden_present))
    safe_df = df.drop(columns=forbidden_present) if forbidden_present else df

    out = pd.DataFrame(index=safe_df.index)

    distance = pd.to_numeric(safe_df["distance_km"], errors="coerce").astype("float64")
    prep = pd.to_numeric(safe_df["estimated_prep_time_min"], errors="coerce").astype("float64")
    hour = pd.to_numeric(safe_df["order_hour"], errors="coerce").fillna(12).astype("float64")
    day = pd.to_numeric(safe_df["order_day"], errors="coerce").fillna(0).astype("float64")
    is_weekend = safe_df["is_weekend"].astype("float64") if "is_weekend" in safe_df else (day >= 5).astype("float64")
    is_peak = (
        safe_df["is_peak_hour"].astype("float64")
        if "is_peak_hour" in safe_df
        else hour.isin([12, 13, 14, 19, 20, 21, 22]).astype("float64")
    )
    is_festival = safe_df["is_festival"].astype("float64") if "is_festival" in safe_df else 0.0

    weather = safe_df["weather_condition"].fillna("Sunny").astype(str).str.strip()
    traffic = safe_df["traffic_level"].fillna("Medium").astype(str).str.strip()

    weather_sev = weather.map(WEATHER_SEVERITY_MAP).fillna(1.0).astype("float64")
    traffic_sev = traffic.map(TRAFFIC_SEVERITY_MAP).fillna(2.0).astype("float64")
    rainfall = pd.to_numeric(safe_df.get("rainfall_mm", 0.0), errors="coerce").astype("float64")
    temperature = pd.to_numeric(safe_df.get("temperature_c", 28.0), errors="coerce").astype("float64")
    rider_rating = pd.to_numeric(safe_df.get("rider_rating", np.nan), errors="coerce").astype("float64")
    active_orders = pd.to_numeric(safe_df.get("active_rider_orders", 1), errors="coerce").fillna(1).astype("float64")
    vehicle_cond = pd.to_numeric(safe_df.get("vehicle_condition", 1), errors="coerce").fillna(1).astype("float64")

    rider_hist_avg = pd.to_numeric(safe_df.get("rider_hist_avg_20", np.nan), errors="coerce").astype("float64")
    rider_hist_cnt = pd.to_numeric(safe_df.get("rider_hist_order_count", 0), errors="coerce").fillna(0).astype("float64")
    zone_prev_avg = pd.to_numeric(safe_df.get("zone_prev_hour_avg_delivery", np.nan), errors="coerce").astype("float64")
    zone_prev_cnt = pd.to_numeric(safe_df.get("zone_prev_hour_order_count", 0), errors="coerce").fillna(0).astype("float64")

    # Fill cold-start history cleanly at inference/feature time if missing
    rider_hist_avg = rider_hist_avg.fillna(default_baseline_min)
    zone_prev_avg = zone_prev_avg.fillna(default_baseline_min)

    out["distance_km"] = distance
    out["estimated_prep_time_min"] = prep
    out["order_hour"] = hour
    out["order_day"] = day
    out["is_weekend"] = is_weekend
    out["is_peak_hour"] = is_peak
    out["is_festival"] = is_festival
    out["temperature_c"] = temperature
    out["rainfall_mm"] = rainfall
    out["rider_rating"] = rider_rating
    out["active_rider_orders"] = active_orders
    out["vehicle_condition"] = vehicle_cond
    out["rider_hist_avg_20"] = rider_hist_avg
    out["rider_hist_order_count"] = rider_hist_cnt
    out["zone_prev_hour_avg_delivery"] = zone_prev_avg
    out["zone_prev_hour_order_count"] = zone_prev_cnt

    out["weather_severity_score"] = weather_sev + np.clip(rainfall.fillna(0.0) / 15.0, 0.0, 2.0)
    out["traffic_severity_score"] = traffic_sev
    out["hour_sin"] = np.sin(2.0 * np.pi * hour / 24.0)
    out["hour_cos"] = np.cos(2.0 * np.pi * hour / 24.0)
    out["distance_x_traffic"] = distance.fillna(5.0) * traffic_sev
    out["prep_plus_workload"] = prep.fillna(12.0) + active_orders * 3.5
    out["rider_experience_log"] = np.log1p(np.clip(rider_hist_cnt, 0.0, None))

    city_col = safe_df["canonical_city_name"] if "canonical_city_name" in safe_df else safe_df["city"]
    out["city"] = city_col.fillna("Unknown").astype(str).str.strip()
    if "urbanization_category" in safe_df:
        out["urbanization_category"] = safe_df["urbanization_category"].fillna("Metropolitan").astype(str).str.strip()
    else:
        out["urbanization_category"] = "Metropolitan"
    out["city_zone"] = safe_df["city_zone"].fillna("Unknown").astype(str).str.strip()
    out["weather_condition"] = weather
    out["traffic_level"] = traffic
    out["vehicle_type"] = safe_df["vehicle_type"].fillna("motorcycle").astype(str).str.strip().str.lower()
    out["order_type"] = safe_df["order_type"].fillna("Meal").astype(str).str.strip().str.title()

    out["distance_band"] = pd.cut(
        distance.fillna(5.0),
        bins=[-0.1, 3.0, 7.0, 12.0, 100.0],
        labels=["short_0_3km", "medium_3_7km", "long_7_12km", "extended_12km_plus"],
    ).astype(str)

    out["prep_time_category"] = pd.cut(
        prep.fillna(12.0),
        bins=[-0.1, 8.0, 15.0, 22.0, 120.0],
        labels=["quick_le8m", "standard_8_15m", "slow_15_22m", "heavy_22m_plus"],
    ).astype(str)

    return out[MODEL_FEATURE_COLUMNS]


def assert_no_leakage_columns(feature_names: List[str]) -> None:
    """Verify no target or post-prediction outcome columns appear in model inputs."""
    leaked = set(feature_names).intersection(LEAKAGE_AND_ID_COLUMNS)
    if leaked:
        raise ValueError(f"Leakage guard triggered! Forbidden columns in features: {sorted(leaked)}")
