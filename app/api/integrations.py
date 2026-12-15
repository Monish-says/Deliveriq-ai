"""External integration status, road routing, live weather, and traffic endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List
from urllib.parse import urlparse

from fastapi import APIRouter, Query

from app.core.config import get_settings
from app.database.connection import get_db_manager
from app.integrations.map_style import check_map_style_status
from app.integrations.routing import calculate_route, check_routing_status
from app.integrations.traffic import check_traffic_status, fetch_traffic_flow
from app.integrations.weather import check_weather_status, fetch_current_weather
from app.ml.inference import ModelUnavailableError, get_inference_service
from app.schemas.integrations import (
    IntegrationStatusItem,
    IntegrationsStatusResponse,
    RouteRequest,
    RouteResponse,
    TrafficLookupResponse,
    WeatherLookupResponse,
)

router = APIRouter(prefix="/api/v1", tags=["External Integrations & Routing"])


@router.get("/integrations/status", response_model=IntegrationsStatusResponse)
def integrations_status() -> IntegrationsStatusResponse:
    """Check real connectivity across FastAPI, PostgreSQL, ML Model, Weather, Routing, Traffic, and Map tiles."""
    now = datetime.now(timezone.utc)
    settings = get_settings()
    items: List[IntegrationStatusItem] = []

    items.append(
        IntegrationStatusItem(
            name="FastAPI Backend",
            category="Core API",
            status="Connected",
            provider="FastAPI + Uvicorn",
            message="API gateway and inference router responding.",
            is_live_data=True,
            last_checked=now,
        )
    )

    db_mgr = get_db_manager()
    db_ok, db_msg = db_mgr.health_check()
    parsed_db = urlparse(db_mgr.database_url)
    db_host = parsed_db.hostname or settings.postgres_host
    db_port = parsed_db.port or (5432 if "neon.tech" in db_host else settings.postgres_port)
    db_name = (parsed_db.path or "").lstrip("/") or settings.postgres_db
    items.append(
        IntegrationStatusItem(
            name="PostgreSQL 17",
            category="Database",
            status="Connected" if db_ok else "Disconnected",
            provider=f"postgresql://{db_host}:{db_port}/{db_name}",
            message=db_msg,
            is_live_data=db_ok,
            last_checked=now,
        )
    )

    infer = get_inference_service()
    if not infer.is_loaded:
        try:
            infer.load()
        except ModelUnavailableError:
            pass
    items.append(
        IntegrationStatusItem(
            name="Classical ML Engine",
            category="ML Inference",
            status="Connected" if infer.is_loaded else "Unavailable",
            provider=infer.model_version,
            message=(
                f"Model bundle active ({infer.model_version})."
                if infer.is_loaded
                else (infer.load_error or "Model artifact unavailable.")
            ),
            is_live_data=infer.is_loaded,
            last_checked=now,
        )
    )

    items.append(check_weather_status())
    items.append(check_routing_status())
    items.append(check_traffic_status())
    items.append(check_map_style_status())
    return IntegrationsStatusResponse(items=items)


@router.post("/routes", response_model=RouteResponse)
def compute_road_route(req: RouteRequest) -> RouteResponse:
    """Calculate road route geometry and road distance via configured routing provider."""
    return calculate_route(req)


@router.get("/weather", response_model=WeatherLookupResponse)
def lookup_weather(
    city: str = Query(default="Mumbai"),
    lat: float = Query(default=19.122, ge=-90.0, le=90.0),
    lon: float = Query(default=72.835, ge=-180.0, le=180.0),
) -> WeatherLookupResponse:
    """Retrieve live weather from Open-Meteo or return an explicitly labeled fallback."""
    return fetch_current_weather(city=city, lat=lat, lon=lon)


@router.get("/traffic", response_model=TrafficLookupResponse)
def lookup_traffic(
    lat: float = Query(default=19.122, ge=-90.0, le=90.0),
    lon: float = Query(default=72.835, ge=-180.0, le=180.0),
    fallback_level: str = Query(default="Medium"),
) -> TrafficLookupResponse:
    """Retrieve TomTom Traffic Flow telemetry if configured, otherwise labeled scenario fallback."""
    return fetch_traffic_flow(lat=lat, lon=lon, fallback_level=fallback_level)
