"""FastAPI backend endpoint, validation, and failure-mode tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.connection import DatabaseUnavailableError
from app.main import create_app
from app.ml.inference import ModelInferenceService

client = TestClient(create_app())


def test_health_and_version_endpoints():
    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert "status" in body
    assert "components" in body

    r_ver = client.get("/version")
    assert r_ver.status_code == 200
    ver = r_ver.json()
    assert ver["app_name"] == "DeliverIQ AI"
    assert "model_version" in ver
    assert "git_commit_sha" in ver


def test_predict_validation_rejects_invalid_inputs():
    bad_payload = {
        "city": "Mumbai",
        "city_zone": "Mumbai - Metropolitan",
        "distance_km": -3.0,  # invalid negative distance
        "estimated_prep_time_min": 12.0,
        "order_hour": 14,
        "order_day": 2,
        "weather_condition": "Sunny",
        "traffic_level": "InvalidTraffic",
    }
    resp = client.post("/api/v1/predict", json=bad_payload)
    assert resp.status_code == 422


def test_predict_and_explain_endpoints_with_valid_payload():
    settings = get_settings()
    if not settings.resolve_path(settings.model_artifact_path).exists():
        return  # Tested gracefully when model missing below

    payload = {
        "city": "Mumbai",
        "urbanization_category": "Metropolitan",
        "city_zone": "Mumbai - Central",
        "distance_km": 5.4,
        "estimated_prep_time_min": 12.0,
        "order_hour": 20,
        "order_day": 4,
        "weather_condition": "Cloudy",
        "temperature_c": 25.5,
        "rainfall_mm": 0.0,
        "traffic_level": "High",
        "rider_rating": 4.7,
        "active_rider_orders": 2,
        "vehicle_type": "motorcycle",
        "vehicle_condition": 1,
        "order_type": "Meal",
        "is_festival": False,
        "weather_source": "manual",
    }
    r_pred = client.post("/api/v1/predict", json=payload)
    assert r_pred.status_code == 200
    p = r_pred.json()
    assert p["predicted_delivery_time_min"] > 0
    assert p["prediction_id"].startswith("pred-")
    assert p["weather_source"] == "manual"
    assert "input_summary" in p and p["input_summary"]["weather_condition"] == "Cloudy"
    assert "feature_sources" in p and len(p["feature_sources"]) >= 25
    assert len(p["top_factors"]) > 0

    # Deterministic repeat + input sensitivity check (weather + distance + traffic change output)
    r_repeat = client.post("/api/v1/predict", json=payload)
    assert r_repeat.status_code == 200
    assert r_repeat.json()["predicted_delivery_time_min"] == p["predicted_delivery_time_min"]
    assert r_repeat.json()["prediction_id"] != p["prediction_id"]

    heavy_payload = {
        **payload,
        "distance_km": 14.5,
        "weather_condition": "Stormy",
        "temperature_c": 21.5,
        "rainfall_mm": 12.0,
        "traffic_level": "Jam",
        "active_rider_orders": 4,
        "is_festival": True,
    }
    r_heavy = client.post("/api/v1/predict", json=heavy_payload)
    assert r_heavy.status_code == 200
    assert r_heavy.json()["predicted_delivery_time_min"] > p["predicted_delivery_time_min"] + 5.0

    r_exp = client.post("/api/v1/explain", json=payload)
    assert r_exp.status_code == 200
    e = r_exp.json()
    assert len(e["contributions"]) > 10


def test_missing_model_returns_503_gracefully(monkeypatch, tmp_path):
    missing_svc = ModelInferenceService(artifact_path=tmp_path / "missing_bundle.joblib")
    monkeypatch.setattr("app.api.predict.get_inference_service", lambda: missing_svc)
    payload = {
        "city": "Mumbai",
        "city_zone": "Mumbai - Metropolitan",
        "distance_km": 4.0,
        "estimated_prep_time_min": 10.0,
        "order_hour": 13,
        "order_day": 1,
    }
    resp = client.post("/api/v1/predict", json=payload)
    assert resp.status_code == 503


def test_database_failure_returns_503_on_analytics(monkeypatch):
    def _raise_db(*args, **kwargs):
        raise DatabaseUnavailableError("Simulated DB outage")

    monkeypatch.setattr("app.database.repository.AnalyticsRepository.get_overview", _raise_db)
    resp = client.get("/api/v1/analytics/overview")
    assert resp.status_code == 503


def test_external_api_failures_degrade_gracefully(monkeypatch):
    def _fail_http(*args, **kwargs):
        raise RuntimeError("Simulated upstream timeout")

    monkeypatch.setattr("app.integrations.weather.retry_request", _fail_http)
    monkeypatch.setattr("app.integrations.routing.retry_request", _fail_http)

    r_wx = client.get("/api/v1/weather?city=Mumbai&lat=19.12&lon=72.83")
    assert r_wx.status_code == 200
    wx = r_wx.json()
    assert wx["is_live_data"] is False
    assert "fallback" in wx["provider"]

    r_rt = client.post(
        "/api/v1/routes",
        json={"origin_lat": 19.12, "origin_lon": 72.83, "dest_lat": 19.16, "dest_lon": 72.87},
    )
    assert r_rt.status_code == 200
    rt = r_rt.json()
    assert rt["is_fallback_geometry"] is True
    assert len(rt["geometry"]) > 2
    assert rt["road_distance_km"] > rt["straight_line_distance_km"]


def test_delay_recommendations_thresholds_normal_vs_bottlenecks():
    from app.database.repository import AnalyticsRepository

    thresholds = {
        "min_zone_delay_pct": 25.0,
        "min_traffic_delay_pct": 30.0,
        "min_workload_gap_min": 3.0,
        "min_peak_gap_min": 2.0,
        "min_prep_time_min": 16.0,
    }

    # 1. Normal healthy operating scenario -> ZERO alerts returned
    normal_recs = AnalyticsRepository._build_delay_recommendations(
        top_delay_zones=[{"city": "Pune", "city_zone": "Pune - Central", "count": 200, "avg_delivery_min": 24.0, "delay_pct": 12.0}],
        by_traffic=[
            {"label": "Low", "count": 150, "avg_delivery_min": 21.0, "delay_pct": 8.0},
            {"label": "Medium", "count": 150, "avg_delivery_min": 24.0, "delay_pct": 14.0},
        ],
        by_workload=[
            {"active_orders": 1, "count": 200, "avg_delivery_min": 23.0, "delay_pct": 10.0},
            {"active_orders": 3, "count": 25, "avg_delivery_min": 24.5, "delay_pct": 15.0},
        ],
        by_peak=[
            {"is_peak_hour": False, "label": "Off-Peak", "count": 150, "avg_delivery_min": 23.0, "delay_pct": 11.0},
            {"is_peak_hour": True, "label": "Peak", "count": 150, "avg_delivery_min": 24.0, "delay_pct": 13.0},
        ],
        slow_restaurants=[{"restaurant_id": "R1", "city": "Pune", "city_zone": "Pune - Central", "order_count": 50, "avg_est_prep_min": 11.0, "avg_actual_prep_min": 12.0, "avg_delivery_min": 24.0}],
        overall_delay_rate_pct=12.0,
        overall_avg_min=23.5,
        total_orders=300,
        period_label="2022-09-01..2022-09-30",
        thresholds=thresholds,
    )
    assert normal_recs == []

    # 2. High delays across zone, traffic, workload, reversed peak rows, & slow prep -> 5 evidence-backed alerts
    bottleneck_recs = AnalyticsRepository._build_delay_recommendations(
        top_delay_zones=[{"city": "Mumbai", "city_zone": "Mumbai - Central", "count": 500, "avg_delivery_min": 36.2, "delay_pct": 52.0}],
        by_traffic=[
            {"label": "Low", "count": 100, "avg_delivery_min": 20.0, "delay_pct": 10.0},
            {"label": "Jam", "count": 200, "avg_delivery_min": 42.0, "delay_pct": 68.0},
        ],
        by_workload=[
            {"active_orders": 1, "count": 200, "avg_delivery_min": 25.0, "delay_pct": 15.0},
            {"active_orders": 4, "count": 60, "avg_delivery_min": 36.5, "delay_pct": 55.0},
        ],
        # Reverse order intentionally (Off-peak FIRST, Peak SECOND) to prove explicit is_peak_hour lookup
        by_peak=[
            {"is_peak_hour": False, "label": "Off-Peak Hours", "count": 250, "avg_delivery_min": 26.0, "delay_pct": 18.0},
            {"is_peak_hour": True, "label": "Peak Hours", "count": 250, "avg_delivery_min": 33.4, "delay_pct": 44.0},
        ],
        slow_restaurants=[{"restaurant_id": "MUM-RES9", "city": "Mumbai", "city_zone": "Mumbai - Central", "order_count": 40, "avg_est_prep_min": 18.5, "avg_actual_prep_min": 21.0, "avg_delivery_min": 38.0}],
        overall_delay_rate_pct=38.0,
        overall_avg_min=31.0,
        total_orders=500,
        period_label="2022-10-01..2022-10-31",
        thresholds=thresholds,
    )
    rec_ids = {r.id for r in bottleneck_recs}
    assert {"rec-zone-capacity", "rec-traffic-congestion", "rec-batching-cap", "rec-peak-prep", "rec-rest-prep"} == rec_ids
    for rec in bottleneck_recs:
        assert rec.comparison_baseline is not None
        assert rec.relevant_period == "2022-10-01..2022-10-31"
        assert rec.source_query.startswith("PostgreSQL")


def test_delay_filters_zones_and_riders_forwarding(monkeypatch):
    from app.database.repository import AnalyticsRepository

    captured = {}

    def _fake_delays(self, city=None, city_zone=None, start_date=None, end_date=None):
        captured["delays"] = (city, city_zone, start_date, end_date)
        return {
            "delay_threshold_min": 35.0,
            "overall_delay_rate_pct": 11.2,
            "total_orders_analyzed": 100,
            "applied_filters": {"city": city, "city_zone": city_zone, "start_date": start_date, "end_date": end_date},
            "status_note": "No delay bottlenecks exceeded threshold.",
            "by_traffic": [],
            "by_weather": [],
            "by_peak_hour": [],
            "by_workload": [],
            "slow_restaurants": [],
            "recommendations": [],
        }

    def _fake_zones(self, city=None, city_zone=None, start_date=None, end_date=None):
        captured["zones"] = (city, city_zone, start_date, end_date)
        return {"zones": [{"city": city or "Mumbai", "city_zone": city_zone or "Mumbai - Central"}], "cities": []}

    def _fake_riders(self, city=None, city_zone=None, start_date=None, end_date=None):
        captured["riders"] = (city, city_zone, start_date, end_date)
        return {"by_active_orders": [], "by_rating_band": [], "by_vehicle_type": [], "top_and_strained_riders": []}

    monkeypatch.setattr(AnalyticsRepository, "get_delays", _fake_delays)
    monkeypatch.setattr(AnalyticsRepository, "get_zones", _fake_zones)
    monkeypatch.setattr(AnalyticsRepository, "get_riders", _fake_riders)

    qs = "city=Kanpur&city_zone=Kanpur+-+Central&start_date=2022-10-01&end_date=2022-10-15"
    assert client.get(f"/api/v1/analytics/delays?{qs}").status_code == 200
    assert client.get(f"/api/v1/analytics/zones?{qs}").status_code == 200
    assert client.get(f"/api/v1/analytics/riders?{qs}").status_code == 200
    expected = ("Kanpur", "Kanpur - Central", "2022-10-01", "2022-10-15")
    assert captured == {"delays": expected, "zones": expected, "riders": expected}



def test_build_where_clause_preserves_placeholders_with_alias():
    from app.database.repository import AnalyticsRepository

    where_sql, params = AnalyticsRepository._build_where_clause(
        city="Kanpur",
        city_zone="Kanpur - Central",
        start_date="2022-10-01",
        end_date="2022-10-31",
        alias="o",
    )

    assert "o.city_zone = %(city_zone)s" in where_sql
    assert "%(o.city_zone)s" not in where_sql

    assert params == {
        "city": "Kanpur",
        "city_zone": "Kanpur - Central",
        "start_date": "2022-10-01",
        "end_date": "2022-10-31",
    }

    # Verify live DB filtering without assuming specific records exist.
    r_z = client.get(
        "/api/v1/analytics/zones?city=Kanpur&city_zone=Kanpur+-+Central"
    )

    if r_z.status_code == 200:
        z_rows = r_z.json()["zones"]
        assert isinstance(z_rows, list)

        for row in z_rows:
            assert row["city_zone"] == "Kanpur - Central"
            assert row["total_orders"] > 0

        r_r = client.get(
            "/api/v1/analytics/riders?city=Kanpur&city_zone=Kanpur+-+Central"
        )

        assert r_r.status_code == 200

        riders_list = r_r.json()["top_and_strained_riders"]

        if riders_list:
            assert "completed_orders" in riders_list[0]
            assert "avg_workload" in riders_list[0]


def test_map_style_probe_and_git_sha_env_fallback(monkeypatch):
    from app.core.version import get_git_commit_sha
    from app.integrations.map_style import check_map_style_status

    # Map style healthy MapLibre v8 JSON -> Connected
    monkeypatch.setattr(
        "app.integrations.map_style.retry_request",
        lambda fn, retries=1: {"version": 8, "sources": {"openmaptiles": {}}, "layers": [{"id": "bg"}]},
    )
    ok_item = check_map_style_status(force=True)
    assert ok_item.status == "Connected" and ok_item.is_live_data is True

    # Invalid style doc -> Degraded
    monkeypatch.setattr("app.integrations.map_style.retry_request", lambda fn, retries=1: {"version": 7})
    deg_item = check_map_style_status(force=True)
    assert deg_item.status == "Degraded" and deg_item.is_live_data is False

    # Network failure -> Unavailable
    def _boom(*args, **kwargs):
        raise RuntimeError("Style host down")

    monkeypatch.setattr("app.integrations.map_style.retry_request", _boom)
    fail_item = check_map_style_status(force=True)
    assert fail_item.status == "Unavailable" and fail_item.is_live_data is False

    # Git SHA env fallback (GIT_COMMIT_SHA and Render RENDER_GIT_COMMIT)
    get_git_commit_sha.cache_clear()
    monkeypatch.setenv("GIT_COMMIT_SHA", "deadbeef12345678")
    assert get_git_commit_sha() == "deadbeef1234"
    monkeypatch.delenv("GIT_COMMIT_SHA", raising=False)
    get_git_commit_sha.cache_clear()
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abcdef1234567890")
    assert get_git_commit_sha() == "abcdef123456"
    get_git_commit_sha.cache_clear()


def test_simulation_endpoints_lifecycle_and_sse_stream():
    settings = get_settings()
    if not settings.resolve_path(settings.model_artifact_path).exists():
        return

    payload = {
        "scenario_name": "API SSE Test",
        "city": "Mumbai",
        "city_zone": "Mumbai - Central",
        "restaurant_name": "Rest A",
        "customer_name": "Cust B",
        "origin_lat": 19.12,
        "origin_lon": 72.83,
        "dest_lat": 19.15,
        "dest_lon": 72.86,
        "route_geometry": [[72.83, 19.12], [72.845, 19.12], [72.86, 19.135], [72.86, 19.15]],
        "road_distance_km": 5.2,
        "playback_speed": 2.0,
        "simulation_seed": 42,
        "prediction_input": {
            "city": "Mumbai",
            "urbanization_category": "Metropolitan",
            "city_zone": "Mumbai - Central",
            "distance_km": 5.2,
            "estimated_prep_time_min": 12.0,
            "order_hour": 19,
            "order_day": 4,
            "weather_condition": "Sunny",
            "temperature_c": 29.0,
            "rainfall_mm": 0.0,
            "traffic_level": "Medium",
        },
    }
    res_create = client.post("/api/v1/simulations", json=payload)
    assert res_create.status_code == 201
    sim_id = res_create.json()["simulation_id"]

    res_ctrl = client.post(f"/api/v1/simulations/{sim_id}/control", json={"action": "set_speed", "playback_speed": 20.0})
    assert res_ctrl.status_code == 200
    assert res_ctrl.json()["playback_speed"] == 20.0

    # Advance 60s at 20x speed (= 60 sim minutes > predicted duration) -> completed so SSE stream exits cleanly
    res_step = client.post(f"/api/v1/simulations/{sim_id}/control", json={"action": "step", "delta_real_seconds": 60.0})
    assert res_step.status_code == 200
    assert res_step.json()["status"] == "completed"

    with client.stream("GET", f"/api/v1/simulations/{sim_id}/stream") as sse_resp:
        assert sse_resp.status_code == 200
        first_chunk = next(sse_resp.iter_lines())
        assert first_chunk.startswith("data: ")


def test_single_origin_spa_serving_preserves_api_404s():
    from app.core.config import PROJECT_ROOT

    dist_index = PROJECT_ROOT / "frontend" / "dist" / "index.html"
    if not dist_index.is_file():
        return
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert "text/html" in r_root.headers.get("content-type", "")
    assert "DeliverIQ AI" in r_root.text

    r_missing_api = client.get("/api/v1/nonexistent_endpoint")
    assert r_missing_api.status_code == 404
    assert "application/json" in r_missing_api.headers.get("content-type", "")
