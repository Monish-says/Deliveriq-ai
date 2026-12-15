# DeliverIQ AI — FastAPI Reference

Base URL (local): `http://localhost:8000` · OpenAPI UI: `http://localhost:8000/docs`

## System Endpoints
- `GET /health` — Live probe across FastAPI, PostgreSQL 17, and loaded ML model bundle (`healthy` vs `degraded`).
- `GET /version` — Returns `app_name`, `app_version`, `environment`, `git_commit_sha` (`GIT_COMMIT_SHA` env or local `.git` repo, else `unavailable`), and `model_version`.

## Prediction & Explainability Endpoints
- `POST /api/v1/predict` — Validates prediction-time inputs via Pydantic, computes 32 engineered features, runs CatBoost/RF inference, and returns unique `prediction_id`, `predicted_delivery_time_min`, calibrated `[expected_range_low_min, expected_range_high_min]`, `delay_risk_level`, `weather_source`, `input_summary` echo, `feature_sources`, `top_factors`, and natural-language `summary_explanation`. Returns `503` if model artifact is missing.
- `POST /api/v1/explain` — Returns complete per-feature SHAP contributions (`base_value_min`, `method`, `contributions`) explaining the predicted duration.
- `GET /api/v1/options` — Dynamically queries PostgreSQL (with clean metadata fallback if DB is offline) for supported `cities`, `city_zones` (spatial sectors), `urbanization_categories`, `zone_baselines`, `weather_conditions`, `traffic_levels`, `vehicle_types`, `order_types`, and explicitly labeled `demo_locations` (`is_synthetic_demo: true`).

## Operations & Evaluation Analytics Endpoints
- `GET /api/v1/analytics/overview?start_date=&end_date=` — Historical order KPIs, hourly trends, zone rankings, traffic/weather breakdowns, and validation MAE.
- `GET /api/v1/analytics/delays?city=&city_zone=&start_date=&end_date=` — Filtered traffic/weather/peak/workload breakdowns, high-prep-time restaurants, and threshold-gated operational recommendations (with `affected_zone`, `comparison_baseline`, `relevant_period`, `source_query`; returns empty list when no threshold is breached).
- `GET /api/v1/analytics/zones?city=&city_zone=&start_date=&end_date=` — Per-zone and per-city volume, mean distance, prep time, delivery duration, and delay rate.
- `GET /api/v1/analytics/riders?city=&city_zone=&start_date=&end_date=` — Rider workload (`active_rider_orders`), rating-band, vehicle-type, and individual rider telemetry.
- `GET /api/v1/analytics/festivals` — PostgreSQL festival vs normal breakdowns combined with validation festival-shift evaluation metrics.
- `GET /api/v1/analytics/model` — Model comparison metrics, explicit `evaluation_provenance` (`synthetic_chronological_validation` vs `public_zomato_chronological_check`), feature importance, permutation importance, residual histogram, actual vs predicted samples, and error breakdowns.
- `GET /api/v1/analytics/data` — Public vs synthetic record counts, missing-data summary, monthly partition counts, and `EXPLAIN ANALYZE` before/after index results.

## External Integration & Routing Endpoints
- `GET /api/v1/integrations/status` — Real status probe (`Connected`, `Degraded`, `Disconnected`, `Simulated`, `Unavailable`) across all 7 platform subsystems.
- `POST /api/v1/routes` — Computes road route geometry, road distance, and duration via OpenRouteService (when keyed) or configurable OSRM, degrading gracefully to a clearly labeled street-grid fallback (`is_fallback_geometry: true`).
- `GET /api/v1/weather?city=&lat=&lon=` — Retrieves current Open-Meteo weather mapped to DeliverIQ's weather vocabulary, with fallback metadata (`is_live_data: false`) if unreachable.
- `GET /api/v1/traffic?lat=&lon=&fallback_level=` — Queries TomTom Orbis Traffic Flow if `TOMTOM_API_KEY` is configured server-side; otherwise returns explicitly labeled scenario fallback (`is_live_data: false`).

## Interactive Simulation Endpoints
- `POST /api/v1/simulations` — Seeds a new `SIMULATED DELIVERY` using an ML prediction and returned route geometry.
- `GET /api/v1/simulations/{simulation_id}` — Returns current interpolated position, bearing, progress %, distance remaining, and scenario-adjusted ETA.
- `POST /api/v1/simulations/{simulation_id}/control` — Supports `start`, `pause`, `resume`, `reset`, `set_speed`, and deterministic `step`.
- `POST /api/v1/simulations/{simulation_id}/events` — Injects simulated disruptions (`traffic_congestion`, `sudden_rainfall`, `prep_delay`, `workload_change`, `route_disruption`).
- `GET /api/v1/simulations/{simulation_id}/stream` — Server-Sent Events (SSE) live state stream.
