"""Seeded stochastic synthetic delivery data generator for DeliverIQ AI.

Generates realistic multi-city delivery orders calibrated to real Indian metro/urban
geographies and stochastic delay distributions. Explicitly tags every generated
row with `data_source='deliveriq_synthetic_v1'` and `is_synthetic=True`.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.ml.geo import assign_spatial_zones_vectorized

# Grounded city catalog matching the 22 city prefixes observed in the Zomato dataset
CITY_CATALOG: Dict[str, dict] = {
    "MUM": {"city": "Mumbai", "lat": 19.122, "lon": 72.835, "congestion": 1.22, "rain_prob": 0.22, "temp_base": 29.0, "tier_weights": [0.85, 0.14, 0.01]},
    "BANG": {"city": "Bengaluru", "lat": 12.970, "lon": 77.640, "congestion": 1.26, "rain_prob": 0.18, "temp_base": 25.0, "tier_weights": [0.84, 0.15, 0.01]},
    "HYD": {"city": "Hyderabad", "lat": 17.431, "lon": 78.400, "congestion": 1.12, "rain_prob": 0.14, "temp_base": 29.5, "tier_weights": [0.82, 0.17, 0.01]},
    "PUNE": {"city": "Pune", "lat": 18.546, "lon": 73.843, "congestion": 1.10, "rain_prob": 0.16, "temp_base": 27.0, "tier_weights": [0.78, 0.21, 0.01]},
    "CHEN": {"city": "Chennai", "lat": 13.030, "lon": 80.242, "congestion": 1.13, "rain_prob": 0.19, "temp_base": 31.0, "tier_weights": [0.80, 0.19, 0.01]},
    "KOL": {"city": "Kolkata", "lat": 22.539, "lon": 88.366, "congestion": 1.17, "rain_prob": 0.21, "temp_base": 29.5, "tier_weights": [0.80, 0.19, 0.01]},
    "JAP": {"city": "Jaipur", "lat": 26.905, "lon": 75.795, "congestion": 1.02, "rain_prob": 0.08, "temp_base": 28.0, "tier_weights": [0.68, 0.30, 0.02]},
    "INDO": {"city": "Indore", "lat": 22.745, "lon": 75.888, "congestion": 0.96, "rain_prob": 0.12, "temp_base": 27.5, "tier_weights": [0.64, 0.34, 0.02]},
    "SUR": {"city": "Surat", "lat": 21.171, "lon": 72.789, "congestion": 1.00, "rain_prob": 0.14, "temp_base": 30.0, "tier_weights": [0.70, 0.28, 0.02]},
    "COIMB": {"city": "Coimbatore", "lat": 11.010, "lon": 76.976, "congestion": 0.94, "rain_prob": 0.15, "temp_base": 28.5, "tier_weights": [0.62, 0.36, 0.02]},
    "KNP": {"city": "Kanpur", "lat": 26.476, "lon": 80.321, "congestion": 1.01, "rain_prob": 0.11, "temp_base": 27.5, "tier_weights": [0.65, 0.33, 0.02]},
    "VAD": {"city": "Vadodara", "lat": 22.311, "lon": 73.168, "congestion": 0.95, "rain_prob": 0.12, "temp_base": 29.5, "tier_weights": [0.64, 0.34, 0.02]},
    "MYS": {"city": "Mysuru", "lat": 12.323, "lon": 76.628, "congestion": 0.90, "rain_prob": 0.14, "temp_base": 25.5, "tier_weights": [0.55, 0.42, 0.03]},
    "RANCHI": {"city": "Ranchi", "lat": 23.359, "lon": 85.325, "congestion": 0.92, "rain_prob": 0.16, "temp_base": 26.0, "tier_weights": [0.55, 0.42, 0.03]},
    "BHP": {"city": "Bhopal", "lat": 23.232, "lon": 77.430, "congestion": 0.93, "rain_prob": 0.13, "temp_base": 27.5, "tier_weights": [0.58, 0.39, 0.03]},
    "AGR": {"city": "Agra", "lat": 27.162, "lon": 78.043, "congestion": 0.97, "rain_prob": 0.10, "temp_base": 28.0, "tier_weights": [0.56, 0.41, 0.03]},
    "LUDH": {"city": "Ludhiana", "lat": 30.893, "lon": 75.822, "congestion": 0.96, "rain_prob": 0.10, "temp_base": 25.5, "tier_weights": [0.60, 0.37, 0.03]},
    "KOC": {"city": "Kochi", "lat": 9.987, "lon": 76.297, "congestion": 1.03, "rain_prob": 0.28, "temp_base": 29.0, "tier_weights": [0.66, 0.32, 0.02]},
    "GOA": {"city": "Goa", "lat": 15.544, "lon": 73.767, "congestion": 0.91, "rain_prob": 0.24, "temp_base": 29.0, "tier_weights": [0.45, 0.50, 0.05]},
    "DEH": {"city": "Dehradun", "lat": 30.343, "lon": 78.061, "congestion": 0.92, "rain_prob": 0.15, "temp_base": 23.0, "tier_weights": [0.50, 0.45, 0.05]},
    "AURG": {"city": "Aurangabad", "lat": 19.876, "lon": 75.346, "congestion": 0.91, "rain_prob": 0.11, "temp_base": 28.0, "tier_weights": [0.52, 0.44, 0.04]},
    "ALH": {"city": "Prayagraj", "lat": 25.452, "lon": 81.835, "congestion": 0.94, "rain_prob": 0.11, "temp_base": 28.0, "tier_weights": [0.54, 0.42, 0.04]},
}

# Designated festival calendar spanning 2022-02 to 2023-01 for realistic seasonal surges
FESTIVAL_WINDOWS: List[Tuple[str, str, str]] = [
    ("2022-03-01", "2022-03-01", "Maha Shivaratri"),
    ("2022-03-17", "2022-03-19", "Holi"),
    ("2022-05-02", "2022-05-03", "Eid al-Fitr"),
    ("2022-08-11", "2022-08-15", "Independence & Rakhi"),
    ("2022-08-31", "2022-09-02", "Ganesh Chaturthi"),
    ("2022-10-02", "2022-10-05", "Dussehra"),
    ("2022-10-22", "2022-10-26", "Diwali"),
    ("2022-12-24", "2022-12-26", "Christmas"),
    ("2022-12-31", "2023-01-01", "New Year"),
    ("2023-01-14", "2023-01-15", "Makar Sankranti / Pongal"),
]


def _haversine_km(lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray) -> np.ndarray:
    r = 6371.0
    p1 = np.radians(lat1)
    p2 = np.radians(lat2)
    dp = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return 2.0 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def generate_synthetic_orders(
    n_rows: int,
    seed: int = 42,
    start_date: str = "2022-02-11",
    end_date: str = "2023-01-31",
) -> pd.DataFrame:
    """Generate `n_rows` stochastically realistic synthetic delivery orders."""
    rng = np.random.default_rng(seed)

    city_codes = list(CITY_CATALOG.keys())
    # Larger metros receive higher order volume
    city_weights = np.array(
        [
            0.12 if c in {"MUM", "BANG", "HYD"}
            else 0.075 if c in {"PUNE", "CHEN", "KOL"}
            else 0.032
            for c in city_codes
        ],
        dtype=np.float64,
    )
    city_weights /= city_weights.sum()

    # Create persistent rider & restaurant entities with realistic latent heterogeneity
    n_riders = max(1200, min(4000, n_rows // 140))
    n_restaurants = max(350, min(1400, n_rows // 380))

    rider_city_idx = rng.choice(len(city_codes), size=n_riders, p=city_weights)
    rider_ids = np.array([f"SYN-{city_codes[ci]}-RDR{idx:04d}" for idx, ci in enumerate(rider_city_idx)])
    rider_skill_bias = rng.normal(0.0, 2.0, size=n_riders)
    rider_base_rating = np.clip(rng.normal(4.62, 0.30, size=n_riders), 2.8, 5.0)
    rider_vehicle_idx = rng.choice(3, size=n_riders, p=[0.58, 0.33, 0.09])
    vehicle_vocab = np.array(["motorcycle", "scooter", "electric_scooter"])
    rider_vehicle_cond = rng.choice([0, 1, 2], size=n_riders, p=[0.28, 0.38, 0.34])

    rest_city_idx = rng.choice(len(city_codes), size=n_restaurants, p=city_weights)
    rest_ids = np.array([f"SYN-{city_codes[ci]}-RES{idx:04d}" for idx, ci in enumerate(rest_city_idx)])
    rest_prep_bias = rng.normal(0.0, 2.6, size=n_restaurants)
    rest_lat = np.array([CITY_CATALOG[city_codes[ci]]["lat"] for ci in rest_city_idx]) + rng.normal(0.0, 0.045, size=n_restaurants)
    rest_lon = np.array([CITY_CATALOG[city_codes[ci]]["lon"] for ci in rest_city_idx]) + rng.normal(0.0, 0.045, size=n_restaurants)

    # Group restaurants & riders by city index for fast vectorized matching
    city_to_riders = [np.where(rider_city_idx == ci)[0] for ci in range(len(city_codes))]
    city_to_rests = [np.where(rest_city_idx == ci)[0] for ci in range(len(city_codes))]

    # Sample order timestamps across 12 months with realistic weekday & hourly curves
    start_ts = pd.Timestamp(start_date, tz="Asia/Kolkata")
    end_ts = pd.Timestamp(end_date, tz="Asia/Kolkata") + pd.Timedelta(hours=23, minutes=59)
    total_days = (end_ts.normalize() - start_ts.normalize()).days + 1
    day_offsets = pd.date_range(start_ts.normalize(), periods=total_days, freq="D")

    # Festival day mask
    festival_lookup: Dict[pd.Timestamp, str] = {}
    for s_d, e_d, fname in FESTIVAL_WINDOWS:
        for d in pd.date_range(s_d, e_d, freq="D", tz="Asia/Kolkata"):
            festival_lookup[d] = fname

    day_probs = np.ones(total_days, dtype=np.float64)
    for i, d in enumerate(day_offsets):
        if d.day_of_week >= 5:
            day_probs[i] *= 1.22
        if d in festival_lookup:
            day_probs[i] *= 1.65
    day_probs /= day_probs.sum()

    chosen_day_idx = rng.choice(total_days, size=n_rows, p=day_probs)
    chosen_dates = day_offsets[chosen_day_idx]

    # Hourly order demand curve (peaks at lunch 12-14 and dinner 19-22)
    hour_weights = np.array(
        [
            0.008, 0.004, 0.003, 0.002, 0.002, 0.004,
            0.008, 0.014, 0.025, 0.036, 0.046, 0.068,
            0.092, 0.088, 0.062, 0.044, 0.042, 0.055,
            0.078, 0.110, 0.115, 0.098, 0.065, 0.029,
        ],
        dtype=np.float64,
    )
    hour_weights /= hour_weights.sum()
    order_hour = rng.choice(24, size=n_rows, p=hour_weights)
    order_minute = rng.integers(0, 60, size=n_rows)
    order_second = rng.integers(0, 60, size=n_rows)

    order_timestamps = (
        pd.DatetimeIndex(chosen_dates)
        + pd.to_timedelta(order_hour, unit="h")
        + pd.to_timedelta(order_minute, unit="m")
        + pd.to_timedelta(order_second, unit="s")
    )
    # Prediction happens at order acceptance (20-90 sec after placement)
    accept_lag_sec = rng.integers(20, 91, size=n_rows)
    prediction_timestamps = order_timestamps + pd.to_timedelta(accept_lag_sec, unit="s")

    order_day = order_timestamps.day_of_week.to_numpy()
    order_month = order_timestamps.month.to_numpy()
    is_weekend = order_day >= 5
    is_peak_hour = np.isin(order_hour, [12, 13, 14, 19, 20, 21, 22])

    # Festival flag: scheduled windows + ~0.8% local city festival spikes
    scheduled_fest_names = np.array(
        [festival_lookup.get(pd.Timestamp(d), "") for d in chosen_dates], dtype=object
    )
    is_scheduled_fest = scheduled_fest_names != ""
    local_fest_mask = (~is_scheduled_fest) & (rng.random(n_rows) < 0.008)
    is_festival = is_scheduled_fest | local_fest_mask
    festival_names = np.where(
        is_scheduled_fest,
        scheduled_fest_names,
        np.where(local_fest_mask, "Regional Festival", None),
    )

    # Assign city, rider, restaurant, and city_zone
    sampled_city_idx = rng.choice(len(city_codes), size=n_rows, p=city_weights)
    sampled_rider_idx = np.empty(n_rows, dtype=np.int32)
    sampled_rest_idx = np.empty(n_rows, dtype=np.int32)
    city_zones = np.empty(n_rows, dtype=object)
    cities = np.empty(n_rows, dtype=object)
    city_congestion = np.empty(n_rows, dtype=np.float64)
    city_rain_base = np.empty(n_rows, dtype=np.float64)
    city_temp_base = np.empty(n_rows, dtype=np.float64)

    tiers = np.array(["Metropolitan", "Urban", "Semi-Urban"])
    urban_cats = np.empty(n_rows, dtype=object)
    raw_city_names = np.empty(n_rows, dtype=object)
    for ci, code in enumerate(city_codes):
        mask = sampled_city_idx == ci
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        meta = CITY_CATALOG[code]
        r_pool = city_to_riders[ci]
        s_pool = city_to_rests[ci]
        sampled_rider_idx[mask] = rng.choice(r_pool, size=cnt)
        sampled_rest_idx[mask] = rng.choice(s_pool, size=cnt)
        chosen_tiers = rng.choice(tiers, size=cnt, p=meta["tier_weights"])
        cities[mask] = meta["city"]
        urban_cats[mask] = chosen_tiers
        raw_city_names[mask] = np.array([f"{meta['city']} | {t}" for t in chosen_tiers], dtype=object)
        city_congestion[mask] = meta["congestion"]
        city_rain_base[mask] = meta["rain_prob"]
        city_temp_base[mask] = meta["temp_base"]

    # Coordinates and Haversine distance (realistic right-skewed 0.8 - 22 km)
    r_lat = rest_lat[sampled_rest_idx]
    r_lon = rest_lon[sampled_rest_idx]
    city_zones = assign_spatial_zones_vectorized(pd.Series(cities), pd.Series(r_lat), pd.Series(r_lon)).to_numpy()
    bearing = rng.uniform(0, 2 * np.pi, size=n_rows)
    target_dist_km = np.clip(rng.gamma(shape=2.6, scale=2.7, size=n_rows) + 0.6, 0.7, 23.5)
    dlat = (target_dist_km / 111.0) * np.cos(bearing)
    dlon = (target_dist_km / (111.0 * np.cos(np.radians(r_lat)))) * np.sin(bearing)
    c_lat = np.round(r_lat + dlat, 6)
    c_lon = np.round(r_lon + dlon, 6)
    distance_km = np.round(_haversine_km(r_lat, r_lon, c_lat, c_lon), 3)

    # Weather simulation incorporating Indian monsoon months (Jun-Sep) & winter fog (Dec-Jan)
    is_monsoon = np.isin(order_month, [6, 7, 8, 9])
    is_winter = np.isin(order_month, [12, 1, 2])
    rain_p = np.clip(city_rain_base * np.where(is_monsoon, 2.1, np.where(is_winter, 0.4, 0.85)), 0.03, 0.55)
    fog_p = np.where(is_winter & np.isin(order_hour, [6, 7, 8, 9, 22, 23, 0]), 0.28, 0.08)

    u_w = rng.random(n_rows)
    weather_cond = np.full(n_rows, "Sunny", dtype=object)
    weather_cond = np.where(u_w < rain_p * 0.65, "Rainy", weather_cond)
    weather_cond = np.where((u_w >= rain_p * 0.65) & (u_w < rain_p), "Stormy", weather_cond)
    weather_cond = np.where((u_w >= rain_p) & (u_w < rain_p + fog_p), "Fog", weather_cond)
    weather_cond = np.where((u_w >= rain_p + fog_p) & (u_w < rain_p + fog_p + 0.22), "Cloudy", weather_cond)
    weather_cond = np.where((u_w >= rain_p + fog_p + 0.22) & (u_w < rain_p + fog_p + 0.34), "Windy", weather_cond)

    # Temperature and rainfall aligned with season, hour, and condition
    seasonal_temp = np.where(is_winter, -5.5, np.where(np.isin(order_month, [4, 5]), 5.5, 0.0))
    diurnal_temp = -4.0 * np.cos(2 * np.pi * (order_hour - 14) / 24.0)
    rain_cooling = np.where(np.isin(weather_cond, ["Rainy", "Stormy"]), -3.5, 0.0)
    temperature_c = np.round(
        np.clip(city_temp_base + seasonal_temp + diurnal_temp + rain_cooling + rng.normal(0, 2.2, n_rows), 8.0, 46.0),
        1,
    )
    rainfall_mm = np.where(
        weather_cond == "Stormy",
        np.round(rng.gamma(2.5, 6.0, n_rows) + 4.0, 1),
        np.where(
            weather_cond == "Rainy",
            np.round(rng.gamma(1.8, 3.2, n_rows) + 0.5, 1),
            np.where(weather_cond == "Cloudy", np.round(np.where(rng.random(n_rows) < 0.15, rng.uniform(0.1, 1.2, n_rows), 0.0), 1), 0.0),
        ),
    )

    # Traffic density driven by peak hour, city congestion, festival, rain, and randomness
    traffic_latent = (
        0.55
        + 0.95 * is_peak_hour.astype(np.float64)
        + 0.30 * is_weekend.astype(np.float64)
        + 0.85 * is_festival.astype(np.float64)
        + 0.40 * np.isin(weather_cond, ["Rainy", "Stormy", "Fog"]).astype(np.float64)
        + (city_congestion - 1.0) * 1.4
        + rng.normal(0.0, 0.78, n_rows)
    )
    traffic_level = np.where(
        traffic_latent < 0.95,
        "Low",
        np.where(
            traffic_latent < 1.70,
            "Medium",
            np.where(traffic_latent < 2.35, "High", "Jam"),
        ),
    )

    # Order category & rider attributes
    order_types = rng.choice(["Snack", "Meal", "Drinks", "Buffet"], size=n_rows, p=[0.25, 0.38, 0.17, 0.20])
    order_prep_base = np.where(
        order_types == "Drinks",
        6.5,
        np.where(order_types == "Snack", 9.0, np.where(order_types == "Meal", 12.5, 16.5)),
    )

    # Active rider orders (1 to 4): stacked deliveries surge on peak & festivals
    stack_score = (
        0.35 * is_peak_hour.astype(np.float64)
        + 0.70 * is_festival.astype(np.float64)
        + rng.normal(0.0, 0.65, n_rows)
    )
    active_rider_orders = np.where(
        stack_score < 0.15,
        1,
        np.where(stack_score < 1.05, 2, np.where(stack_score < 1.75, 3, 4)),
    )

    rider_rating = np.round(
        np.clip(rider_base_rating[sampled_rider_idx] + rng.normal(0.0, 0.12, n_rows), 2.5, 5.0),
        1,
    )
    rider_age = rng.integers(20, 40, size=n_rows)
    vehicle_type = vehicle_vocab[rider_vehicle_idx[sampled_rider_idx]]
    vehicle_condition = rider_vehicle_cond[sampled_rider_idx]

    # Prediction-time estimated preparation duration (does NOT see actual outcome)
    estimated_prep_time_min = np.round(
        np.clip(
            order_prep_base
            + rest_prep_bias[sampled_rest_idx]
            + 2.2 * is_peak_hour.astype(np.float64)
            + 4.5 * is_festival.astype(np.float64)
            + rng.normal(0.0, 1.5, n_rows),
            4.0,
            38.0,
        ),
        1,
    )

    # Post-prediction realized kitchen prep duration (excluded from ML inputs)
    actual_prep_time_min = np.round(
        np.clip(
            estimated_prep_time_min
            + rng.normal(0.4, 2.4, n_rows)
            + 1.8 * is_festival.astype(np.float64) * rng.random(n_rows),
            3.0,
            45.0,
        ),
        1,
    )

    # Travel component driven by road speed, traffic, weather, vehicle, rider, and operational noise
    traffic_mult = np.where(
        traffic_level == "Low",
        1.0,
        np.where(traffic_level == "Medium", 1.32, np.where(traffic_level == "High", 1.65, 2.05)),
    )
    weather_penalty = np.where(
        weather_cond == "Sunny",
        0.0,
        np.where(
            weather_cond == "Cloudy",
            1.1,
            np.where(
                weather_cond == "Windy",
                1.6,
                np.where(weather_cond == "Fog", 3.1, np.where(weather_cond == "Rainy", 3.4, 4.4)),
            ),
        ),
    ) + np.clip(rainfall_mm * 0.14, 0.0, 4.0)

    vehicle_speed_kmh = np.where(
        vehicle_type == "motorcycle",
        27.0,
        np.where(vehicle_type == "scooter", 24.5, 22.5),
    ) * (1.0 - 0.06 * (2 - vehicle_condition))

    travel_time_min = (distance_km / np.maximum(vehicle_speed_kmh / 60.0, 0.15)) * (
        0.58 * traffic_mult * city_congestion
    )
    workload_penalty = (active_rider_orders - 1) * rng.normal(3.9, 0.7, n_rows)
    rating_effect = (4.6 - rider_rating) * 3.0 + rider_skill_bias[sampled_rider_idx]
    festival_surge = is_festival.astype(np.float64) * rng.normal(9.5, 3.2, n_rows)
    rare_outlier_shock = np.where(rng.random(n_rows) < 0.015, rng.uniform(9.0, 22.0, n_rows), 0.0)
    operational_noise = rng.normal(0.0, 3.1, n_rows)

    actual_delivery_time_min = np.round(
        np.clip(
            actual_prep_time_min * 0.72
            + travel_time_min
            + weather_penalty
            + workload_penalty
            + rating_effect
            + festival_surge
            + rare_outlier_shock
            + operational_noise,
            10.0,
            95.0,
        ),
        1,
    )

    pickup_timestamps = order_timestamps + pd.to_timedelta(actual_prep_time_min, unit="m")
    delivered_at = order_timestamps + pd.to_timedelta(actual_delivery_time_min, unit="m")

    # Inject realistic raw imperfections (~2.5% missing ratings, ~1.5% missing weather temp, ~0.8% messy casing)
    miss_rating = rng.random(n_rows) < 0.025
    rider_rating_raw = np.where(miss_rating, np.nan, rider_rating)

    miss_age = rng.random(n_rows) < 0.020
    rider_age_raw = np.where(miss_age, np.nan, rider_age.astype(np.float64))

    miss_temp = rng.random(n_rows) < 0.015
    temp_raw = np.where(miss_temp, np.nan, temperature_c)
    rain_raw = np.where(miss_temp, np.nan, rainfall_mm)

    # Occasional inconsistent whitespace/casing in raw synthetic feed (cleaned in prepare_data.py)
    messy_weather = rng.random(n_rows) < 0.008
    weather_raw = np.where(messy_weather, pd.Series(weather_cond).str.lower() + " ", weather_cond)
    messy_traffic = rng.random(n_rows) < 0.008
    traffic_raw = np.where(messy_traffic, " " + pd.Series(traffic_level).str.upper(), traffic_level)

    df = pd.DataFrame(
        {
            "order_id": [f"SYN-{i + 1:07d}" for i in range(n_rows)],
            "order_timestamp": order_timestamps,
            "prediction_timestamp": prediction_timestamps,
            "city": cities,
            "raw_city_name": raw_city_names,
            "canonical_city_name": cities,
            "urbanization_category": urban_cats,
            "city_zone": city_zones,
            "restaurant_id": rest_ids[sampled_rest_idx],
            "rider_id": rider_ids[sampled_rider_idx],
            "latitude": np.round(r_lat, 6),
            "longitude": np.round(r_lon, 6),
            "location_precision": "simulated_city_centroid_offset",
            "restaurant_lat": np.round(r_lat, 6),
            "restaurant_lon": np.round(r_lon, 6),
            "customer_lat": c_lat,
            "customer_lon": c_lon,
            "distance_km": distance_km,
            "estimated_prep_time_min": estimated_prep_time_min,
            "actual_prep_time_min": actual_prep_time_min,
            "pickup_timestamp": pickup_timestamps,
            "delivered_at": delivered_at,
            "weather_condition": weather_raw,
            "temperature_c": temp_raw,
            "rainfall_mm": rain_raw,
            "traffic_level": traffic_raw,
            "rider_rating": rider_rating_raw,
            "rider_age": rider_age_raw,
            "active_rider_orders": active_rider_orders,
            "vehicle_type": vehicle_type,
            "vehicle_condition": vehicle_condition,
            "order_type": order_types,
            "order_hour": order_hour,
            "order_day": order_day,
            "is_weekend": is_weekend,
            "is_peak_hour": is_peak_hour,
            "is_festival": is_festival,
            "festival_name": festival_names,
            "actual_delivery_time_min": actual_delivery_time_min,
            "data_source": "deliveriq_synthetic_v1",
            "is_synthetic": True,
        }
    )
    return df


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Generate synthetic historical delivery orders.")
    parser.add_argument("--scale", choices=["dev", "full"], default=settings.dataset_scale)
    parser.add_argument("--total-rows", type=int, default=None, help="Override total target dataset rows.")
    parser.add_argument("--seed", type=int, default=settings.random_seed)
    args = parser.parse_args()

    data_dir = settings.resolve_path(settings.data_dir)
    raw_dir = data_dir / "raw"
    meta_dir = data_dir / "metadata"
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    # Check valid public row count if public CSV already exists
    public_valid_est = 38129
    public_csv = raw_dir / "zomato_cleaned.csv"
    if public_csv.exists():
        pub_df = pd.read_csv(public_csv, usecols=["Time_Orderd"])
        public_valid_est = int(pub_df["Time_Orderd"].notna().sum())

    if args.total_rows is not None:
        target_total = args.total_rows
    elif args.scale == "dev":
        target_total = 50000
    else:
        target_total = 500000

    n_synth = max(0, target_total - public_valid_est)
    print(f"Generating {n_synth:,} synthetic records (scale={args.scale}, target_total={target_total:,}, seed={args.seed})...")
    df = generate_synthetic_orders(n_rows=n_synth, seed=args.seed)

    out_path = raw_dir / "synthetic_orders.parquet"
    df.to_parquet(out_path, index=False)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scale": args.scale,
        "seed": args.seed,
        "target_total_rows": target_total,
        "synthetic_rows": int(len(df)),
        "public_valid_estimate": public_valid_est,
        "date_min": str(df["order_timestamp"].min()),
        "date_max": str(df["order_timestamp"].max()),
        "output_path": str(out_path.relative_to(PROJECT_ROOT)),
    }
    (meta_dir / "synthetic_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved {len(df):,} synthetic orders to {out_path}")


if __name__ == "__main__":
    main()
