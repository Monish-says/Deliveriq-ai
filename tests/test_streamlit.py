"""Smoke tests for Streamlit Cloud entrypoint and PostgreSQL fallback snapshot."""

from __future__ import annotations

import streamlit_app as sa


def test_streamlit_snapshot_and_weather_presets():
    assert sa.WEATHER_PRESETS["Sunny"]["rainfall_mm"] == 0.0
    assert sa.WEATHER_PRESETS["Rainy"]["rainfall_mm"] > 0.0

    snap = sa.get_snapshot()
    assert snap.get("total_orders") == 500000
    assert len(snap.get("delays_by_city", {})) == 22

    opts = sa.get_options_catalog(False)
    assert len(opts["cities"]) == 22
    assert "Kanpur - Central" in opts["city_zones"]["Kanpur"]

    d_knp, used_live = sa.load_delays_data(False, city="Kanpur")
    assert used_live is False
    assert d_knp["total_orders_analyzed"] == 13797
    assert len(d_knp["recommendations"]) >= 1

    z_knp = sa.load_zones_data(False, city="Kanpur", city_zone="Kanpur - Central")
    assert len(z_knp["zones"]) == 1
    assert z_knp["zones"][0]["total_orders"] == 2304


def test_streamlit_cloud_no_db_fallback_fast_and_complete(monkeypatch):
    import time
    from app.database.connection import DatabaseManager

    unreachable = DatabaseManager("postgresql://invalid:invalid@127.0.0.1:5999/none")
    t0 = time.perf_counter()
    ok, msg = unreachable.health_check()
    elapsed = time.perf_counter() - t0
    assert ok is False
    assert elapsed < 2.5
    assert msg

    monkeypatch.setattr(sa, "get_db_manager", lambda: unreachable)
    sa.check_db_live.clear()
    live_ok, _ = sa.check_db_live()
    assert live_ok is False
    assert sa.load_overview_data(False).get("total_orders") == 500000
    assert len(sa.load_festivals_data(False).get("normal_vs_festival", [])) >= 1
    assert len(sa.load_riders_data(False).get("by_active_orders", [])) >= 1
    assert len(sa.load_riders_data(False).get("top_and_strained_riders", [])) >= 1
    assert sa.load_data_intel(False).get("total_orders") == 500000
    sa.check_db_live.clear()
