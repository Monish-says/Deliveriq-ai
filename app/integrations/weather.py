"""Open-Meteo weather integration adapter with caching and transparent fallback."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Tuple

import httpx

from app.core.config import get_settings
from app.integrations.base import TTLCache, retry_request
from app.schemas.integrations import IntegrationStatusItem, WeatherLookupResponse

logger = logging.getLogger("deliveriq.weather")
_weather_cache = TTLCache(ttl_sec=300)


def map_wmo_code_to_condition(wmo_code: int | None, wind_kmh: float = 0.0, rain_mm: float = 0.0) -> str:
    """Map WMO meteorological code to DeliverIQ canonical weather categories."""
    if wmo_code is None:
        return "Rainy" if rain_mm >= 0.5 else "Sunny"
    if wmo_code in {95, 96, 99}:
        return "Stormy"
    if wmo_code in {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82}:
        return "Rainy"
    if wmo_code in {45, 48}:
        return "Fog"
    if wind_kmh >= 28.0:
        return "Windy"
    if wmo_code in {1, 2, 3}:
        return "Cloudy"
    return "Sunny"


def fetch_current_weather(city: str, lat: float, lon: float) -> WeatherLookupResponse:
    """Retrieve live weather from Open-Meteo or return an explicitly labeled fallback."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    cache_key = f"wx:{round(lat, 3)}:{round(lon, 3)}"
    cached = _weather_cache.get(cache_key)
    if cached is not None:
        return cached

    if not settings.open_meteo_enabled:
        return WeatherLookupResponse(
            city=city,
            lat=lat,
            lon=lon,
            weather_condition="Sunny",
            weather_code=None,
            temperature_c=28.0,
            rainfall_mm=0.0,
            precipitation_mm=0.0,
            wind_speed_kmh=10.0,
            provider="deliveriq_weather_fallback",
            is_live_data=False,
            retrieved_at=now,
            note="Open-Meteo disabled in config; returning default fallback conditions.",
        )

    url = f"{settings.open_meteo_base_url.rstrip('/')}/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,precipitation,rain,weather_code,wind_speed_10m",
        "timezone": "auto",
    }

    try:
        def _do_req():
            with httpx.Client(timeout=settings.external_api_timeout_sec) as client:
                r = client.get(url, params=params)
                r.raise_for_status()
                return r.json()

        payload = retry_request(_do_req, retries=1)
        cur = payload.get("current", {})
        temp = float(cur.get("temperature_2m", 28.0))
        rain = float(cur.get("rain", 0.0) or 0.0)
        precip = float(cur.get("precipitation", rain) or 0.0)
        wind = float(cur.get("wind_speed_10m", 10.0) or 0.0)
        wmo = int(cur["weather_code"]) if cur.get("weather_code") is not None else None
        condition = map_wmo_code_to_condition(wmo, wind_kmh=wind, rain_mm=max(rain, precip))

        resp = WeatherLookupResponse(
            city=city,
            lat=lat,
            lon=lon,
            weather_condition=condition,
            weather_code=wmo,
            temperature_c=round(temp, 1),
            rainfall_mm=round(rain, 2),
            precipitation_mm=round(precip, 2),
            wind_speed_kmh=round(wind, 1),
            provider="open-meteo",
            is_live_data=True,
            retrieved_at=now,
            note="Live current conditions retrieved from Open-Meteo API.",
        )
        _weather_cache.set(cache_key, resp)
        return resp
    except Exception as exc:
        logger.warning("Open-Meteo request failed (%s); returning fallback", exc)
        return WeatherLookupResponse(
            city=city,
            lat=lat,
            lon=lon,
            weather_condition="Cloudy",
            weather_code=None,
            temperature_c=27.5,
            rainfall_mm=0.0,
            precipitation_mm=0.0,
            wind_speed_kmh=11.0,
            provider="deliveriq_weather_fallback",
            is_live_data=False,
            retrieved_at=now,
            note=f"Open-Meteo unreachable ({type(exc).__name__}); using labeled fallback.",
        )


def check_weather_status() -> IntegrationStatusItem:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if not settings.open_meteo_enabled:
        return IntegrationStatusItem(
            name="Weather Service",
            category="External Weather API",
            status="Simulated",
            provider="deliveriq_weather_fallback",
            message="Open-Meteo integration disabled by configuration.",
            is_live_data=False,
            last_checked=now,
            requires_api_key=False,
            api_key_configured=False,
        )
    res = fetch_current_weather("Mumbai", 19.122, 72.835)
    return IntegrationStatusItem(
        name="Weather Service",
        category="External Weather API",
        status="Connected" if res.is_live_data else "Degraded",
        provider=res.provider,
        message=res.note,
        is_live_data=res.is_live_data,
        last_checked=now,
        requires_api_key=False,
        api_key_configured=True,
    )
