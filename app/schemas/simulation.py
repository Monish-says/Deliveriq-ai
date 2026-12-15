"""Schemas for the interactive live delivery simulation engine."""

from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.prediction import PredictionRequest


SimulationStatus = Literal["ready", "running", "paused", "completed", "reset"]
SimulationControlAction = Literal["start", "pause", "resume", "reset", "set_speed", "step"]
SimulationEventType = Literal[
    "traffic_congestion",
    "sudden_rainfall",
    "prep_delay",
    "workload_change",
    "route_disruption",
]


class SimulationCreateRequest(BaseModel):
    """Create a reproducible simulated delivery scenario."""

    scenario_name: str = Field(default="Standard Delivery Scenario", max_length=120)
    city: str
    city_zone: str
    restaurant_name: str
    customer_name: str
    origin_lat: float = Field(..., ge=-90.0, le=90.0)
    origin_lon: float = Field(..., ge=-180.0, le=180.0)
    dest_lat: float = Field(..., ge=-90.0, le=90.0)
    dest_lon: float = Field(..., ge=-180.0, le=180.0)
    route_geometry: List[List[float]] = Field(..., min_length=2)
    road_distance_km: float = Field(..., gt=0.05, le=100.0)
    prediction_input: PredictionRequest
    playback_speed: float = Field(default=1.0, ge=0.5, le=20.0)
    simulation_seed: int = Field(default=42, ge=0)


class SimulationEventRequest(BaseModel):
    """Inject a dynamic operational event during simulation."""

    event_type: SimulationEventType
    severity: Literal["moderate", "severe"] = "moderate"
    note: Optional[str] = Field(default=None, max_length=200)


class SimulationControlRequest(BaseModel):
    """Control playback state or advance deterministic simulation time."""

    action: SimulationControlAction
    playback_speed: Optional[float] = Field(default=None, ge=0.5, le=20.0)
    delta_real_seconds: float = Field(default=1.0, ge=0.0, le=60.0)


class SimulationEventLog(BaseModel):
    """Recorded dynamic simulation event."""

    timestamp_sim_min: float
    event_type: SimulationEventType
    severity: str
    impact_min: float
    description: str


class SimulationStateResponse(BaseModel):
    """Authoritative server state for a simulated delivery."""

    simulation_id: str
    label: str = "SIMULATED DELIVERY"
    scenario_name: str
    city: str
    city_zone: str
    restaurant_name: str
    customer_name: str
    status: SimulationStatus
    playback_speed: float
    simulation_seed: int
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    current_lat: float
    current_lon: float
    current_bearing_deg: float
    route_geometry: List[List[float]]
    total_distance_km: float
    distance_traveled_km: float
    remaining_distance_km: float
    progress_pct: float
    ml_predicted_duration_min: float
    scenario_adjusted_eta_min: float
    elapsed_sim_min: float
    remaining_eta_min: float
    weather_condition: str
    traffic_level: str
    active_rider_orders: int
    estimated_prep_time_min: float
    active_events: List[SimulationEventLog]
    model_version: str
    created_at: datetime
    updated_at: datetime
