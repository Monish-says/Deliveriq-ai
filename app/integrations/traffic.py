"""Optional TomTom Orbis Traffic Flow integration with explicit scenario fallback."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

from app.core.config import get_settings
from app.integrations.base import TTLCache, retry_request
from app.schemas.integrations import IntegrationStatusItem, TrafficLookupResponse

logger = logging.getLogger("deliveriq.traffic")
_traffic_cache = TTLCache(ttl_sec=180)


def classify_congestion_ratio(current_speed: float, free_flow_speed: float) -> tuple[str, float]:
    """Convert road speed ratio to DeliverIQ traffic_level and relative congestion."""
    if free_flow_speed <= 0:
        return "Medium", 0.35
    ratio = max(0.0, min(1.0, current_speed / free_flow_speed))
    congestion = round(1.0 - ratio, 3)
    if ratio >= 0.85:
        level = "Low"
    elif ratio >= 0.62:
        level = "Medium"
    elif ratio >= 0.38:
        level = "High"
    else:
        level = "Jam"
    return level, congestion


def fetch_traffic_flow(lat: float, lon: float, fallback_level: str = "Medium") -> TrafficLookupResponse:
    """Query TomTom Traffic Flow when API key is configured; otherwise return labeled scenario state."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    api_key = settings.tomtom_api_key.strip()

    if not api_key:
        return TrafficLookupResponse(
            lat=lat,
            lon=lon,
            traffic_level=fallback_level,
            current_speed_kmh=None,
            free_flow_speed_kmh=None,
            relative_congestion=None,
            road_segment=None,
            provider="scenario_fallback",
            is_live_data=False,
            retrieved_at=now,
            note="TomTom API key not configured; using explicitly labeled scenario traffic level (NOT live telemetry).",
        )

    cache_key = f"tf:{round(lat, 3)}:{round(lon, 3)}"
    cached = _traffic_cache.get(cache_key)
    if cached is not None:
        return cached

    url = f"{settings.tomtom_base_url.rstrip('/')}/traffic/services/4/flowSegmentData/absolute/10/json"
    params = {"point": f"{lat},{lon}", "unit": "KMPH", "key": api_key}

    try:
        def _do_req():
            with httpx.Client(timeout=settings.external_api_timeout_sec) as client:
                r = client.get(url, params=params)
                r.raise_for_status()
                return r.json()

        data = retry_request(_do_req, retries=1)
        seg = data.get("flowSegmentData", {})
        cur_spd = float(seg.get("currentSpeed", 25.0))
        ff_spd = float(seg.get("freeFlowSpeed", 35.0))
        level, congestion = classify_congestion_ratio(cur_spd, ff_spd)

        resp = TrafficLookupResponse(
            lat=lat,
            lon=lon,
            traffic_level=level,
            current_speed_kmh=round(cur_spd, 1),
            free_flow_speed_kmh=round(ff_spd, 1),
            relative_congestion=congestion,
            road_segment=seg.get("frc"),
            provider="tomtom-orbis-traffic",
            is_live_data=True,
            retrieved_at=now,
            note="Live road-segment traffic retrieved via TomTom Traffic Flow API.",
        )
        _traffic_cache.set(cache_key, resp)
        return resp
    except Exception as exc:
        logger.warning("TomTom Traffic request failed (%s); falling back to scenario level", exc)
        return TrafficLookupResponse(
            lat=lat,
            lon=lon,
            traffic_level=fallback_level,
            current_speed_kmh=None,
            free_flow_speed_kmh=None,
            relative_congestion=None,
            road_segment=None,
            provider="scenario_fallback",
            is_live_data=False,
            retrieved_at=now,
            note=f"TomTom API unreachable ({type(exc).__name__}); using scenario traffic fallback.",
        )


def check_traffic_status() -> IntegrationStatusItem:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    has_key = bool(settings.tomtom_api_key.strip())
    if not has_key:
        return IntegrationStatusItem(
            name="Traffic Telemetry",
            category="Traffic API",
            status="Simulated",
            provider="scenario_fallback",
            message="Optional TOMTOM_API_KEY not configured; scenario traffic mode active.",
            is_live_data=False,
            last_checked=now,
            requires_api_key=True,
            api_key_configured=False,
        )
    res = fetch_traffic_flow(19.122, 72.835)
    return IntegrationStatusItem(
        name="Traffic Telemetry",
        category="Traffic API",
        status="Connected" if res.is_live_data else "Degraded",
        provider=res.provider,
        message=res.note,
        is_live_data=res.is_live_data,
        last_checked=now,
        requires_api_key=True,
        api_key_configured=True,
    )
