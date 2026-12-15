"""Stateful interactive delivery route simulation engine.

Maintains consistent elapsed time, piecewise-linear polyline interpolation along
real returned route geometry, progress, remaining distance, scenario-adjusted
ETA under dynamic operational disruptions, and TTL/LRU session lifecycle.
Explicitly labeled SIMULATED DELIVERY.
"""

from __future__ import annotations

import math
import random
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, List, Optional, Tuple

from app.core.config import get_settings
from app.integrations.routing import haversine_km
from app.schemas.simulation import (
    SimulationControlRequest,
    SimulationCreateRequest,
    SimulationEventLog,
    SimulationEventRequest,
    SimulationStateResponse,
    SimulationStatus,
)

# At 1.0x playback speed, 1 real second advances 0.5 simulated delivery minutes
SIM_MIN_PER_REAL_SEC_AT_1X = 0.5


def _bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def compute_cumulative_distances(coords: List[List[float]]) -> Tuple[List[float], float]:
    """Compute cumulative Haversine distances along [[lon, lat], ...] coordinates."""
    cum = [0.0]
    total = 0.0
    for i in range(len(coords) - 1):
        lon1, lat1 = coords[i][0], coords[i][1]
        lon2, lat2 = coords[i + 1][0], coords[i + 1][1]
        seg = haversine_km(lat1, lon1, lat2, lon2)
        total += seg
        cum.append(total)
    return cum, total


def interpolate_along_route(
    coords: List[List[float]],
    cum_distances: List[float],
    fraction: float,
) -> Tuple[float, float, float]:
    """Interpolate (lat, lon, bearing_deg) along the route polyline at progress fraction in [0, 1]."""
    frac = max(0.0, min(1.0, fraction))
    total = cum_distances[-1]
    if total <= 1e-9 or len(coords) < 2:
        lon, lat = coords[0][0], coords[0][1]
        return lat, lon, 0.0
    if frac <= 0.0:
        b = _bearing_deg(coords[0][1], coords[0][0], coords[1][1], coords[1][0])
        return coords[0][1], coords[0][0], round(b, 1)
    if frac >= 1.0:
        b = _bearing_deg(coords[-2][1], coords[-2][0], coords[-1][1], coords[-1][0])
        return coords[-1][1], coords[-1][0], round(b, 1)

    target_d = frac * total
    for i in range(len(cum_distances) - 1):
        d0, d1 = cum_distances[i], cum_distances[i + 1]
        if d0 <= target_d <= d1:
            seg_len = max(1e-12, d1 - d0)
            local_t = (target_d - d0) / seg_len
            lon1, lat1 = coords[i][0], coords[i][1]
            lon2, lat2 = coords[i + 1][0], coords[i + 1][1]
            lat = lat1 + (lat2 - lat1) * local_t
            lon = lon1 + (lon2 - lon1) * local_t
            bearing = _bearing_deg(lat1, lon1, lat2, lon2)
            return round(lat, 6), round(lon, 6), round(bearing, 1)

    return coords[-1][1], coords[-1][0], 0.0


@dataclass
class SimulationInstance:
    simulation_id: str
    req: SimulationCreateRequest
    ml_predicted_duration_min: float
    model_version: str
    cum_distances: List[float]
    geom_total_km: float
    initial_geometry: List[List[float]] = field(default_factory=list)
    active_geometry: List[List[float]] = field(default_factory=list)
    status: SimulationStatus = "ready"
    playback_speed: float = 1.0
    elapsed_sim_min: float = 0.0
    scenario_adjusted_eta_min: float = 0.0
    total_distance_km: float = 0.0
    weather_condition: str = "Sunny"
    traffic_level: str = "Medium"
    active_rider_orders: int = 1
    estimated_prep_time_min: float = 12.0
    active_events: List[SimulationEventLog] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_wall_tick: Optional[datetime] = None

    def __post_init__(self) -> None:
        self.initial_geometry = [list(pt) for pt in self.req.route_geometry]
        self.active_geometry = [list(pt) for pt in self.req.route_geometry]
        self.scenario_adjusted_eta_min = round(self.ml_predicted_duration_min, 2)
        self.total_distance_km = round(self.req.road_distance_km, 3)
        self.playback_speed = self.req.playback_speed
        self.weather_condition = self.req.prediction_input.weather_condition
        self.traffic_level = self.req.prediction_input.traffic_level
        self.active_rider_orders = self.req.prediction_input.active_rider_orders
        self.estimated_prep_time_min = self.req.prediction_input.estimated_prep_time_min

    def advance_clock_to_now(self) -> None:
        now = datetime.now(timezone.utc)
        if self.status == "running" and self.last_wall_tick is not None:
            dt_real = max(0.0, (now - self.last_wall_tick).total_seconds())
            self._advance_sim(dt_real)
        self.last_wall_tick = now

    def _advance_sim(self, dt_real_seconds: float) -> None:
        if self.status != "running" or dt_real_seconds <= 0:
            return
        delta_sim = dt_real_seconds * SIM_MIN_PER_REAL_SEC_AT_1X * self.playback_speed
        self.elapsed_sim_min = min(self.scenario_adjusted_eta_min, self.elapsed_sim_min + delta_sim)
        self.updated_at = datetime.now(timezone.utc)
        if self.elapsed_sim_min >= self.scenario_adjusted_eta_min - 1e-6:
            self.elapsed_sim_min = self.scenario_adjusted_eta_min
            self.status = "completed"
            self.last_wall_tick = None

    def apply_control(self, ctrl: SimulationControlRequest) -> None:
        now = datetime.now(timezone.utc)
        if ctrl.action == "start":
            self.status = "running"
            self.last_wall_tick = now
        elif ctrl.action == "pause":
            self.advance_clock_to_now()
            if self.status == "running":
                self.status = "paused"
            self.last_wall_tick = None
        elif ctrl.action == "resume":
            if self.status in {"paused", "ready"}:
                self.status = "running"
                self.last_wall_tick = now
        elif ctrl.action == "reset":
            self.status = "ready"
            self.elapsed_sim_min = 0.0
            self.scenario_adjusted_eta_min = round(self.ml_predicted_duration_min, 2)
            self.total_distance_km = round(self.req.road_distance_km, 3)
            self.active_geometry = [list(pt) for pt in self.initial_geometry]
            self.cum_distances, self.geom_total_km = compute_cumulative_distances(self.active_geometry)
            self.weather_condition = self.req.prediction_input.weather_condition
            self.traffic_level = self.req.prediction_input.traffic_level
            self.active_rider_orders = self.req.prediction_input.active_rider_orders
            self.estimated_prep_time_min = self.req.prediction_input.estimated_prep_time_min
            self.active_events.clear()
            self.last_wall_tick = None
        elif ctrl.action == "set_speed":
            self.advance_clock_to_now()
            if ctrl.playback_speed is not None:
                self.playback_speed = ctrl.playback_speed
        elif ctrl.action == "step":
            if self.status == "ready":
                self.status = "running"
            self._advance_sim(ctrl.delta_real_seconds)
            self.last_wall_tick = now
        self.updated_at = now

    def inject_event(self, ev: SimulationEventRequest) -> SimulationEventLog:
        self.advance_clock_to_now()
        rng = random.Random(self.req.simulation_seed + len(self.active_events) * 17)
        sev_mult = 1.8 if ev.severity == "severe" else 1.0
        jitter = rng.uniform(0.9, 1.15)
        impact_min = 0.0
        desc = ""

        if ev.event_type == "traffic_congestion":
            upgrade = {"Low": "Medium", "Medium": "High", "High": "Jam", "Jam": "Jam"}
            self.traffic_level = upgrade.get(self.traffic_level, "High")
            if ev.severity == "severe":
                self.traffic_level = "Jam"
            impact_min = round(4.2 * sev_mult * jitter, 2)
            desc = f"Simulated traffic surge escalated road density to {self.traffic_level} (+{impact_min:.1f} min)."
        elif ev.event_type == "sudden_rainfall":
            self.weather_condition = "Stormy" if ev.severity == "severe" else "Rainy"
            impact_min = round(3.8 * sev_mult * jitter, 2)
            desc = f"Simulated weather shift to {self.weather_condition} reduced average travel speed (+{impact_min:.1f} min)."
        elif ev.event_type == "prep_delay":
            extra_prep = round(4.5 * sev_mult * jitter, 1)
            self.estimated_prep_time_min = round(self.estimated_prep_time_min + extra_prep, 1)
            impact_min = extra_prep
            desc = f"Simulated kitchen preparation bottleneck added +{impact_min:.1f} min to handoff."
        elif ev.event_type == "workload_change":
            inc = 2 if ev.severity == "severe" else 1
            self.active_rider_orders = min(6, self.active_rider_orders + inc)
            impact_min = round(3.6 * inc * jitter, 2)
            desc = f"Simulated rider batching raised active orders to {self.active_rider_orders} (+{impact_min:.1f} min)."
        elif ev.event_type == "route_disruption":
            # Perturb remaining segment geometry slightly to represent a local street detour
            if len(self.active_geometry) >= 3:
                cur_frac = min(0.85, max(0.1, self.elapsed_sim_min / max(0.01, self.scenario_adjusted_eta_min)))
                mid_idx = max(1, min(len(self.active_geometry) - 2, int(len(self.active_geometry) * (cur_frac + 0.15))))
                shift = 0.0045 * sev_mult
                self.active_geometry[mid_idx] = [
                    round(self.active_geometry[mid_idx][0] + shift, 6),
                    round(self.active_geometry[mid_idx][1] + shift * 0.75, 6),
                ]
                self.cum_distances, self.geom_total_km = compute_cumulative_distances(self.active_geometry)
            detour_km = round(0.75 * sev_mult * jitter, 2)
            self.total_distance_km = round(self.total_distance_km + detour_km, 3)
            impact_min = round(4.8 * sev_mult * jitter, 2)
            desc = f"Simulated arterial detour added +{detour_km:.2f} km and +{impact_min:.1f} min."

        if ev.note:
            desc = f"{desc} ({ev.note})"

        self.scenario_adjusted_eta_min = round(
            max(self.elapsed_sim_min + 0.5, self.scenario_adjusted_eta_min + impact_min), 2
        )
        if self.status == "completed":
            self.status = "running"
            self.last_wall_tick = datetime.now(timezone.utc)

        log = SimulationEventLog(
            timestamp_sim_min=round(self.elapsed_sim_min, 2),
            event_type=ev.event_type,
            severity=ev.severity,
            impact_min=impact_min,
            description=desc,
        )
        self.active_events.append(log)
        self.updated_at = datetime.now(timezone.utc)
        return log

    def to_response(self) -> SimulationStateResponse:
        self.advance_clock_to_now()
        eta = max(0.01, self.scenario_adjusted_eta_min)
        fraction = max(0.0, min(1.0, self.elapsed_sim_min / eta))
        cur_lat, cur_lon, cur_bearing = interpolate_along_route(
            self.active_geometry, self.cum_distances, fraction
        )
        dist_traveled = round(self.total_distance_km * fraction, 3)
        dist_remaining = round(max(0.0, self.total_distance_km - dist_traveled), 3)
        rem_eta = round(max(0.0, self.scenario_adjusted_eta_min - self.elapsed_sim_min), 2)

        return SimulationStateResponse(
            simulation_id=self.simulation_id,
            label="SIMULATED DELIVERY",
            scenario_name=self.req.scenario_name,
            city=self.req.city,
            city_zone=self.req.city_zone,
            restaurant_name=self.req.restaurant_name,
            customer_name=self.req.customer_name,
            status=self.status,
            playback_speed=self.playback_speed,
            simulation_seed=self.req.simulation_seed,
            origin_lat=self.req.origin_lat,
            origin_lon=self.req.origin_lon,
            dest_lat=self.req.dest_lat,
            dest_lon=self.req.dest_lon,
            current_lat=cur_lat,
            current_lon=cur_lon,
            current_bearing_deg=cur_bearing,
            route_geometry=self.active_geometry,
            total_distance_km=self.total_distance_km,
            distance_traveled_km=dist_traveled,
            remaining_distance_km=dist_remaining,
            progress_pct=round(fraction * 100.0, 2),
            ml_predicted_duration_min=round(self.ml_predicted_duration_min, 2),
            scenario_adjusted_eta_min=round(self.scenario_adjusted_eta_min, 2),
            elapsed_sim_min=round(self.elapsed_sim_min, 2),
            remaining_eta_min=rem_eta,
            weather_condition=self.weather_condition,
            traffic_level=self.traffic_level,
            active_rider_orders=self.active_rider_orders,
            estimated_prep_time_min=self.estimated_prep_time_min,
            active_events=list(self.active_events),
            model_version=self.model_version,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class SimulationStore:
    """Thread-safe bounded LRU + TTL in-memory store for active delivery simulations."""

    def __init__(
        self,
        ttl_sec: Optional[int] = None,
        max_items: Optional[int] = None,
        clock_fn: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        settings = get_settings()
        self.ttl_sec = int(ttl_sec if ttl_sec is not None else settings.simulation_ttl_sec)
        self.max_items = max(1, int(max_items if max_items is not None else settings.simulation_max_items))
        self._clock = clock_fn
        self._lock = threading.Lock()
        self._items: OrderedDict[str, SimulationInstance] = OrderedDict()

    def cleanup_expired(self) -> int:
        now = self._clock()
        expired_ids = [
            sid
            for sid, inst in self._items.items()
            if (now - inst.updated_at).total_seconds() > self.ttl_sec
        ]
        for sid in expired_ids:
            self._items.pop(sid, None)
        return len(expired_ids)

    def _evict_if_needed(self) -> None:
        self.cleanup_expired()
        while len(self._items) >= self.max_items:
            # Prefer evicting oldest inactive/completed entry first if available
            victim = None
            for sid, inst in self._items.items():
                if inst.status != "running":
                    victim = sid
                    break
            if victim is not None:
                self._items.pop(victim, None)
            else:
                self._items.popitem(last=False)

    def count(self) -> int:
        with self._lock:
            self.cleanup_expired()
            return len(self._items)

    def create(
        self,
        req: SimulationCreateRequest,
        ml_predicted_duration_min: float,
        model_version: str,
    ) -> SimulationStateResponse:
        cum_dists, geom_total = compute_cumulative_distances(req.route_geometry)
        sim_id = f"sim-{uuid.uuid4().hex[:10]}"
        now = self._clock()
        inst = SimulationInstance(
            simulation_id=sim_id,
            req=req,
            ml_predicted_duration_min=ml_predicted_duration_min,
            model_version=model_version,
            cum_distances=cum_dists,
            geom_total_km=geom_total,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._evict_if_needed()
            self._items[sim_id] = inst
            return inst.to_response()

    def _get_valid_locked(self, simulation_id: str) -> Optional[SimulationInstance]:
        self.cleanup_expired()
        inst = self._items.get(simulation_id)
        if inst is None:
            return None
        self._items.move_to_end(simulation_id)
        return inst

    def get(self, simulation_id: str) -> Optional[SimulationStateResponse]:
        with self._lock:
            inst = self._get_valid_locked(simulation_id)
            return inst.to_response() if inst is not None else None

    def control(self, simulation_id: str, ctrl: SimulationControlRequest) -> Optional[SimulationStateResponse]:
        with self._lock:
            inst = self._get_valid_locked(simulation_id)
            if inst is None:
                return None
            inst.apply_control(ctrl)
            inst.updated_at = self._clock()
            return inst.to_response()

    def inject_event(self, simulation_id: str, ev: SimulationEventRequest) -> Optional[SimulationStateResponse]:
        with self._lock:
            inst = self._get_valid_locked(simulation_id)
            if inst is None:
                return None
            inst.inject_event(ev)
            inst.updated_at = self._clock()
            return inst.to_response()


_sim_store: Optional[SimulationStore] = None


def get_simulation_store() -> SimulationStore:
    global _sim_store
    if _sim_store is None:
        _sim_store = SimulationStore()
    return _sim_store
