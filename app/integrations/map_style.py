"""Live verification probe for configured MapLibre style JSON and vector sources."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx

from app.core.config import get_settings
from app.integrations.base import TTLCache, retry_request
from app.schemas.integrations import IntegrationStatusItem

logger = logging.getLogger("deliveriq.map_style")
_map_status_cache = TTLCache(ttl_sec=180)


def check_map_style_status(force: bool = False) -> IntegrationStatusItem:
    """Probe MAP_STYLE_URL via HTTP and validate MapLibre style structure."""
    settings = get_settings()
    style_url = (settings.map_style_url or "").strip()
    now = datetime.now(timezone.utc)

    if not style_url:
        return IntegrationStatusItem(
            name="MapLibre Vector Tiles",
            category="Map Rendering",
            status="Unavailable",
            provider="unconfigured",
            message="VITE_MAP_STYLE_URL / MAP_STYLE_URL is not configured.",
            is_live_data=False,
            last_checked=now,
        )

    cache_key = f"map:{style_url}"
    if not force:
        cached = _map_status_cache.get(cache_key)
        if cached is not None:
            return cached

    try:
        def _fetch():
            with httpx.Client(timeout=settings.external_api_timeout_sec, follow_redirects=True) as client:
                r = client.get(style_url)
                r.raise_for_status()
                return r.json()

        doc = retry_request(_fetch, retries=1)
        has_version = doc.get("version") == 8
        sources = doc.get("sources")
        layers = doc.get("layers")
        valid_struct = (
            isinstance(doc, dict)
            and has_version
            and isinstance(sources, dict)
            and len(sources) > 0
            and isinstance(layers, list)
            and len(layers) > 0
        )

        if valid_struct:
            item = IntegrationStatusItem(
                name="MapLibre Vector Tiles",
                category="Map Rendering",
                status="Connected",
                provider=f"MapLibre Style ({style_url.split('/')[2]})",
                message=f"Verified HTTP 200 style JSON (version=8, {len(sources)} source(s), {len(layers)} layers).",
                is_live_data=True,
                last_checked=now,
            )
        else:
            item = IntegrationStatusItem(
                name="MapLibre Vector Tiles",
                category="Map Rendering",
                status="Degraded",
                provider=style_url,
                message="Style endpoint responded but JSON lacks valid MapLibre v8 sources/layers.",
                is_live_data=False,
                last_checked=now,
            )
    except Exception as exc:
        logger.warning("Map style check failed for %s: %s", style_url, exc)
        item = IntegrationStatusItem(
            name="MapLibre Vector Tiles",
            category="Map Rendering",
            status="Unavailable",
            provider=style_url,
            message=f"Map style probe failed ({type(exc).__name__}); UI will fall back to raster OSM if reachable.",
            is_live_data=False,
            last_checked=now,
        )

    _map_status_cache.set(cache_key, item)
    return item
