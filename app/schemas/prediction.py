"""Schemas for delivery duration prediction, explanations, and option lookups."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.ml.geo import normalize_urbanization_category, resolve_canonical_city


VALID_WEATHER = {"Sunny", "Cloudy", "Fog", "Stormy", "Windy", "Sandstorms", "Rainy"}
VALID_TRAFFIC = {"Low", "Medium", "High", "Jam"}
VALID_VEHICLE = {"motorcycle", "scooter", "electric_scooter", "bicycle"}
VALID_ORDER_TYPE = {"Snack", "Meal", "Drinks", "Buffet"}
VALID_URBANIZATION = {"Metropolitan", "Urban", "Semi-Urban"}


class PredictionRequest(BaseModel):
    """Prediction-time request schema strictly excluding post-acceptance outcomes."""

    city: str = Field(..., min_length=2, max_length=64)
    urbanization_category: str = Field(default="Metropolitan", max_length=32)
    city_zone: str = Field(..., min_length=2, max_length=96)
    distance_km: float = Field(..., gt=0.05, le=50.0)
    estimated_prep_time_min: float = Field(..., ge=2.0, le=90.0)
    order_hour: int = Field(..., ge=0, le=23)
    order_day: int = Field(..., ge=0, le=6, description="0=Monday .. 6=Sunday")
    is_weekend: Optional[bool] = None
    weather_condition: str = Field(default="Sunny")
    temperature_c: float = Field(default=28.0, ge=-10.0, le=55.0)
    rainfall_mm: float = Field(default=0.0, ge=0.0, le=200.0)
    traffic_level: str = Field(default="Medium")
    rider_rating: float = Field(default=4.6, ge=1.0, le=5.0)
    active_rider_orders: int = Field(default=1, ge=1, le=6)
    vehicle_type: str = Field(default="motorcycle")
    vehicle_condition: int = Field(default=1, ge=0, le=3)
    order_type: str = Field(default="Meal")
    is_festival: bool = False
    rider_hist_avg_20: Optional[float] = Field(default=None, ge=5.0, le=120.0)
    rider_hist_order_count: int = Field(default=20, ge=0, le=100000)
    zone_prev_hour_avg_delivery: Optional[float] = Field(default=None, ge=5.0, le=120.0)
    zone_prev_hour_order_count: int = Field(default=10, ge=0, le=50000)
    input_source: str = Field(default="manual", max_length=64)
    weather_source: str = Field(default="manual", max_length=32)
    prediction_timestamp: Optional[datetime] = None

    @field_validator("city")
    @classmethod
    def normalize_city(cls, v: str) -> str:
        return resolve_canonical_city(v)

    @field_validator("urbanization_category")
    @classmethod
    def validate_urbanization(cls, v: str) -> str:
        val = normalize_urbanization_category(v)
        if val not in VALID_URBANIZATION:
            raise ValueError(f"urbanization_category must be one of {sorted(VALID_URBANIZATION)}")
        return val

    @field_validator("weather_condition")
    @classmethod
    def validate_weather(cls, v: str) -> str:
        val = v.strip().title()
        if val not in VALID_WEATHER:
            raise ValueError(f"weather_condition must be one of {sorted(VALID_WEATHER)}")
        return val

    @field_validator("traffic_level")
    @classmethod
    def validate_traffic(cls, v: str) -> str:
        val = v.strip().title()
        if val not in VALID_TRAFFIC:
            raise ValueError(f"traffic_level must be one of {sorted(VALID_TRAFFIC)}")
        return val

    @field_validator("vehicle_type")
    @classmethod
    def validate_vehicle(cls, v: str) -> str:
        val = v.strip().lower()
        if val not in VALID_VEHICLE:
            raise ValueError(f"vehicle_type must be one of {sorted(VALID_VEHICLE)}")
        return val

    @field_validator("order_type")
    @classmethod
    def validate_order_type(cls, v: str) -> str:
        val = v.strip().title()
        if val not in VALID_ORDER_TYPE:
            raise ValueError(f"order_type must be one of {sorted(VALID_ORDER_TYPE)}")
        return val


class FeatureContribution(BaseModel):
    """Single feature contribution toward predicted delivery duration."""

    feature: str
    display_name: str
    value: str
    contribution_min: float
    direction: Literal["increases_delay", "reduces_delay", "neutral"]


class PredictionResponse(BaseModel):
    """Prediction response with ID, feature echo, uncertainty band, and SHAP explanations."""

    prediction_id: str
    predicted_delivery_time_min: float
    expected_range_low_min: float
    expected_range_high_min: float
    delay_risk_level: Literal["low", "moderate", "high"]
    is_likely_delayed: bool
    delay_threshold_min: float
    model_name: str
    model_version: str
    prediction_timestamp: datetime
    input_source: str
    weather_source: str
    input_summary: Dict[str, Any]
    feature_sources: Dict[str, str]
    top_factors: List[FeatureContribution]
    summary_explanation: str


class ExplainResponse(BaseModel):
    """Detailed feature contribution breakdown for a single prediction."""

    predicted_delivery_time_min: float
    base_value_min: float
    model_name: str
    model_version: str
    method: str
    contributions: List[FeatureContribution]
    summary_explanation: str


class DemoLocation(BaseModel):
    """Explicitly labeled demo restaurant or customer location in a supported city."""

    id: str
    name: str
    kind: Literal["restaurant", "customer"]
    city: str
    city_zone: str
    lat: float
    lon: float
    is_synthetic_demo: bool = True


class OptionsResponse(BaseModel):
    """Dynamic form and simulation options served from backend & database."""

    cities: List[str]
    city_zones: Dict[str, List[str]]
    urbanization_categories: List[str]
    weather_conditions: List[str]
    traffic_levels: List[str]
    vehicle_types: List[str]
    order_types: List[str]
    demo_locations: Dict[str, List[DemoLocation]]
    zone_baselines: Dict[str, float]
