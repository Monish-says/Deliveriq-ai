"""Canonical city, urbanization-tier, and spatial delivery-zone normalization.

Separates source location labels into distinct schema attributes:
- raw_city_name: original source city/prefix/tier label preserved verbatim
- canonical_city_name: normalized city entity (e.g. 'Kanpur', 'Mumbai')
- urbanization_category: 'Metropolitan' | 'Urban' | 'Semi-Urban' (never treated as spatial zone)
- city_zone: deterministic spatial sector around city centroid ('Central', 'North-East', 'North-West', 'South-East', 'South-West')
- latitude / longitude: exact coordinates preserved without fabrication
- location_precision: 'observed_gps' (public Zomato) vs 'simulated_city_centroid_offset' (synthetic)
"""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd

# 22 canonical cities grounded in median Zomato restaurant coordinates
CANONICAL_CITY_CENTROIDS: Dict[str, Tuple[float, float]] = {
    "Agra": (27.161661, 78.042990),
    "Aurangabad": (19.875908, 75.346017),
    "Bengaluru": (12.970221, 77.640489),
    "Bhopal": (23.232357, 77.429845),
    "Chennai": (13.029780, 80.242439),
    "Coimbatore": (11.010375, 76.976494),
    "Dehradun": (30.342509, 78.061187),
    "Goa": (15.544419, 73.766668),
    "Hyderabad": (17.431477, 78.400350),
    "Indore": (22.745049, 75.887648),
    "Jaipur": (26.905190, 75.794592),
    "Kanpur": (26.476368, 80.320708),
    "Kochi": (9.987090, 76.296783),
    "Kolkata": (22.539064, 88.365507),
    "Ludhiana": (30.893244, 75.821817),
    "Mumbai": (19.121999, 72.834715),
    "Mysuru": (12.323194, 76.627961),
    "Prayagraj": (25.451646, 81.834841),
    "Pune": (18.546258, 73.842527),
    "Ranchi": (23.359194, 85.325447),
    "Surat": (21.171060, 72.789292),
    "Vadodara": (22.310526, 73.167788),
}

CITY_ALIAS_MAP: Dict[str, str] = {
    "AGR": "Agra",
    "ALH": "Prayagraj",
    "ALLAHABAD": "Prayagraj",
    "AURG": "Aurangabad",
    "BANG": "Bengaluru",
    "BANGALORE": "Bengaluru",
    "BHP": "Bhopal",
    "CHEN": "Chennai",
    "COIMB": "Coimbatore",
    "DEH": "Dehradun",
    "GOA": "Goa",
    "HYD": "Hyderabad",
    "INDO": "Indore",
    "JAP": "Jaipur",
    "KNP": "Kanpur",
    "KOC": "Kochi",
    "KOL": "Kolkata",
    "LUDH": "Ludhiana",
    "MUM": "Mumbai",
    "MYS": "Mysuru",
    "MYSORE": "Mysuru",
    "PUNE": "Pune",
    "RANCHI": "Ranchi",
    "SUR": "Surat",
    "VAD": "Vadodara",
}

URBANIZATION_TYPO_MAP: Dict[str, str] = {
    "metropolitian": "Metropolitan",
    "metropolitan": "Metropolitan",
    "urban": "Urban",
    "semi-urban": "Semi-Urban",
    "semi urban": "Semi-Urban",
}

CENTRAL_BOX_DEG = 0.015  # ~1.7 km radius core box around city centroid


def normalize_urbanization_category(raw_value: str | None) -> str:
    """Normalize Zomato/synthetic urbanization tier without conflating with city_zone."""
    if raw_value is None:
        return "Metropolitan"
    cleaned = str(raw_value).strip().lower()
    return URBANIZATION_TYPO_MAP.get(cleaned, str(raw_value).strip().title() or "Metropolitan")


def resolve_canonical_city(raw_city_or_code: str | None) -> str:
    """Resolve raw source city code or label into canonical city name."""
    if not raw_city_or_code:
        return "Other"
    s = str(raw_city_or_code).strip()
    upper = s.upper()
    if upper in CITY_ALIAS_MAP:
        return CITY_ALIAS_MAP[upper]
    for canon in CANONICAL_CITY_CENTROIDS:
        if canon.lower() == s.lower():
            return canon
    return s


def assign_spatial_zone_sector(canonical_city: str, lat: float, lon: float) -> str:
    """Classify (lat, lon) deterministically into a non-overlapping spatial city sector."""
    centroid = CANONICAL_CITY_CENTROIDS.get(canonical_city)
    if centroid is None or not np.isfinite(lat) or not np.isfinite(lon):
        return f"{canonical_city} - Central"
    c_lat, c_lon = centroid
    if abs(lat - c_lat) <= CENTRAL_BOX_DEG and abs(lon - c_lon) <= CENTRAL_BOX_DEG:
        return f"{canonical_city} - Central"
    ns = "North" if lat >= c_lat else "South"
    ew = "East" if lon >= c_lon else "West"
    return f"{canonical_city} - {ns}-{ew}"


def assign_spatial_zones_vectorized(
    canonical_cities: pd.Series,
    lats: pd.Series,
    lons: pd.Series,
) -> pd.Series:
    """Vectorized spatial city_zone assignment matching assign_spatial_zone_sector."""
    c_arr = canonical_cities.astype(str).to_numpy()
    lat_arr = pd.to_numeric(lats, errors="coerce").to_numpy(dtype=np.float64)
    lon_arr = pd.to_numeric(lons, errors="coerce").to_numpy(dtype=np.float64)
    out = np.empty(len(c_arr), dtype=object)

    for city_name, (c_lat, c_lon) in CANONICAL_CITY_CENTROIDS.items():
        mask = c_arr == city_name
        if not mask.any():
            continue
        la = lat_arr[mask]
        lo = lon_arr[mask]
        is_central = (np.abs(la - c_lat) <= CENTRAL_BOX_DEG) & (np.abs(lo - c_lon) <= CENTRAL_BOX_DEG)
        ns = np.where(la >= c_lat, "North", "South")
        ew = np.where(lo >= c_lon, "East", "West")
        sector = np.where(is_central, "Central", np.char.add(np.char.add(ns, "-"), ew))
        out[mask] = np.array([f"{city_name} - {s}" for s in sector], dtype=object)

    remaining = pd.Series(out, index=canonical_cities.index).isna()
    if remaining.any():
        out[remaining.to_numpy()] = [
            f"{c} - Central" for c in c_arr[remaining.to_numpy()]
        ]
    return pd.Series(out, index=canonical_cities.index)
