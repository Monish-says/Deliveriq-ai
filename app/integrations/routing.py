"""Road routing adapter supporting OpenRouteService, OSRM, and transparent fallback."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import List

import httpx

from app.core.config import get_settings
from app.integrations.base import TTLCache, retry_request
from app.schemas.integrations import IntegrationStatusItem, RouteRequest, RouteResponse

logger = logging.getLogger("deliveriq.routing")
_route_cache = TTLCache(ttl_sec=600)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, max(0.0, a))))


def _polyline_distance_km(coords: List[List[float]]) -> float:
    total = 0.0
    for i in range(len(coords) - 1):
        lon1, lat1 = coords[i][0], coords[i][1]
        lon2, lat2 = coords[i + 1][0], coords[i + 1][1]
        total += haversine_km(lat1, lon1, lat2, lon2)
    return total


def _build_fallback_street_grid_route(req: RouteRequest) -> RouteResponse:
    """Create a clearly labeled multi-segment urban grid detour fallback (NOT straight-line)."""
    straight = haversine_km(req.origin_lat, req.origin_lon, req.dest_lat, req.dest_lon)
    # Build 12 intermediate arterial turns mimicking an urban street grid rather than a single line
    steps = 12
    coords: List[List[float]] = []
    d_lat = req.dest_lat - req.origin_lat
    d_lon = req.dest_lon - req.origin_lon
    for i in range(steps + 1):
        t = i / steps
        # Alternate slightly along latitude vs longitude axes to emulate street blocks
        wobble = math.sin(t * math.pi * 3.0) * 0.0022 * min(1.0, straight / 4.0)
        lat = req.origin_lat + d_lat * t + wobble
        lon = req.origin_lon + d_lon * t - wobble * 0.85
        coords.append([round(lon, 6), round(lat, 6)])
    coords[0] = [round(req.origin_lon, 6), round(req.origin_lat, 6)]
    coords[-1] = [round(req.dest_lon, 6), round(req.dest_lat, 6)]

    approx_road_km = max(straight * 1.28, _polyline_distance_km(coords))
    approx_dur_min = max(4.0, (approx_road_km / 24.0) * 60.0)
    return RouteResponse(
        geometry=coords,
        road_distance_km=round(approx_road_km, 3),
        straight_line_distance_km=round(straight, 3),
        estimated_route_duration_min=round(approx_dur_min, 2),
        profile=req.profile,
        provider="deliveriq_grid_fallback",
        is_fallback_geometry=True,
        note="Routing provider unavailable; displaying clearly labeled fallback street-grid approximation.",
        retrieved_at=datetime.now(timezone.utc),
    )


def calculate_route(req: RouteRequest) -> RouteResponse:
    """Calculate road route geometry and distance via ORS or OSRM with fallback."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    straight = haversine_km(req.origin_lat, req.origin_lon, req.dest_lat, req.dest_lon)
    cache_key = (
        f"rt:{round(req.origin_lat,4)}:{round(req.origin_lon,4)}:"
        f"{round(req.dest_lat,4)}:{round(req.dest_lon,4)}:{req.profile}"
    )
    cached = _route_cache.get(cache_key)
    if cached is not None:
        return cached

    provider_pref = settings.routing_provider.lower()
    ors_key = settings.openrouteservice_api_key.strip()

    # 1. OpenRouteService if configured and preferred/auto
    if ors_key and provider_pref in {"auto", "ors"}:
        try:
            url = f"{settings.openrouteservice_base_url.rstrip('/')}/v2/directions/{req.profile}/geojson"
            body = {"coordinates": [[req.origin_lon, req.origin_lat], [req.dest_lon, req.dest_lat]]}
            headers = {"Authorization": ors_key, "Content-Type": "application/json"}

            def _req_ors():
                with httpx.Client(timeout=settings.external_api_timeout_sec) as client:
                    r = client.post(url, json=body, headers=headers)
                    r.raise_for_status()
                    return r.json()

            data = retry_request(_req_ors, retries=1)
            feat = data["features"][0]
            coords = feat["geometry"]["coordinates"]
            summary = feat["properties"]["summary"]
            resp = RouteResponse(
                geometry=coords,
                road_distance_km=round(float(summary["distance"]) / 1000.0, 3),
                straight_line_distance_km=round(straight, 3),
                estimated_route_duration_min=round(float(summary["duration"]) / 60.0, 2),
                profile=req.profile,
                provider="openrouteservice",
                is_fallback_geometry=False,
                note="Real road network route retrieved via OpenRouteService.",
                retrieved_at=now,
            )
            _route_cache.set(cache_key, resp)
            return resp
        except Exception as exc:
            logger.warning("OpenRouteService routing failed (%s), falling back to OSRM/fallback", exc)

    # 2. Configurable OSRM endpoint
    if provider_pref in {"auto", "osrm"} and settings.osrm_base_url.strip():
        try:
            base = settings.osrm_base_url.rstrip("/")
            url = f"{base}/route/v1/driving/{req.origin_lon},{req.origin_lat};{req.dest_lon},{req.dest_lat}"
            params = {"overview": "full", "geometries": "geojson"}

            def _req_osrm():
                with httpx.Client(timeout=settings.external_api_timeout_sec) as client:
                    r = client.get(url, params=params)
                    r.raise_for_status()
                    return r.json()

            data = retry_request(_req_osrm, retries=1)
            if data.get("code") == "Ok" and data.get("routes"):
                route = data["routes"][0]
                coords = route["geometry"]["coordinates"]
                resp = RouteResponse(
                    geometry=coords,
                    road_distance_km=round(float(route["distance"]) / 1000.0, 3),
                    straight_line_distance_km=round(straight, 3),
                    estimated_route_duration_min=round(float(route["duration"]) / 60.0, 2),
                    profile="driving",
                    provider="osrm",
                    is_fallback_geometry=False,
                    note="Real road network route retrieved via configured OSRM endpoint.",
                    retrieved_at=now,
                )
                _route_cache.set(cache_key, resp)
                return resp
        except Exception as exc:
            logger.warning("OSRM routing failed (%s); returning fallback geometry", exc)

    return _build_fallback_street_grid_route(req)


def check_routing_status() -> IntegrationStatusItem:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    probe = calculate_route(
        RouteRequest(
            origin_lat=19.1220,
            origin_lon=72.8347,
            dest_lat=19.0760,
            dest_lon=72.8777,
        )
    )
    if not probe.is_fallback_geometry:
        return IntegrationStatusItem(
            name="Road Routing Engine",
            category="Routing API",
            status="Connected",
            provider=probe.provider,
            message=probe.note,
            is_live_data=True,
            last_checked=now,
            requires_api_key=bool(settings.openrouteservice_api_key.strip()),
            api_key_configured=bool(settings.openrouteservice_api_key.strip()),
        )
    return IntegrationStatusItem(
        name="Road Routing Engine",
        category="Routing API",
        status="Degraded",
        provider=probe.provider,
        message=probe.note,
        is_live_data=False,
        last_checked=now,
        requires_api_key=False,
        api_key_configured=bool(settings.openrouteservice_api_key.strip()),
    )
