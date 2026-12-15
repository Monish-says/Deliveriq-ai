"""Tests for delivery simulation route interpolation, playback controls, and disruptions."""

from __future__ import annotations

from app.schemas.prediction import PredictionRequest
from app.schemas.simulation import (
    SimulationControlRequest,
    SimulationCreateRequest,
    SimulationEventRequest,
)
from app.simulation.engine import (
    SimulationStore,
    compute_cumulative_distances,
    interpolate_along_route,
)


def _sample_create_req() -> SimulationCreateRequest:
    # L-shaped route polyline to prove interpolation follows route corners, not straight-line chord
    coords = [
        [72.8300, 19.1200],
        [72.8600, 19.1200],
        [72.8600, 19.1500],
    ]
    return SimulationCreateRequest(
        scenario_name="Mumbai Test L-Route",
        city="Mumbai",
        city_zone="Mumbai - Metropolitan",
        restaurant_name="Test Rest",
        customer_name="Test Cust",
        origin_lat=19.1200,
        origin_lon=72.8300,
        dest_lat=19.1500,
        dest_lon=72.8600,
        route_geometry=coords,
        road_distance_km=6.5,
        prediction_input=PredictionRequest(
            city="Mumbai",
            city_zone="Mumbai - Metropolitan",
            distance_km=6.5,
            estimated_prep_time_min=12.0,
            order_hour=19,
            order_day=4,
            weather_condition="Sunny",
            traffic_level="Medium",
        ),
        playback_speed=2.0,
        simulation_seed=42,
    )


def test_polyline_interpolation_follows_route_geometry_midpoint():
    coords = [
        [72.8300, 19.1200],
        [72.8600, 19.1200],
        [72.8600, 19.1500],
    ]
    cum, total = compute_cumulative_distances(coords)
    assert total > 0

    lat0, lon0, _ = interpolate_along_route(coords, cum, 0.0)
    assert abs(lat0 - 19.1200) < 1e-4 and abs(lon0 - 72.8300) < 1e-4

    # Around 50% of an L-shaped route should be near the corner [72.8600, 19.1200], NOT on diagonal!
    lat_mid, lon_mid, _ = interpolate_along_route(coords, cum, 0.48)
    assert abs(lat_mid - 19.1200) < 0.003
    assert lon_mid > 72.855

    lat1, lon1, _ = interpolate_along_route(coords, cum, 1.0)
    assert abs(lat1 - 19.1500) < 1e-4 and abs(lon1 - 72.8600) < 1e-4


def test_simulation_controls_progress_and_disruption_consistency():
    store = SimulationStore()
    req = _sample_create_req()
    sim = store.create(req, ml_predicted_duration_min=30.0, model_version="test-v1")
    assert sim.label == "SIMULATED DELIVERY"
    assert sim.status == "ready"
    assert sim.progress_pct == 0.0
    assert sim.remaining_distance_km == 6.5

    # Start and deterministically advance 10 real seconds at 2.0x speed (= 10 sim minutes)
    store.control(sim.simulation_id, SimulationControlRequest(action="start"))
    s_step = store.control(sim.simulation_id, SimulationControlRequest(action="step", delta_real_seconds=10.0))
    assert s_step is not None
    assert s_step.status == "running"
    assert abs(s_step.elapsed_sim_min - 10.0) < 0.2
    assert abs(s_step.progress_pct - 33.33) < 1.0
    assert abs(s_step.distance_traveled_km + s_step.remaining_distance_km - s_step.total_distance_km) < 0.02
    assert abs(s_step.remaining_eta_min - 20.0) < 0.2

    # Pause & Resume
    s_pause = store.control(sim.simulation_id, SimulationControlRequest(action="pause"))
    assert s_pause is not None and s_pause.status == "paused"
    s_res = store.control(sim.simulation_id, SimulationControlRequest(action="resume"))
    assert s_res is not None and s_res.status == "running"

    # Inject disruption: updates scenario_adjusted_eta_min without altering original ml_predicted_duration_min
    s_ev = store.inject_event(
        sim.simulation_id,
        SimulationEventRequest(event_type="traffic_congestion", severity="severe"),
    )
    assert s_ev is not None
    assert s_ev.ml_predicted_duration_min == 30.0
    assert s_ev.scenario_adjusted_eta_min > 30.0
    assert s_ev.traffic_level == "Jam"
    assert len(s_ev.active_events) == 1

    # Reset clears elapsed time, events, and restores initial ETA
    s_reset = store.control(sim.simulation_id, SimulationControlRequest(action="reset"))
    assert s_reset is not None
    assert s_reset.status == "ready"
    assert s_reset.elapsed_sim_min == 0.0
    assert s_reset.scenario_adjusted_eta_min == 30.0
    assert len(s_reset.active_events) == 0


def test_simulation_store_ttl_expiration_and_lru_eviction():
    from datetime import datetime, timedelta, timezone

    clock = {"now": datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)}
    store = SimulationStore(ttl_sec=60, max_items=2, clock_fn=lambda: clock["now"])
    req = _sample_create_req()

    s1 = store.create(req, ml_predicted_duration_min=28.0, model_version="v-test")
    clock["now"] += timedelta(seconds=10)
    s2 = store.create(req, ml_predicted_duration_min=31.0, model_version="v-test")
    assert store.count() == 2

    # Touch s1 so s2 becomes least recently used, then insert s3 -> s2 evicted
    assert store.get(s1.simulation_id) is not None
    s3 = store.create(req, ml_predicted_duration_min=33.0, model_version="v-test")
    assert store.count() == 2
    assert store.get(s2.simulation_id) is None
    assert store.get(s1.simulation_id) is not None
    assert store.get(s3.simulation_id) is not None

    # Advance past TTL -> sessions expire safely and return None
    clock["now"] += timedelta(seconds=70)
    assert store.cleanup_expired() == 2
    assert store.count() == 0
    assert store.get(s1.simulation_id) is None


def test_route_disruption_modifies_geometry_and_preserves_ml_baseline():
    store = SimulationStore()
    req = _sample_create_req()
    # Add a 4-vertex geometry so intermediate detour perturbation triggers
    req.route_geometry = [
        [72.8300, 19.1200],
        [72.8450, 19.1200],
        [72.8600, 19.1350],
        [72.8600, 19.1500],
    ]
    sim = store.create(req, ml_predicted_duration_min=29.0, model_version="v-test")
    orig_geom = [list(pt) for pt in sim.route_geometry]

    disrupted = store.inject_event(
        sim.simulation_id,
        SimulationEventRequest(event_type="route_disruption", severity="moderate"),
    )
    assert disrupted is not None
    assert disrupted.ml_predicted_duration_min == 29.0
    assert disrupted.scenario_adjusted_eta_min > 29.0
    assert disrupted.total_distance_km > sim.total_distance_km
    assert disrupted.route_geometry != orig_geom
