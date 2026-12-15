"""DeliverIQ AI — Streamlit Cloud Deployment Entrypoint.

Serves the complete DeliverIQ AI platform for Streamlit Community Cloud or local Streamlit execution,
using the exact production CatBoost inference engine, TreeSHAP explainer, Open-Meteo/OSRM integrations,
and route simulation engine. Connects automatically to live PostgreSQL when DATABASE_URL is configured
(via st.secrets or .env), and falls back cleanly to the verified 500k PostgreSQL analytics snapshot
(data/metadata/pg_analytics_snapshot.json) when no external PostgreSQL database is attached.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pydeck as pdk
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Inject Streamlit Cloud secrets into environment before loading Settings
try:
    for _secret_key in (
        "DATABASE_URL",
        "OPENROUTESERVICE_API_KEY",
        "TOMTOM_API_KEY",
        "GIT_COMMIT_SHA",
        "MAP_STYLE_URL",
    ):
        if _secret_key in st.secrets and not os.getenv(_secret_key):
            os.environ[_secret_key] = str(st.secrets[_secret_key])
except Exception:
    pass

from app.api.predict import _build_demo_locations
from app.core.config import get_settings
from app.core.version import get_git_commit_sha
from app.database.connection import DatabaseUnavailableError, get_db_manager
from app.database.repository import AnalyticsRepository
from app.integrations.map_style import check_map_style_status
from app.integrations.routing import calculate_route, check_routing_status
from app.integrations.traffic import check_traffic_status, fetch_traffic_flow
from app.integrations.weather import check_weather_status, fetch_current_weather
from app.ml.inference import ModelInferenceService, ModelUnavailableError
from app.schemas.integrations import RouteRequest
from app.schemas.prediction import (
    PredictionRequest,
    VALID_ORDER_TYPE,
    VALID_TRAFFIC,
    VALID_URBANIZATION,
    VALID_VEHICLE,
    VALID_WEATHER,
)
from app.schemas.simulation import (
    SimulationControlRequest,
    SimulationCreateRequest,
    SimulationEventRequest,
)
from app.simulation.engine import SimulationStore

WEATHER_PRESETS: Dict[str, Dict[str, float]] = {
    "Sunny": {"temperature_c": 29.0, "rainfall_mm": 0.0},
    "Cloudy": {"temperature_c": 25.5, "rainfall_mm": 0.0},
    "Windy": {"temperature_c": 24.0, "rainfall_mm": 0.0},
    "Fog": {"temperature_c": 19.5, "rainfall_mm": 0.0},
    "Sandstorms": {"temperature_c": 34.0, "rainfall_mm": 0.0},
    "Rainy": {"temperature_c": 23.0, "rainfall_mm": 4.5},
    "Stormy": {"temperature_c": 21.5, "rainfall_mm": 12.0},
}

BRAND_SVG = """
<svg width="34" height="34" viewBox="0 0 36 36" fill="none" xmlns="http://www.w3.org/2000/svg">
  <rect width="36" height="36" rx="9" fill="#0F172A"/>
  <path d="M9 24L15 12L21 19L27 10" stroke="#38BDF8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="9" cy="24" r="2.5" fill="#F8FAFC"/>
  <circle cx="27" cy="10" r="2.5" fill="#10B981"/>
</svg>
"""

st.set_page_config(
    page_title="DeliverIQ AI — Delivery Prediction & Logistics Intelligence",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner="Loading CatBoost classical ML bundle...")
def load_inference_service() -> ModelInferenceService:
    svc = ModelInferenceService()
    svc.load()
    return svc


@st.cache_data(ttl=120, show_spinner=False)
def load_json_file(rel_path: str) -> Dict[str, Any]:
    path = PROJECT_ROOT / rel_path
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl=120, show_spinner=False)
def check_db_live() -> tuple[bool, str]:
    try:
        return get_db_manager().health_check()
    except Exception as exc:
        return False, str(exc)


@st.cache_data(ttl=120, show_spinner=False)
def get_snapshot() -> Dict[str, Any]:
    return load_json_file("data/metadata/pg_analytics_snapshot.json")


def get_options_catalog(db_live: bool) -> Dict[str, Any]:
    snap = get_snapshot()
    raw = snap.get("options", {})
    if db_live:
        try:
            raw = AnalyticsRepository().get_dynamic_options()
        except Exception:
            pass

    city_zones: Dict[str, List[str]] = {}
    zone_baselines: Dict[str, float] = {}
    demo_locations: Dict[str, List[Dict[str, Any]]] = {}

    for row in raw.get("zone_rows", []):
        c = row["city"]
        z = row["city_zone"]
        city_zones.setdefault(c, []).append(z)
        zone_baselines[z] = float(row["avg_delivery_min"])
        if c not in demo_locations:
            demo_locations[c] = [
                loc.model_dump()
                for loc in _build_demo_locations(c, float(row["center_lat"]), float(row["center_lon"]))
            ]

    cities = sorted(city_zones.keys()) or ["Mumbai"]
    return {
        "cities": cities,
        "city_zones": city_zones,
        "zone_baselines": zone_baselines,
        "demo_locations": demo_locations,
        "urbanization_categories": sorted(VALID_URBANIZATION),
        "weather_conditions": sorted(VALID_WEATHER),
        "traffic_levels": ["Low", "Medium", "High", "Jam"],
        "vehicle_types": sorted(VALID_VEHICLE),
        "order_types": sorted(VALID_ORDER_TYPE),
    }


def _normalize_rec_dict(r: Any) -> Dict[str, Any]:
    return r.model_dump(mode="json") if hasattr(r, "model_dump") else dict(r)


def load_overview_data(db_live: bool) -> Dict[str, Any]:
    if db_live:
        try:
            return AnalyticsRepository().get_overview()
        except DatabaseUnavailableError:
            pass
    return get_snapshot().get("overview", {})


def load_delays_data(
    db_live: bool,
    city: Optional[str] = None,
    city_zone: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> tuple[Dict[str, Any], bool]:
    """Return delay analytics + bool indicating whether full DB filtering was applied live."""
    if db_live:
        try:
            res = AnalyticsRepository().get_delays(
                city=city or None,
                city_zone=city_zone or None,
                start_date=start_date or None,
                end_date=end_date or None,
            )
            res["recommendations"] = [_normalize_rec_dict(r) for r in res.get("recommendations", [])]
            return res, True
        except DatabaseUnavailableError:
            pass

    snap = get_snapshot()
    if city and city in snap.get("delays_by_city", {}):
        return snap["delays_by_city"][city], False
    return snap.get("delays_all", {}), False


def load_zones_data(db_live: bool, city: Optional[str] = None, city_zone: Optional[str] = None) -> Dict[str, Any]:
    if db_live:
        try:
            return AnalyticsRepository().get_zones(city=city or None, city_zone=city_zone or None)
        except DatabaseUnavailableError:
            pass
    zones_all = get_snapshot().get("zones_all", {"zones": [], "cities": []})
    zones = zones_all.get("zones", [])
    if city:
        zones = [z for z in zones if z.get("city") == city]
    if city_zone:
        zones = [z for z in zones if z.get("city_zone") == city_zone]
    return {"zones": zones, "cities": zones_all.get("cities", [])}


def load_riders_data(db_live: bool, city: Optional[str] = None, city_zone: Optional[str] = None) -> Dict[str, Any]:
    if db_live:
        try:
            return AnalyticsRepository().get_riders(city=city or None, city_zone=city_zone or None)
        except DatabaseUnavailableError:
            pass
    return get_snapshot().get("riders_all", {})


def load_festivals_data(db_live: bool) -> Dict[str, Any]:
    if db_live:
        try:
            return AnalyticsRepository().get_festival_db_stats()
        except DatabaseUnavailableError:
            pass
    return get_snapshot().get("festivals", {})


def load_data_intel(db_live: bool) -> Dict[str, Any]:
    if db_live:
        try:
            return AnalyticsRepository().get_data_intelligence()
        except DatabaseUnavailableError:
            pass
    return get_snapshot().get("data_intel", {})


def _render_overview(db_live: bool, model_comp: Dict[str, Any], opts: Dict[str, Any]) -> None:
    st.title("Executive Delivery Intelligence Overview")
    overview = load_overview_data(db_live)
    selected_model = model_comp.get("selected_model", "CatBoost")
    val_mae = model_comp.get("evaluation_provenance", {}).get("synthetic_chronological_validation", {}).get("metrics", {}).get("mae")
    if val_mae is None:
        for row in model_comp.get("model_comparison", []):
            if row.get("model") == selected_model:
                val_mae = row.get("mae")

    st.caption(overview.get("data_note", "PostgreSQL 500,000-order historical corpus summary."))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Historical Orders", f"{overview.get('total_orders', 0):,}", f"{overview.get('public_orders', 0):,} public")
    c2.metric("Avg Delivery Time", f"{overview.get('avg_delivery_time_min', 0):.1f} min", f"Median {overview.get('median_delivery_time_min', 0):.1f}m")
    c3.metric("Model Validation MAE", f"{val_mae:.3f} min" if val_mae else "n/a", selected_model)
    c4.metric("Delayed (>=35m)", f"{overview.get('delayed_orders_pct', 0):.1f}%", f"P90: {overview.get('p90_delivery_time_min', 0):.1f}m")
    c5.metric("On-Time Rate", f"{overview.get('on_time_rate_pct', 0):.1f}%", f"{len(opts['cities'])} cities / {sum(len(v) for v in opts['city_zones'].values())} zones")

    col1, col2 = st.columns(2)
    with col1:
        hourly = pd.DataFrame(overview.get("hourly_trends", []))
        if not hourly.empty:
            fig = px.area(
                hourly,
                x="hour",
                y="avg_delivery_min",
                title="Hourly Mean Delivery Duration (24h Cycle)",
                labels={"hour": "Order Hour", "avg_delivery_min": "Avg Duration (min)"},
                color_discrete_sequence=["#0284c7"],
            )
            fig.update_layout(height=340, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig, use_container_width=True)

    with col2:
        zones = pd.DataFrame(overview.get("zone_summary", [])[:10])
        if not zones.empty:
            fig = px.bar(
                zones,
                x="avg_delivery_min",
                y="city_zone",
                orientation="h",
                title="Top Highest-Duration Spatial Zones",
                labels={"avg_delivery_min": "Avg Duration (min)", "city_zone": "Spatial Zone"},
                color="delay_pct",
                color_continuous_scale="Reds",
            )
            fig.update_layout(height=340, yaxis={"categoryorder": "total ascending"}, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig, use_container_width=True)

    col3, col4 = st.columns(2)
    with col3:
        traf = pd.DataFrame(overview.get("traffic_distribution", []))
        if not traf.empty:
            fig = px.bar(
                traf,
                x="traffic_level",
                y="order_count",
                color="avg_delivery_min",
                title="Order Volume & Duration by Traffic Tier",
                labels={"traffic_level": "Traffic", "order_count": "Orders"},
            )
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig, use_container_width=True)
    with col4:
        wx = pd.DataFrame(overview.get("weather_distribution", []))
        if not wx.empty:
            fig = px.bar(
                wx,
                x="weather_condition",
                y="avg_delivery_min",
                title="Mean Delivery Duration by Weather Condition",
                labels={"weather_condition": "Weather", "avg_delivery_min": "Avg Duration (min)"},
                color_discrete_sequence=["#0ea5e9"],
            )
            fig.update_layout(height=320, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig, use_container_width=True)


def _render_prediction(infer: Optional[ModelInferenceService], opts: Dict[str, Any]) -> None:
    st.title("Delivery Duration Prediction & TreeSHAP Explainability")
    st.caption("Order-acceptance ML inference strictly limited to leakage-safe prediction-time inputs.")

    if infer is None or not infer.is_loaded:
        st.error("Trained model artifact `artifacts/model_bundle.joblib` could not be loaded.")
        return

    if "pred_weather_cond" not in st.session_state:
        st.session_state.pred_weather_cond = "Rainy"
        st.session_state.pred_temp_c = 23.0
        st.session_state.pred_rain_mm = 4.5
        st.session_state.pred_weather_source = "manual"
        st.session_state.pred_input_source = "manual"
        st.session_state.pred_traffic = "High"

    def _on_weather_select_change() -> None:
        w = st.session_state.pred_weather_cond
        preset = WEATHER_PRESETS.get(w, {"temperature_c": 26.0, "rainfall_mm": 0.0})
        st.session_state.pred_temp_c = preset["temperature_c"]
        st.session_state.pred_rain_mm = preset["rainfall_mm"]
        st.session_state.pred_weather_source = "manual"
        st.session_state.pred_input_source = "manual"

    col_left, col_right = st.columns([5, 7], gap="large")
    with col_left:
        st.subheader("Order & Dispatch Parameters")
        if st.button("Sync Live Open-Meteo Weather & Traffic", use_container_width=True):
            sel_city = st.session_state.get("pred_city", opts["cities"][0])
            locs = opts["demo_locations"].get(sel_city, [])
            lat = locs[0]["lat"] if locs else 19.122
            lon = locs[0]["lon"] if locs else 72.835
            wx = fetch_current_weather(sel_city, lat, lon)
            tf = fetch_traffic_flow(lat, lon, fallback_level=st.session_state.pred_traffic)
            st.session_state.pred_weather_cond = wx.weather_condition
            st.session_state.pred_temp_c = float(wx.temperature_c)
            st.session_state.pred_rain_mm = float(wx.rainfall_mm)
            st.session_state.pred_traffic = tf.traffic_level
            st.session_state.pred_weather_source = "live_api" if wx.is_live_data else "simulated"
            st.session_state.pred_input_source = "enriched_open_meteo" if wx.is_live_data else "enriched_fallback"
            st.toast(f"{wx.provider}: {wx.weather_condition}, {wx.temperature_c}°C, rain {wx.rainfall_mm}mm")

        c1, c2 = st.columns(2)
        default_city_idx = opts["cities"].index("Mumbai") if "Mumbai" in opts["cities"] else 0
        city = c1.selectbox("Canonical City", opts["cities"], index=default_city_idx, key="pred_city")
        city_zones = opts["city_zones"].get(city, [f"{city} - Central"])
        city_zone = c2.selectbox("Spatial Zone", city_zones, key="pred_zone")

        c3, c4 = st.columns(2)
        urban = c3.selectbox("Urbanization Tier", opts["urbanization_categories"], index=0)
        order_type = c4.selectbox("Order Type", opts["order_types"], index=opts["order_types"].index("Meal") if "Meal" in opts["order_types"] else 0)

        c5, c6 = st.columns(2)
        distance_km = c5.number_input("Distance (km)", min_value=0.1, max_value=50.0, value=5.8, step=0.2)
        prep_min = c6.number_input("Est. Prep Time (min)", min_value=2.0, max_value=90.0, value=14.0, step=0.5)

        c7, c8 = st.columns(2)
        order_hour = c7.slider("Order Hour (0-23)", 0, 23, 20)
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        order_day_name = c8.selectbox("Day of Week", day_names, index=4)
        order_day = day_names.index(order_day_name)

        c9, c10, c11 = st.columns(3)
        weather_cond = c9.selectbox(
            "Weather",
            opts["weather_conditions"],
            key="pred_weather_cond",
            on_change=_on_weather_select_change,
        )
        temperature_c = c10.number_input(
            "Temp (°C)",
            min_value=-10.0,
            max_value=55.0,
            step=0.5,
            key="pred_temp_c",
        )
        rainfall_mm = c11.number_input(
            "Rainfall (mm)",
            min_value=0.0,
            max_value=200.0,
            step=0.1,
            key="pred_rain_mm",
        )

        c12, c13, c14 = st.columns(3)
        traffic_level = c12.selectbox("Traffic Density", opts["traffic_levels"], key="pred_traffic")
        rider_rating = c13.number_input("Rider Rating", min_value=1.0, max_value=5.0, value=4.6, step=0.1)
        active_orders = int(c14.number_input("Active Stops", min_value=1, max_value=6, value=2, step=1))

        c15, c16 = st.columns(2)
        default_veh_idx = opts["vehicle_types"].index("motorcycle") if "motorcycle" in opts["vehicle_types"] else 0
        vehicle_type = c15.selectbox("Vehicle Type", opts["vehicle_types"], index=default_veh_idx)
        vehicle_cond = int(c16.selectbox("Vehicle Condition", [0, 1, 2, 3], index=1))
        is_festival = st.checkbox("Active Festival Surge Window", value=False)

        with st.expander("Advanced Historical Priors (As-Of Window Overrides)"):
            pa, pb = st.columns(2)
            default_zone_avg = float(opts["zone_baselines"].get(city_zone, 28.5))
            rider_hist_avg_20 = pa.number_input("Rider Avg Last 20 (min)", 5.0, 120.0, 27.0, 0.5)
            rider_hist_cnt = int(pb.number_input("Rider Hist Orders", 0, 100000, 35, 1))
            zone_prev_avg = pa.number_input("Zone Prev 1h Avg (min)", 5.0, 120.0, default_zone_avg, 0.5)
            zone_prev_cnt = int(pb.number_input("Zone Prev 1h Orders", 0, 50000, 18, 1))

        st.caption(f"Weather Source: `{st.session_state.pred_weather_source}` · Input Source: `{st.session_state.pred_input_source}`")
        run_pred = st.button("Predict Delivery Time & Explain", type="primary", use_container_width=True)

    with col_right:
        req = PredictionRequest(
            city=city,
            urbanization_category=urban,
            city_zone=city_zone,
            distance_km=float(distance_km),
            estimated_prep_time_min=float(prep_min),
            order_hour=int(order_hour),
            order_day=int(order_day),
            weather_condition=weather_cond,
            temperature_c=float(temperature_c),
            rainfall_mm=float(rainfall_mm),
            traffic_level=traffic_level,
            rider_rating=float(rider_rating),
            active_rider_orders=active_orders,
            vehicle_type=vehicle_type,
            vehicle_condition=vehicle_cond,
            order_type=order_type,
            is_festival=is_festival,
            rider_hist_avg_20=float(rider_hist_avg_20),
            rider_hist_order_count=rider_hist_cnt,
            zone_prev_hour_avg_delivery=float(zone_prev_avg),
            zone_prev_hour_order_count=zone_prev_cnt,
            input_source=st.session_state.pred_input_source,
            weather_source=st.session_state.pred_weather_source,
        )
        if run_pred or "last_prediction" not in st.session_state:
            st.session_state.last_prediction = infer.predict(req)
            st.session_state.last_explanation = infer.explain(req)

        pred = st.session_state.last_prediction
        exp = st.session_state.last_explanation

        m1, m2, m3 = st.columns(3)
        m1.metric("Predicted Duration", f"{pred.predicted_delivery_time_min:.1f} min", pred.delay_risk_level.upper())
        m2.metric("Calibrated P15–P85", f"{pred.expected_range_low_min:.1f} – {pred.expected_range_high_min:.1f} min", pred.model_name)
        m3.metric("SLA Status", "Likely Delayed" if pred.is_likely_delayed else "Within SLA", f"Threshold {pred.delay_threshold_min:.0f}m")

        st.info(pred.summary_explanation)
        st.caption(
            f"Prediction ID: `{pred.prediction_id}` · Model: `{pred.model_version}` · Weather Source: `{pred.weather_source}`"
        )

        contrib_df = pd.DataFrame([c.model_dump() for c in exp.contributions[:10]])
        if not contrib_df.empty:
            colors = ["#dc2626" if v >= 0 else "#059669" for v in contrib_df["contribution_min"]]
            fig = go.Figure(
                go.Bar(
                    x=contrib_df["contribution_min"][::-1],
                    y=contrib_df["display_name"][::-1],
                    orientation="h",
                    marker_color=colors[::-1],
                    text=[f"{v:+.2f}m" for v in contrib_df["contribution_min"][::-1]],
                    textposition="outside",
                )
            )
            fig.update_layout(
                title=f"TreeSHAP Attributions (Base Expected: {exp.base_value_min:.1f} min)",
                xaxis_title="Contribution to ETA (minutes)",
                height=360,
                margin=dict(l=10, r=40, t=45, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)

        with st.expander(f"Inspect Inference Feature Echo & Provenance ({len(pred.input_summary)} model inputs)"):
            echo_rows = [
                {
                    "Feature": k,
                    "Value Passed to CatBoost": str(v),
                    "Source Classification": pred.feature_sources.get(k, "derived"),
                }
                for k, v in pred.input_summary.items()
            ]
            st.dataframe(pd.DataFrame(echo_rows), use_container_width=True, hide_index=True)


def _render_simulator(infer: Optional[ModelInferenceService], opts: Dict[str, Any]) -> None:
    st.title("Interactive Delivery Route Simulator (`SIMULATED DELIVERY`)")
    st.caption(
        "Real OSRM road geometry + CatBoost acceptance-time prediction + piecewise polyline interpolation. Explicitly labeled SIMULATED DELIVERY (not live courier GPS)."
    )
    if infer is None or not infer.is_loaded:
        st.error("Model bundle required to seed simulation ETA.")
        return

    if "sim_store" not in st.session_state:
        st.session_state.sim_store = SimulationStore()
    if "active_sim_id" not in st.session_state:
        st.session_state.active_sim_id = None

    store: SimulationStore = st.session_state.sim_store
    ctrl_col, map_col = st.columns([5, 7], gap="medium")

    with ctrl_col:
        default_city_idx = opts["cities"].index("Mumbai") if "Mumbai" in opts["cities"] else 0
        city = st.selectbox("City", opts["cities"], index=default_city_idx, key="sim_city")
        city_zones = opts["city_zones"].get(city, [f"{city} - Central"])
        zone = st.selectbox("Spatial Zone", city_zones, key="sim_zone")

        locs = opts["demo_locations"].get(city, [])
        rests = [l for l in locs if l["kind"] == "restaurant"]
        custs = [l for l in locs if l["kind"] == "customer"]
        rest_loc = rests[0] if rests else {"name": f"{city} Kitchen (Demo)", "lat": 19.134, "lon": 72.825}
        cust_loc = custs[0] if custs else {"name": f"{city} Dropoff (Demo)", "lat": 19.099, "lon": 72.859}
        if rests:
            r_name = st.selectbox("Restaurant Pickup (Demo)", [r["name"] for r in rests], key="sim_rest_name")
            rest_loc = next((r for r in rests if r["name"] == r_name), rest_loc)
        if custs:
            c_name = st.selectbox("Customer Dropoff (Demo)", [c["name"] for c in custs], key="sim_cust_name")
            cust_loc = next((c for c in custs if c["name"] == c_name), cust_loc)

        c1, c2 = st.columns(2)
        traffic = c1.selectbox("Traffic", opts["traffic_levels"], index=1, key="sim_traffic")
        weather = c2.selectbox("Weather", opts["weather_conditions"], index=opts["weather_conditions"].index("Sunny") if "Sunny" in opts["weather_conditions"] else 0, key="sim_weather")
        c3, c4 = st.columns(2)
        prep_min = c3.number_input("Prep (min)", 3.0, 60.0, 13.0, 0.5, key="sim_prep")
        active_orders = int(c4.number_input("Active Stops", 1, 6, 1, 1, key="sim_stops"))
        speed = st.slider("Playback Speed (x)", 0.5, 10.0, 2.0, 0.5, key="sim_speed")
        is_fest = st.checkbox("Festival Window", value=False, key="sim_fest")

        if st.button("Calculate Route & Init Sim", type="primary", use_container_width=True):
            rt = calculate_route(
                RouteRequest(
                    origin_lat=float(rest_loc["lat"]),
                    origin_lon=float(rest_loc["lon"]),
                    dest_lat=float(cust_loc["lat"]),
                    dest_lon=float(cust_loc["lon"]),
                )
            )
            preset = WEATHER_PRESETS.get(weather, {"temperature_c": 26.0, "rainfall_mm": 0.0})
            now = datetime.now(timezone.utc)
            pred_req = PredictionRequest(
                city=city,
                urbanization_category="Metropolitan",
                city_zone=zone,
                distance_km=rt.road_distance_km,
                estimated_prep_time_min=float(prep_min),
                order_hour=now.hour,
                order_day=now.weekday(),
                weather_condition=weather,
                temperature_c=preset["temperature_c"],
                rainfall_mm=preset["rainfall_mm"],
                traffic_level=traffic,
                active_rider_orders=active_orders,
                is_festival=is_fest,
                input_source="simulation",
                weather_source="manual",
            )
            pred_res = infer.predict(pred_req)
            sim_state = store.create(
                SimulationCreateRequest(
                    scenario_name=f"{city} ({traffic} / {weather})",
                    city=city,
                    city_zone=zone,
                    restaurant_name=rest_loc["name"],
                    customer_name=cust_loc["name"],
                    origin_lat=float(rest_loc["lat"]),
                    origin_lon=float(rest_loc["lon"]),
                    dest_lat=float(cust_loc["lat"]),
                    dest_lon=float(cust_loc["lon"]),
                    route_geometry=rt.geometry,
                    road_distance_km=rt.road_distance_km,
                    playback_speed=float(speed),
                    simulation_seed=42,
                    prediction_input=pred_req,
                ),
                ml_predicted_duration_min=pred_res.predicted_delivery_time_min,
                model_version=pred_res.model_version,
            )
            st.session_state.active_sim_id = sim_state.simulation_id
            st.session_state.sim_route_meta = {
                "provider": rt.provider,
                "fallback": rt.is_fallback_geometry,
                "straight_km": rt.straight_line_distance_km,
            }

        sim = store.get(st.session_state.active_sim_id) if st.session_state.active_sim_id else None
        if sim is not None:
            st.markdown("---")
            b1, b2 = st.columns(2)
            if b1.button("Step +2m", use_container_width=True):
                store.control(sim.simulation_id, SimulationControlRequest(action="start"))
                store.control(sim.simulation_id, SimulationControlRequest(action="set_speed", playback_speed=2.0))
                store.control(sim.simulation_id, SimulationControlRequest(action="step", delta_real_seconds=2.0))
                store.control(sim.simulation_id, SimulationControlRequest(action="set_speed", playback_speed=float(speed)))
                st.rerun()
            if b2.button("Step +5m", use_container_width=True):
                store.control(sim.simulation_id, SimulationControlRequest(action="start"))
                store.control(sim.simulation_id, SimulationControlRequest(action="set_speed", playback_speed=10.0))
                store.control(sim.simulation_id, SimulationControlRequest(action="step", delta_real_seconds=1.0))
                store.control(sim.simulation_id, SimulationControlRequest(action="set_speed", playback_speed=float(speed)))
                st.rerun()
            b3, b4 = st.columns(2)
            if b3.button("Pause", use_container_width=True):
                store.control(sim.simulation_id, SimulationControlRequest(action="pause"))
                st.rerun()
            if b4.button("Reset", use_container_width=True):
                store.control(sim.simulation_id, SimulationControlRequest(action="reset"))
                st.rerun()

            st.caption("Inject Dynamic Simulation Events:")
            e1, e2 = st.columns(2)
            if e1.button("Rain Surge", use_container_width=True):
                store.inject_event(sim.simulation_id, SimulationEventRequest(event_type="sudden_rainfall", severity="moderate"))
                st.rerun()
            if e2.button("Traffic Jam", use_container_width=True):
                store.inject_event(sim.simulation_id, SimulationEventRequest(event_type="traffic_congestion", severity="severe"))
                st.rerun()
            if st.button("Route Detour", use_container_width=True):
                store.inject_event(sim.simulation_id, SimulationEventRequest(event_type="route_disruption", severity="moderate"))
                st.rerun()

    with map_col:
        sim = store.get(st.session_state.active_sim_id) if st.session_state.active_sim_id else None
        if sim is None:
            st.info("Select a city & pickup/dropoff pair on the left and click **Calculate Route & Init Sim** to render live OSRM geometry and simulate rider movement.")
        else:
            st.warning(f"**{sim.label}** · Status: `{sim.status.upper()}` · Route Provider: `{st.session_state.get('sim_route_meta', {}).get('provider', 'osrm')}`")
            k1, k2 = st.columns(2)
            k1.metric("ML Baseline ETA", f"{sim.ml_predicted_duration_min:.1f} min", sim.model_version)
            k2.metric("Scenario Adjusted ETA", f"{sim.scenario_adjusted_eta_min:.1f} min", f"Elapsed {sim.elapsed_sim_min:.1f}m")
            k3, k4 = st.columns(2)
            k3.metric("Remaining Dist", f"{sim.remaining_distance_km:.2f} km", f"Total {sim.total_distance_km:.2f} km")
            k4.metric("Progress", f"{sim.progress_pct:.1f}%", f"ETA Left {sim.remaining_eta_min:.1f}m")
            st.progress(min(1.0, max(0.0, sim.progress_pct / 100.0)))

            # Render interactive PyDeck map with route geometry and markers
            path_data = [{"path": sim.route_geometry, "name": sim.scenario_name}]
            points_data = pd.DataFrame(
                [
                    {"lat": sim.origin_lat, "lon": sim.origin_lon, "label": f"Pickup: {sim.restaurant_name}", "color": [15, 23, 42, 230], "radius": 130},
                    {"lat": sim.dest_lat, "lon": sim.dest_lon, "label": f"Dropoff: {sim.customer_name}", "color": [5, 150, 105, 230], "radius": 130},
                    {"lat": sim.current_lat, "lon": sim.current_lon, "label": f"SIMULATED RIDER ({sim.progress_pct:.1f}%)", "color": [2, 132, 199, 255], "radius": 170},
                ]
            )
            center_lat = (sim.origin_lat + sim.dest_lat) / 2.0
            center_lon = (sim.origin_lon + sim.dest_lon) / 2.0
            deck = pdk.Deck(
                map_style=None,
                initial_view_state=pdk.ViewState(latitude=center_lat, longitude=center_lon, zoom=12.4, pitch=0),
                layers=[
                    pdk.Layer(
                        "PathLayer",
                        data=path_data,
                        get_path="path",
                        get_color=[2, 132, 199, 200],
                        width_min_pixels=4,
                    ),
                    pdk.Layer(
                        "ScatterplotLayer",
                        data=points_data,
                        get_position="[lon, lat]",
                        get_fill_color="color",
                        get_radius="radius",
                        radius_min_pixels=6,
                        radius_max_pixels=14,
                        pickable=True,
                    ),
                ],
                tooltip={"text": "{label}"},
            )
            st.pydeck_chart(deck, use_container_width=True)
            if sim.active_events:
                st.write("**Injected Simulation Events:**")
                st.dataframe(pd.DataFrame([e.model_dump() for e in sim.active_events]), use_container_width=True, hide_index=True)


def _render_delay_intel(db_live: bool, model_comp: Dict[str, Any], expl: Dict[str, Any], opts: Dict[str, Any]) -> None:
    st.title("Delay Intelligence & Operations Analytics")
    f1, f2, f3, f4 = st.columns(4)
    city = f1.selectbox("Canonical City", ["All Cities"] + opts["cities"], index=0, key="del_city")
    city_filter = None if city == "All Cities" else city
    zone_opts = ["All Sectors"] + (opts["city_zones"].get(city_filter, []) if city_filter else [])
    zone = f2.selectbox("Spatial Zone", zone_opts, disabled=city_filter is None or not db_live, key="del_zone")
    zone_filter = None if zone == "All Sectors" else zone
    start_d = f3.text_input("Start Date (YYYY-MM-DD, live DB only)", value="", disabled=not db_live)
    end_d = f4.text_input("End Date (YYYY-MM-DD, live DB only)", value="", disabled=not db_live)

    delays, used_live_db = load_delays_data(db_live, city=city_filter, city_zone=zone_filter, start_date=start_d, end_date=end_d)
    zones_res = load_zones_data(db_live, city=city_filter, city_zone=zone_filter)
    riders_res = load_riders_data(db_live, city=city_filter, city_zone=zone_filter)

    source_tag = "Live PostgreSQL 17 Query" if used_live_db else "Verified 500k PostgreSQL Snapshot (per-city/corpus pre-aggregated)"
    st.caption(f"Source: `{source_tag}` · Analyzed: `{delays.get('total_orders_analyzed', 0):,}` orders · Overall Delay Rate (>=35m): `{delays.get('overall_delay_rate_pct', 0):.2f}%`")

    st.subheader("Threshold-Gated Operational Recommendations")
    recs = delays.get("recommendations", [])
    if not recs:
        st.success(delays.get("status_note", "No operational bottlenecks exceed configured thresholds."))
    else:
        rcols = st.columns(2)
        for idx, rec in enumerate(recs):
            with rcols[idx % 2]:
                with st.container(border=True):
                    st.markdown(f"**[{rec.get('severity', 'moderate').upper()}] {rec.get('title')}**")
                    st.write(rec.get("finding"))
                    st.caption(f"Action: {rec.get('recommendation')}")
                    st.code(
                        f"{rec.get('metric_label')}: {rec.get('metric_value')} | Baseline: {rec.get('comparison_baseline')}\n"
                        f"Scope: {rec.get('affected_zone') or rec.get('affected_city') or 'Network'} | {rec.get('relevant_period')}",
                        language=None,
                    )

    c1, c2 = st.columns(2)
    with c1:
        traf = pd.DataFrame(delays.get("by_traffic", []))
        if not traf.empty:
            st.plotly_chart(px.bar(traf, x="label", y="delay_pct", title="Delay Rate (%) by Traffic Density", color_discrete_sequence=["#dc2626"]), use_container_width=True)
    with c2:
        wl = pd.DataFrame(delays.get("by_workload", []))
        if not wl.empty:
            st.plotly_chart(px.bar(wl, x="active_orders", y="avg_delivery_min", title="Duration Escalation by Active Rider Stops", color_discrete_sequence=["#0284c7"]), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        z_df = pd.DataFrame(zones_res.get("zones", [])[:10])
        if not z_df.empty:
            st.plotly_chart(px.bar(z_df, x="delay_pct", y="city_zone", orientation="h", title="Filtered Zone Delay Profile", color_discrete_sequence=["#e11d48"]), use_container_width=True)
    with c4:
        rb = pd.DataFrame(riders_res.get("by_rating_band", []))
        if not rb.empty:
            st.plotly_chart(px.bar(rb, x="rating_band", y="avg_delivery_min", title="Rider Rating Stratification", color_discrete_sequence=["#0f766e"]), use_container_width=True)

    g_imp = pd.DataFrame(expl.get("global_feature_importance", [])[:10])
    if not g_imp.empty:
        st.plotly_chart(
            px.bar(g_imp[::-1], x="importance_pct", y="display_name", orientation="h", title=f"Top Global Feature Drivers ({model_comp.get('selected_model', 'CatBoost')})"),
            use_container_width=True,
        )


def _render_festivals(db_live: bool, shift: Dict[str, Any]) -> None:
    st.title("Festival-Season Distribution Shift Analysis")
    st.caption(
        "Compares historical normal vs festival telemetry from PostgreSQL alongside synthetic festival stress evaluation on validation data (sealed test remains untouched)."
    )
    fest = load_festivals_data(db_live)
    nvf = pd.DataFrame(fest.get("normal_vs_festival", []))
    if not nvf.empty:
        st.subheader("Observed Corpus Comparison (Normal vs Festival Windows)")
        st.dataframe(nvf, use_container_width=True, hide_index=True)

    c1, c2, c3 = st.columns(3)
    c1.metric("Normal Val MAE", f"{shift.get('normal_condition_mae', 0):.3f} min")
    obs_f = shift.get("observed_festival_metrics", {})
    c2.metric("Observed Festival MAE", f"{obs_f.get('mae', 0):.3f} min", f"+{shift.get('mae_delta_observed_festival', 0):.3f}m vs normal")
    sim_f = shift.get("simulated_festival_shift_metrics", {})
    c3.metric("Simulated Stress MAE (Synthetic)", f"{sim_f.get('mae', 0):.3f} min", f"+{shift.get('mae_delta_simulated_shift', 0):.3f}m drift")

    col1, col2 = st.columns(2)
    with col1:
        fbt = pd.DataFrame(fest.get("festival_by_traffic", []))
        if not fbt.empty:
            fig = px.bar(fbt, x="traffic_level", y="avg_delivery_min", color="is_festival", barmode="group", title="Avg Duration by Traffic & Festival State")
            st.plotly_chart(fig, use_container_width=True)
    with col2:
        fbz = pd.DataFrame(fest.get("festival_by_zone", []))
        if not fbz.empty:
            fig = px.bar(fbz, x="city_zone", y=["normal_avg_min", "festival_avg_min"], barmode="group", title="Top Zones: Normal vs Festival Duration")
            st.plotly_chart(fig, use_container_width=True)


def _render_model_perf(model_comp: Dict[str, Any]) -> None:
    st.title("Model Performance, Provenance & Residual Diagnostics")
    prov = model_comp.get("evaluation_provenance", {})
    pub = model_comp.get("public_zomato_chronological_check", {})

    p1, p2 = st.columns(2)
    with p1:
        with st.container(border=True):
            st.subheader("Evaluation Provenance & Chronological Scope")
            comb = prov.get("combined_training_provenance", {})
            syn_val = prov.get("synthetic_chronological_validation", {})
            st.write(f"- **Canonical Source:** `{prov.get('canonical_training_source', 'postgresql')}` (fingerprint `{prov.get('dataset_fingerprint', 'n/a')}`)")
            st.write(f"- **Training Mix:** `{comb.get('public_zomato_rows', 0):,}` public + `{comb.get('synthetic_rows', 0):,}` synthetic orders")
            st.write(f"- **Validation Scope:** `{syn_val.get('synthetic_pct', 100)}% synthetic` (non-public window)")
            st.caption(syn_val.get("disclaimer", ""))
    with p2:
        with st.container(border=True):
            st.subheader("Public Zomato Chronological Holdout Check")
            if pub.get("available"):
                b_mae = pub.get("baseline_val_metrics", {}).get("mae", 0)
                c_met = pub.get("catboost_val_metrics", {})
                st.write(f"- **Split:** `{pub.get('public_train_count', 0):,}` train / `{pub.get('public_val_count', 0):,}` holdout")
                st.write(f"- **Naive Baseline MAE vs CatBoost MAE:** `{b_mae:.3f}m -> {c_met.get('mae', 0):.3f}m` (R² `{c_met.get('r2', 0):.4f}`)")
                st.caption(f"{pub.get('label')} ({pub.get('val_start')} .. {pub.get('val_end')})")

    st.subheader(f"Candidate Model Comparison ({model_comp.get('selected_model')} · {model_comp.get('model_version')})")
    st.dataframe(pd.DataFrame(model_comp.get("model_comparison", [])), use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        avp = pd.DataFrame(model_comp.get("actual_vs_predicted_sample", []))
        if not avp.empty:
            st.plotly_chart(px.scatter(avp, x="actual_min", y="predicted_min", color="traffic_level", title="Actual vs Predicted (Validation Sample)"), use_container_width=True)
    with c2:
        hist = pd.DataFrame(model_comp.get("residual_histogram", []))
        if not hist.empty:
            st.plotly_chart(px.bar(hist, x="bin_mid", y="count", title="Validation Residual Distribution (Actual - Predicted)"), use_container_width=True)

    c3, c4 = st.columns(2)
    with c3:
        et = pd.DataFrame(model_comp.get("error_by_traffic", []))
        if not et.empty:
            st.plotly_chart(px.bar(et, x="group", y="mae", title="Validation MAE by Traffic Level"), use_container_width=True)
    with c4:
        ew = pd.DataFrame(model_comp.get("error_by_weather", []))
        if not ew.empty:
            st.plotly_chart(px.bar(ew, x="group", y="mae", title="Validation MAE by Weather"), use_container_width=True)


def _render_data_intel(db_live: bool, dq: Dict[str, Any], bench: Dict[str, Any]) -> None:
    st.title("Data Intelligence & PostgreSQL Engineering")
    di = load_data_intel(db_live)
    z_all = load_zones_data(db_live)
    r_all = load_riders_data(db_live)

    k1, k2, k3 = st.columns(3)
    k1.metric("Total Canonical Records", f"{di.get('total_orders', 0):,}", "12 monthly range partitions")
    k2.metric("Public Zomato Records", f"{di.get('public_orders', 0):,}", "allenborochin/zomato_delivery_EDA")
    k3.metric("Synthetic Expansion", f"{di.get('synthetic_orders', 0):,}", "Tagged is_synthetic = true")

    c1, c2 = st.columns(2)
    with c1:
        parts = pd.DataFrame(di.get("monthly_partitions", []))
        if not parts.empty:
            st.plotly_chart(px.bar(parts, x="month_partition", y="order_count", title="Monthly Range Partitions (2022-02 .. 2023-01)"), use_container_width=True)
    with c2:
        st.subheader("Missing Data & Natural Telemetry Nulls")
        st.dataframe(pd.DataFrame(dq.get("missing_summary", [])), use_container_width=True, hide_index=True)

    st.subheader(f"PostgreSQL EXPLAIN ANALYZE Index Benchmarks ({bench.get('total_rows', 500000):,} rows)")
    st.dataframe(pd.DataFrame(bench.get("comparisons", [])), use_container_width=True, hide_index=True)

    t1, t2 = st.columns(2)
    with t1:
        st.subheader("Top Spatial Zones (110 Coordinate Sectors)")
        st.dataframe(pd.DataFrame(z_all.get("zones", [])[:20]), use_container_width=True, hide_index=True)
    with t2:
        st.subheader("Highest-Duration Riders")
        st.dataframe(pd.DataFrame(r_all.get("top_and_strained_riders", [])[:20]), use_container_width=True, hide_index=True)


def _render_system_status(db_live: bool, db_msg: str, infer: Optional[ModelInferenceService]) -> None:
    st.title("Platform Health & External Integration Status")
    settings = get_settings()
    st.write(
        f"**App:** `{settings.app_name} v{settings.app_version}` · "
        f"**Environment:** `{settings.environment}` · "
        f"**Git SHA:** `{get_git_commit_sha()}` · "
        f"**Model:** `{infer.model_version if infer else 'unavailable'}`"
    )

    items = [
        {"Subsystem": "Streamlit Cloud App + ML Runtime", "Status": "Connected", "Detail": "Executing live Python inference & interactive visualizations."},
        {
            "Subsystem": "PostgreSQL Data Layer",
            "Status": "Connected" if db_live else "Snapshot Fallback",
            "Detail": db_msg if db_live else "Running on verified offline snapshot exported from 500,000 PostgreSQL 17 orders (set DATABASE_URL in secrets for live DB).",
        },
        {
            "Subsystem": "CatBoost ML & TreeSHAP Engine",
            "Status": "Connected" if (infer and infer.is_loaded) else "Unavailable",
            "Detail": f"Loaded {infer.model_version}" if (infer and infer.is_loaded) else "Missing model_bundle.joblib",
        },
    ]
    for probe_fn in (check_weather_status, check_routing_status, check_traffic_status, check_map_style_status):
        res = probe_fn()
        items.append({"Subsystem": f"{res.name} ({res.provider})", "Status": res.status, "Detail": res.message})

    st.dataframe(pd.DataFrame(items), use_container_width=True, hide_index=True)


def main() -> None:
    db_live, db_msg = check_db_live()
    try:
        infer: Optional[ModelInferenceService] = load_inference_service()
    except ModelUnavailableError:
        infer = None

    opts = get_options_catalog(db_live)
    model_comp = load_json_file("artifacts/model_comparison.json")
    expl = load_json_file("artifacts/explainability.json")
    shift = load_json_file("artifacts/festival_shift_report.json")
    dq = load_json_file("data/metadata/data_quality_report.json")
    bench = load_json_file("benchmarks/explain_analyze_summary.json")

    with st.sidebar:
        st.markdown(f"<div style='display:flex;align-items:center;gap:10px;'>{BRAND_SVG}<div><div style='font-weight:700;font-size:18px;'>DELIVERIQ AI</div><div style='font-size:11px;color:#64748b;'>Delivery Intelligence</div></div></div>", unsafe_allow_html=True)
        st.markdown("---")
        page = st.radio(
            "Navigation",
            [
                "Executive Overview",
                "Delivery Prediction",
                "Live Delivery Simulator",
                "Delay Intelligence",
                "Festival Impact",
                "Model Performance",
                "Data Intelligence",
                "System Status",
            ],
            label_visibility="collapsed",
        )
        st.markdown("---")
        st.caption("Data Source Mode:")
        if db_live:
            st.success("Live PostgreSQL Connected")
        else:
            st.info("Verified 500k PG Snapshot")
        st.caption(f"Model: `{infer.model_version if infer else 'unavailable'}`")

    if page == "Executive Overview":
        _render_overview(db_live, model_comp, opts)
    elif page == "Delivery Prediction":
        _render_prediction(infer, opts)
    elif page == "Live Delivery Simulator":
        _render_simulator(infer, opts)
    elif page == "Delay Intelligence":
        _render_delay_intel(db_live, model_comp, expl, opts)
    elif page == "Festival Impact":
        _render_festivals(db_live, shift)
    elif page == "Model Performance":
        _render_model_perf(model_comp)
    elif page == "Data Intelligence":
        _render_data_intel(db_live, dq, bench)
    elif page == "System Status":
        _render_system_status(db_live, db_msg, infer)


if __name__ == "__main__":
    main()
