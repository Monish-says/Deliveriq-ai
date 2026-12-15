"""Prediction, local explainability, and dynamic UI options endpoints."""

from __future__ import annotations

from typing import Dict, List

from fastapi import APIRouter, HTTPException, status

from app.database.connection import DatabaseUnavailableError
from app.database.repository import AnalyticsRepository
from app.ml.geo import assign_spatial_zone_sector
from app.ml.inference import ModelUnavailableError, get_inference_service
from app.schemas.prediction import (
    DemoLocation,
    ExplainResponse,
    OptionsResponse,
    PredictionRequest,
    PredictionResponse,
    VALID_ORDER_TYPE,
    VALID_TRAFFIC,
    VALID_URBANIZATION,
    VALID_VEHICLE,
    VALID_WEATHER,
)
from scripts.generate_data import CITY_CATALOG

router = APIRouter(prefix="/api/v1", tags=["Prediction & Explainability"])


def _build_demo_locations(city: str, center_lat: float, center_lon: float) -> List[DemoLocation]:
    slug = city.lower().replace(" ", "-")
    pts = [
        ("rest-1", f"{city} Central Kitchen Hub", "restaurant", round(center_lat + 0.008, 5), round(center_lon - 0.007, 5)),
        ("rest-2", f"{city} Tech Corridor Bistro", "restaurant", round(center_lat - 0.022, 5), round(center_lon + 0.020, 5)),
        ("cust-1", f"{city} Midtown Dropoff", "customer", round(center_lat - 0.020, 5), round(center_lon + 0.024, 5)),
        ("cust-2", f"{city} North Residential Sector", "customer", round(center_lat + 0.036, 5), round(center_lon + 0.019, 5)),
    ]
    return [
        DemoLocation(
            id=f"demo-{tag}-{slug}",
            name=name,
            kind=kind,
            city=city,
            city_zone=assign_spatial_zone_sector(city, lat, lon),
            lat=lat,
            lon=lon,
            is_synthetic_demo=True,
        )
        for tag, name, kind, lat, lon in pts
    ]


@router.post("/predict", response_model=PredictionResponse)
def predict_delivery_time(req: PredictionRequest) -> PredictionResponse:
    """Predict total delivery duration (min) using trained classical ML pipeline."""
    svc = get_inference_service()
    try:
        return svc.predict(req)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.post("/explain", response_model=ExplainResponse)
def explain_delivery_prediction(req: PredictionRequest) -> ExplainResponse:
    """Compute exact per-order SHAP feature attributions for a delivery prediction."""
    svc = get_inference_service()
    try:
        return svc.explain(req)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get("/options", response_model=OptionsResponse)
def get_prediction_options() -> OptionsResponse:
    """Serve dynamic canonical city/spatial-zone dropdowns, baselines, and demo coordinates."""
    city_zones: Dict[str, List[str]] = {}
    zone_baselines: Dict[str, float] = {}
    demo_locations: Dict[str, List[DemoLocation]] = {}

    try:
        repo = AnalyticsRepository()
        raw = repo.get_dynamic_options()
        for row in raw.get("zone_rows", []):
            c = row["city"]
            z = row["city_zone"]
            city_zones.setdefault(c, []).append(z)
            zone_baselines[z] = float(row["avg_delivery_min"])
            if c not in demo_locations:
                # Anchor demo presets around Central sector centroid if present
                demo_locations[c] = _build_demo_locations(
                    c, float(row["center_lat"]), float(row["center_lon"])
                )
    except DatabaseUnavailableError:
        for meta in CITY_CATALOG.values():
            c = meta["city"]
            z_list = [
                f"{c} - Central",
                f"{c} - North-East",
                f"{c} - North-West",
                f"{c} - South-East",
                f"{c} - South-West",
            ]
            city_zones[c] = z_list
            for z in z_list:
                zone_baselines[z] = 26.5
            demo_locations[c] = _build_demo_locations(c, meta["lat"], meta["lon"])

    cities = sorted(city_zones.keys())
    return OptionsResponse(
        cities=cities,
        city_zones=city_zones,
        urbanization_categories=sorted(VALID_URBANIZATION),
        weather_conditions=sorted(VALID_WEATHER),
        traffic_levels=["Low", "Medium", "High", "Jam"],
        vehicle_types=sorted(VALID_VEHICLE),
        order_types=sorted(VALID_ORDER_TYPE),
        demo_locations=demo_locations,
        zone_baselines=zone_baselines,
    )
