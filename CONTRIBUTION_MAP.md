# Module Ownership & Integration Boundaries

DeliverIQ AI is split into two primary engineering modules connected through typed schemas (`app/schemas/`), the PostgreSQL warehouse (`historical_orders`), and the serialized model artifact (`artifacts/model_bundle.joblib`).

---

## 1. Machine Learning & Data Engineering — Monish (`@Monish-says`)

**Scope**
- Public Zomato ingestion, timestamp/missing-value cleaning, and deterministic synthetic data generation (`500,000` rows across `dev` and `full` configurations)
- Canonical city, urbanization category, and spatial sector mapping (`app/ml/geo.py`)
- PostgreSQL 17 monthly range-partitioned schema, foreign keys, chunked data loading, B-tree/BRIN indexing, and `EXPLAIN ANALYZE` benchmarks (`sql/`, `benchmarks/`)
- Causal SQL historical feature engineering (`ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` with `delivered_at < prediction_timestamp`)
- Chronological `70 / 15 / 15` train / validation / sealed-test split with isolated test labels
- Naive Median Baseline, Random Forest, and CatBoost training, preprocessing, TreeSHAP attribution, permutation importance, and festival shift evaluation (`app/ml/`, `artifacts/`)
- Sealed-test prediction generation and format validation (`submissions/sealed_test_predictions.csv`)

**Directories & Files**
- `app/ml/` (`features.py`, `geo.py`, `preprocessing.py`, `train.py`, `evaluate.py`, `explain.py`, `inference.py`)
- `app/database/connection.py` and PostgreSQL training extraction methods in `app/database/repository.py`
- `sql/` (`schema.sql`, `features.sql`, `indexes.sql`, `query_benchmarks.sql`, `migrations/`)
- `scripts/` (`download_data.py`, `generate_data.py`, `prepare_data.py`, `load_database.py`, `seed_cloud_db.py`, `train_model.py`, `run_db_benchmarks.py`, `generate_submission.py`, `validate_submission.py`)
- `artifacts/`, `benchmarks/`, `data/metadata/`, `submissions/`
- `tests/test_data.py`, `tests/test_ml.py`, `tests/test_sql.py`
- `DATA.md`, `docs/data-model.md`, `docs/data-provenance.md`, `docs/ml-methodology.md`, `docs/evaluation.md`, `docs/sql-feature-engineering.md`, `docs/sql-performance.md`

---

## 2. Application & Operations Intelligence — Dedeepya

**Scope**
- FastAPI service setup, lifespan hooks, CORS configuration, `/health`, `/version`, and `/api/v1/*` REST and SSE endpoints
- Parameterized operational analytics (`city`, `city_zone`, `start_date`, `end_date` filters) and threshold-based Delay Intelligence recommendations
- External service adapters for Open-Meteo weather, OSRM / OpenRouteService road geometry, OpenFreeMap vector tile checks, and TomTom traffic fallback
- Route simulation engine (`SimulationStore` with TTL + LRU bounds, polyline distance/bearing interpolation, playback speed controls, and mid-route disruption events)
- React 19 + TypeScript web interface, Recharts dashboards, and MapLibre GL JS + Turf.js interactive route simulator

**Directories & Files**
- `app/main.py`, `app/api/` (`system.py`, `predict.py`, `analytics.py`, `integrations.py`, `simulations.py`)
- Operational analytics and recommendation queries in `app/database/repository.py` (`get_overview`, `get_delays`, `get_zones`, `get_riders`, `get_festival_db_stats`, `get_data_intelligence`, `get_dynamic_options`, `_build_delay_recommendations`)
- `app/integrations/` (`base.py`, `weather.py`, `routing.py`, `traffic.py`, `map_style.py`)
- `app/simulation/engine.py`
- `frontend/` (all React pages, MapLibre components, API client, and Vitest tests)
- `tests/test_api.py`, `tests/test_simulation.py`, `tests/test_cloud_deploy.py`
- `docs/api-reference.md`, `docs/delay-intelligence.md`, `docs/delivery-simulation.md`, `docs/operations-recommendations.md`

---

## 3. Shared Interfaces

| Interface | Producer | Consumer | Contract |
|---|---|---|---|
| `artifacts/model_bundle.joblib` | `app/ml/train.py` | `app/ml/inference.py` → `/api/v1/predict`, `/explain` | `MODEL_FEATURE_COLUMNS` (32 features) & `PredictionRequest` |
| `historical_orders` & ref tables | `sql/schema.sql`, `scripts/load_database.py` | `app/database/repository.py` → `/api/v1/analytics/*` | Parameterized SQL over normalized city & spatial zone columns |
| `artifacts/*.json`, `benchmarks/*.json` | `train.py`, `run_db_benchmarks.py` | `/api/v1/analytics/model`, `/festivals`, `/data` | Typed response schemas in `app/schemas/analytics.py` |
| `app/core/`, `app/schemas/`, Docker & CI | Shared | Both modules | `.env.example`, `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` |
