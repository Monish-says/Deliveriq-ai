# DeliverIQ AI — Two-Member Ownership & Module Map

DeliverIQ AI is organized into two clearly delineated engineering modules inside one shared GitHub repository ([`https://github.com/Monish-says/Deliveriq-ai`](https://github.com/Monish-says/Deliveriq-ai)) with explicit file-level boundaries in [`MONISH_FILES.md`](./MONISH_FILES.md) and [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md).

> **Collaborative Baseline vs Individual GitHub History:** The complete DeliverIQ AI platform was engineered, tested, and deployed collaboratively in the working repository (`origin` GitLab). For transparent GitHub technical evaluation, the initial upload to `github.com/Monish-says/Deliveriq-ai` publishes **Monish's assigned ML & Data Engineering modules plus shared infrastructure**, while **Dedeepya's assigned Application & Operations Intelligence modules** are withheld from the initial commit so she can review, commit, and maintain them cleanly under her own GitHub account (`DEDEEPIYA_ONBOARDING.md`). Neither history is rewritten nor authorship fabricated.

---

## Member 1 — Monish (`Monish-says`): ML & Data Engineering
*Full exact path list (55 files): [`MONISH_FILES.md`](./MONISH_FILES.md)*

- **Dataset Sourcing & Provenance:** MIT-licensed public Zomato ingestion (`allenborochin/zomato_delivery_EDA`), anomaly logging, `461,871`-row seeded synthetic generator, and `500,000`-row canonical dataset assembly (`scripts/download_data.py`, `generate_data.py`, `prepare_data.py`, `DATA.md`).
- **PostgreSQL Warehouse & SQL Features:** 12 monthly range partitions, FK dimension tables, causal `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` SQL windows (`delivered_at < prediction_timestamp`), 5 B-tree/BRIN indexes, and `EXPLAIN ANALYZE` benchmarks (`sql/*.sql`, `app/database/connection.py`, `scripts/load_database.py`, `run_db_benchmarks.py`).
- **Classical ML, TreeSHAP & Evaluation:** Chronological `70/15/15` split (`sealed_test` isolated), 32-feature leakage-safe engineering, Naive/RF/CatBoost training (`3.541 min` MAE), exact TreeSHAP explanations, permutation importance, festival-shift evaluation, and validated sealed-test predictions (`app/ml/*`, `artifacts/`, `submissions/`, `tests/test_data.py`, `test_ml.py`, `test_sql.py`).

---

## Member 2 — Dedeepya: Application & Operations Intelligence Engineering
*Full exact path list (73 files): [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md) · Onboarding: [`DEDEEPIYA_ONBOARDING.md`](./DEDEEPIYA_ONBOARDING.md)*

- **FastAPI Serving Layer & APIs:** REST/SSE routers (`/health`, `/version`, `/options`, `/predict`, `/explain`, `/analytics/*`, `/integrations/status`, `/routes`, `/weather`, `/traffic`, `/simulations/*`), lifespan management, and CORS (`app/main.py`, `app/api/*`).
- **Dynamic Delay Intelligence & Filtered Operations Analytics:** City/zone/date-filtered SQL aggregations (`city`, `city_zone`, `start_date`, `end_date`), rider/zone comparisons, slow kitchen rankings, and configurable threshold-gated recommendations (`_build_delay_recommendations` and analytics methods in `app/database/repository.py`).
- **Geospatial Integrations & Route Simulation Engine:** Open-Meteo weather, OSRM / OpenRouteService street routing, TomTom Flow (`Simulated` fallback), OpenFreeMap style verification, `SimulationStore` (TTL + LRU), polyline interpolation, and disruption shocks (`app/integrations/*`, `app/simulation/engine.py`).
- **Enterprise React + TypeScript Frontend:** Custom SVG branding, Recharts analytics across all 8 views, MapLibre GL JS + Turf.js animated courier simulation, rain/storm overlays, and crimson roadblock visualization (`frontend/`, `tests/test_api.py`, `test_simulation.py`, `docs/delay-intelligence.md`, `delivery-simulation.md`, `api-reference.md`, `docs/screenshots/*`).

---

## Shared Infrastructure & Explicitly Documented Interfaces

| File / Area | Classification | Contract Role & Boundary |
|---|---|---|
| `README.md`, `DATA.md`, `AI_USAGE.md`, `CONTRIBUTING.md`, `CONTRIBUTION_MAP.md`, `MONISH_FILES.md`, `DEDEEPIYA_FILES.md`, `DEDEEPIYA_ONBOARDING.md`, `LICENSE` | Shared Common Docs | Unified team repository documentation describing both modules & full product |
| `.env.example`, `.gitignore`, `.dockerignore`, `requirements.txt`, `pytest.ini`, `Dockerfile`, `docker-compose.yml`, `render.yaml`, `firebase.json`, `.firebaserc`, `.github/workflows/ci.yml`, `.github/pull_request_template.md` | Shared Config, CI & PR Workflow | Reproducible runtime, dependency pins, deployment recipes, PR review template & conditional multi-stage CI |
| `app/__init__.py`, `app/core/*`, `app/schemas/*` | Shared Common Contracts | Typed Pydantic schemas (`PredictionRequest`, `OperationalRecommendation`, `SimulationStateResponse`) decoupling ML inference from REST/React clients |
| `app/ml/geo.py` | Monish Primary · Shared Contract | Defines canonical 22 cities, `urbanization_category`, and 110 spatial zones; imported by Dedeepya's `/options`, filters, and dashboard selectors |
| `app/database/repository.py` | **Documented Shared File** | Resides in initial `app/database/` core because `app/ml/train.py` calls `export_training_and_val_frames()` (Monish). Operational analytics (`get_overview`, `get_delays`, `get_zones`, `get_riders`, `_build_delay_recommendations`) are owned & evolved by Dedeepya via PRs |
| `docs/architecture.md`, `docs/deployment.md`, `docs/runbook.md`, `docs/limitations.md`, `docs/diagrams/01-*.svg`, `07-*.svg` | Shared System Reference | Top-level architecture, deployment runbooks, and system limitations |
