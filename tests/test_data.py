"""Tests for dataset generation reproducibility, Zomato quirk parsing, and validation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scripts.generate_data import generate_synthetic_orders
from scripts.prepare_data import (
    _parse_zomato_time_series,
    clean_synthetic_df,
    transform_zomato_to_canonical,
)


def test_synthetic_generation_is_reproducible_with_fixed_seed():
    df1 = generate_synthetic_orders(n_rows=200, seed=123)
    df2 = generate_synthetic_orders(n_rows=200, seed=123)
    pd.testing.assert_frame_equal(df1, df2)
    assert (df1["is_synthetic"] == True).all()  # noqa: E712
    assert (df1["data_source"] == "deliveriq_synthetic_v1").all()


def test_synthetic_contains_expected_missingness_and_messy_values():
    df = generate_synthetic_orders(n_rows=2000, seed=42)
    assert df["rider_rating"].isna().sum() > 0
    assert df["temperature_c"].isna().sum() > 0
    cleaned, stats = clean_synthetic_df(df)
    assert stats["normalized_weather_casing_whitespace"] >= 0
    assert set(cleaned["weather_condition"].unique()).issubset(
        {"Sunny", "Cloudy", "Fog", "Stormy", "Windy", "Sandstorms", "Rainy"}
    )
    assert set(cleaned["traffic_level"].unique()).issubset({"Low", "Medium", "High", "Jam"})


def test_zomato_time_parser_handles_excel_fractions_and_24h_rollover():
    dates = pd.Series(["18-03-2022", "18-03-2022", "18-03-2022", "18-03-2022"])
    times = pd.Series(["0.833333333", "1", "24:15:00", None])
    parsed = _parse_zomato_time_series(dates, times)

    assert parsed.iloc[0].hour == 20 and parsed.iloc[0].minute == 0
    assert parsed.iloc[1].day == 19 and parsed.iloc[1].hour == 0 and parsed.iloc[1].minute == 0
    assert parsed.iloc[2].day == 19 and parsed.iloc[2].hour == 0 and parsed.iloc[2].minute == 15
    assert pd.isna(parsed.iloc[3])


def test_zomato_canonical_transform_excludes_missing_order_time_and_normalizes_city():
    raw = pd.DataFrame(
        [
            {
                "ID": "0x1",
                "Delivery_person_ID": "MUMRES01DEL01",
                "Delivery_person_Age": 25.0,
                "Delivery_person_Ratings": 4.8,
                "Restaurant_latitude": 19.12,
                "Restaurant_longitude": 72.83,
                "Delivery_location_latitude": 19.15,
                "Delivery_location_longitude": 72.86,
                "Order_Date": "18-03-2022",
                "Time_Orderd": "20:00",
                "Time_Order_picked": "20:15",
                "Weather_conditions": "Sunny",
                "Road_traffic_density": "High",
                "Vehicle_condition": 1,
                "Type_of_order": "Meal",
                "Type_of_vehicle": "motorcycle",
                "multiple_deliveries": 1.0,
                "Festival": "No",
                "City": "Metropolitian",
                "Time_taken (min)": 28,
                "distance_km": 4.5,
                "delivery_speed": "Average",
            },
            {
                "ID": "0x2",
                "Delivery_person_ID": "MUMRES01DEL02",
                "Delivery_person_Age": np.nan,
                "Delivery_person_Ratings": np.nan,
                "Restaurant_latitude": 19.12,
                "Restaurant_longitude": 72.83,
                "Delivery_location_latitude": 19.14,
                "Delivery_location_longitude": 72.85,
                "Order_Date": "18-03-2022",
                "Time_Orderd": np.nan,
                "Time_Order_picked": "20:15",
                "Weather_conditions": "Fog",
                "Road_traffic_density": "Low",
                "Vehicle_condition": 2,
                "Type_of_order": "Snack",
                "Type_of_vehicle": "scooter",
                "multiple_deliveries": 0.0,
                "Festival": "No",
                "City": "Urban",
                "Time_taken (min)": 19,
                "distance_km": 3.1,
                "delivery_speed": "Fast",
            },
        ]
    )
    canon, stats = transform_zomato_to_canonical(raw, seed=42)
    assert stats["dropped_missing_order_timestamp"] == 1
    assert len(canon) == 1
    assert canon.iloc[0]["city"] == "Mumbai"
    assert canon.iloc[0]["canonical_city_name"] == "Mumbai"
    assert canon.iloc[0]["raw_city_name"] == "MUM | Metropolitian"
    assert canon.iloc[0]["urbanization_category"] == "Metropolitan"
    assert canon.iloc[0]["city_zone"] == "Mumbai - Central"
    assert canon.iloc[0]["location_precision"] == "observed_gps"
    assert canon.iloc[0]["active_rider_orders"] == 2
    assert bool(canon.iloc[0]["is_synthetic"]) is False


def test_canonical_city_and_urbanization_separation():
    from app.ml.geo import assign_spatial_zone_sector, normalize_urbanization_category, resolve_canonical_city

    assert resolve_canonical_city("KNP") == "Kanpur"
    assert resolve_canonical_city("Bangalore") == "Bengaluru"
    assert resolve_canonical_city("BANG") == "Bengaluru"
    assert resolve_canonical_city("hyd") == "Hyderabad"
    assert normalize_urbanization_category("Metropolitian") == "Metropolitan"
    assert normalize_urbanization_category("Semi-Urban") == "Semi-Urban"

    # Spatial sector separates central band vs NE/NW/SE/SW quadrants relative to city centroid (26.476, 80.321)
    assert assign_spatial_zone_sector("Kanpur", 26.476368, 80.320708) == "Kanpur - Central"
    assert assign_spatial_zone_sector("Kanpur", 26.52, 80.36) == "Kanpur - North-East"
    assert assign_spatial_zone_sector("Kanpur", 26.43, 80.28) == "Kanpur - South-West"

    raw = pd.DataFrame(
        [
            {
                "ID": "0x10",
                "Delivery_person_ID": "KNPRES01DEL01",
                "Delivery_person_Age": 27.0,
                "Delivery_person_Ratings": 4.7,
                "Restaurant_latitude": np.nan,
                "Restaurant_longitude": np.nan,
                "Delivery_location_latitude": np.nan,
                "Delivery_location_longitude": np.nan,
                "Order_Date": "20-03-2022",
                "Time_Orderd": "19:30",
                "Time_Order_picked": "19:45",
                "Weather_conditions": "Sunny",
                "Road_traffic_density": "Medium",
                "Vehicle_condition": 1,
                "Type_of_order": "Meal",
                "Type_of_vehicle": "motorcycle",
                "multiple_deliveries": 0.0,
                "Festival": "No",
                "City": "Urban",
                "Time_taken (min)": 22,
                "distance_km": 3.5,
                "delivery_speed": "Fast",
            }
        ]
    )
    canon, _ = transform_zomato_to_canonical(raw, seed=42)
    assert canon.iloc[0]["canonical_city_name"] == "Kanpur"
    assert canon.iloc[0]["urbanization_category"] == "Urban"
    assert canon.iloc[0]["city_zone"].startswith("Kanpur - ")
    assert canon.iloc[0]["location_precision"] == "simulated_city_centroid_offset"
