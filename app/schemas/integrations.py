"""Schemas for external integration adapters (weather, routing, traffic, map)."""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


IntegrationState = Literal["Connected", "Degraded", "Disconnected", "Simulated", "Unavailable"]


class IntegrationStatusItem(BaseModel):
    """Health and metadata for a single platform component or external API."""

    name: str
    category: str
    status: IntegrationState
    provider: str
    message: str
    is_live_data: bool
    last_checked: datetime
    requires_api_key: bool = False
    api_key_configured: bool = False


class IntegrationsStatusResponse(BaseModel):
    """Overall system & integration connectivity status."""

    items: List[IntegrationStatusItem]


class RouteRequest(BaseModel):
    """Origin and destination coordinates for road routing."""

    origin_lat: float = Field(..., ge=-90.0, le=90.0)
    origin_lon: float = Field(..., ge=-180.0, le=180.0)
    dest_lat: float = Field(..., ge=-90.0, le=90.0)
    dest_lon: float = Field(..., ge=-180.0, le=180.0)
    profile: str = Field(default="driving-car")


class RouteResponse(BaseModel):
    """Returned road route geometry, distance, and provider metadata."""

    geometry: List[List[float]]  # [[lon, lat], ...]
    road_distance_km: float
    straight_line_distance_km: float
    estimated_route_duration_min: float
    profile: str
    provider: str
    is_fallback_geometry: bool
    note: str
    retrieved_at: datetime


class WeatherLookupResponse(BaseModel):
    """Current weather data retrieved from Open-Meteo or documented fallback."""

    city: str
    lat: float
    lon: float
    weather_condition: str
    weather_code: Optional[int] = None
    temperature_c: float
    rainfall_mm: float
    precipitation_mm: float
    wind_speed_kmh: float
    provider: str
    is_live_data: bool
    retrieved_at: datetime
    note: str


class TrafficLookupResponse(BaseModel):
    """Traffic condition data from TomTom Orbis Traffic Flow or labeled scenario fallback."""

    lat: float
    lon: float
    traffic_level: str
    current_speed_kmh: Optional[float] = None
    free_flow_speed_kmh: Optional[float] = None
    relative_congestion: Optional[float] = None
    road_segment: Optional[str] = None
    provider: str
    is_live_data: bool
    retrieved_at: datetime
    note: str
