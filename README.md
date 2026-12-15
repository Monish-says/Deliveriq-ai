<div align="center">

<img src="./docs/diagrams/01-system-architecture.svg" alt="DeliverIQ AI System Architecture" width="920"/>

# DELIVERIQ AI

**AI-Powered Food Delivery Prediction, Delay Intelligence and Operations Optimization Platform**  
*Predict Better. Deliver Smarter. Optimize Every Journey.*

[![CI](https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=github-actions&logoColor=white)](./.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](./requirements.txt)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white)](./docs/architecture.md)
[![React](https://img.shields.io/badge/React_19-TypeScript-61DAFB?logo=react&logoColor=black)](./DEDEEPIYA_FILES.md)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17_%2F_18-4169E1?logo=postgresql&logoColor=white)](./sql/schema.sql)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

**Track:** ValueHealth AI Internship Hiring Hackathon — **Track B: Food Delivery Time Prediction (Classical ML)**

[**Live Web App (`Firebase Hosting`)**](https://deliveriq-517801.web.app/) · [**Live API (`Render`)**](https://deliveriq-ai-api.onrender.com/docs) · [**Team Ownership**](./CONTRIBUTION_MAP.md) · [**Monish Files**](./MONISH_FILES.md) · [**Dedeepya Files**](./DEDEEPIYA_FILES.md)

</div>

---

## 1. Repository Staging Status (Two-Member GitHub Rollout)

DeliverIQ AI is an already built, tested, and cloud-deployed platform running live at [**`deliveriq-517801.web.app`**](https://deliveriq-517801.web.app/) and [**`deliveriq-ai-api.onrender.com`**](https://deliveriq-ai-api.onrender.com/) (deployed via our complete working GitLab repository).

To provide transparent individual module ownership for technical evaluation:
- **Initial GitHub Upload (`main`):** Contains **Monish's assigned Machine Learning & Data Engineering files** ([`MONISH_FILES.md`](./MONISH_FILES.md)) together with shared infrastructure, schemas, CI configuration, and common repository documentation.
- **Upcoming Teammate Merge:** **Dedeepya's assigned Application & Operations Intelligence modules** (`app/api/`, `app/integrations/`, `app/simulation/`, `frontend/`, workflow diagrams, and UI captures listed in [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md)) are deliberately withheld from the initial commit so Dedeepya can review, branch, commit, and submit them via Pull Request under her own GitHub identity ([`DEDEEPIYA_ONBOARDING.md`](./DEDEEPIYA_ONBOARDING.md)).

---

## 2. Problem Statement & Core Capabilities

Food delivery ETAs fail when models overlook nonlinear route congestion, multi-order rider batching, kitchen preparation bottlenecks, weather shifts, and festival surges—or accidentally leak post-acceptance pickup timestamps into training features.

**DeliverIQ AI** delivers:
1. **Classical ML Delivery Duration Prediction:** CatBoost Regressor (`3.541 min` Validation MAE) compared strictly against Naive Median Baseline (`11.461 min`) and Random Forest (`3.845 min`).
2. **Leakage-Safe 500k PostgreSQL Warehouse:** 12 monthly range partitions combining `38,129` cleaned MIT Zomato records with `461,871` seeded stochastic records, engineered using event-time SQL window functions (`ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` with `delivered_at < prediction_timestamp`).
3. **TreeSHAP Explainability:** Per-prediction native SHAP factor deltas + calibrated `P15–P85` delivery windows.
4. **Dynamic Delay Intelligence:** Threshold-gated operational bottleneck detection and filtered SQL analytics across zones, riders, peak hours, traffic, and slow kitchens.
5. **Geospatial Routing & Delivery Simulation:** OSRM / OpenRouteService street geometry + MapLibre GL JS & Turf.js animated route simulator (`SIMULATED DELIVERY`) with weather/roadblock overlays and dynamic disruption injection.
6. **Dynamic External Enrichment:** Open-Meteo current/forecast weather, OSRM routing, OpenFreeMap tiles, and optional TomTom Orbis Traffic Flow with transparent fallbacks (zero paid keys required).

---

## 3. Live Production Stack ([`docs/deployment.md`](./docs/deployment.md))

<img src="./docs/diagrams/07-deployment-architecture.svg" alt="DeliverIQ AI Deployment Architecture" width="880"/>

| Service | Host | Live URL | Responsibility |
|---|---|---|---|
| **Frontend SPA** | Firebase Hosting (Spark) | [`https://deliveriq-517801.web.app/`](https://deliveriq-517801.web.app/) | 8-tab React 19 logistics & route simulator dashboard |
| **Backend REST + SSE** | Render Free Docker Service | [`https://deliveriq-ai-api.onrender.com/`](https://deliveriq-ai-api.onrender.com/) | FastAPI serving CatBoost `v1.1.0`, TreeSHAP, SQL analytics, simulation |
| **OpenAPI Swagger** | Render FastAPI | [`https://deliveriq-ai-api.onrender.com/docs`](https://deliveriq-ai-api.onrender.com/docs) | Live endpoint explorer & validation schemas |
| **SQL Warehouse** | Neon Serverless PostgreSQL | Cloud SSL Pooler | `500,000` monthly partitioned order rows |

---

## 4. Team Contributions & File Ownership ([`CONTRIBUTION_MAP.md`](./CONTRIBUTION_MAP.md))

| Team Member | GitHub Account | Module Focus | Exact File Manifest |
|---|---|---|---|
| **Monish** *(Member 1)* | [`Monish-says`](https://github.com/Monish-says) | **ML & Data Engineering:** public/synthetic pipeline, canonical GEO-1 cleaning, PostgreSQL schema/partitioning/indexing, causal SQL window features, CatBoost & RF training, TreeSHAP, festival-shift eval, sealed-test predictions | [`MONISH_FILES.md`](./MONISH_FILES.md) *(55 files)* |
| **Dedeepya** *(Member 2)* | *To be invited via Collaborators* | **Application & Operations Intelligence:** FastAPI routers, Delay Intelligence threshold engine, city/zone filters, Open-Meteo/OSRM/MapLibre adapters, delivery simulator engine, React dashboard & workflow tests | [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md) *(73 files)* |
| **Shared Infrastructure** | Team Common | Common schemas (`app/schemas/`), settings (`app/core/`), root docs, Docker/deployment configs, `.github/pull_request_template.md` & conditional CI (`app/database/repository.py` & `app/ml/geo.py` documented shared contracts) | [`CONTRIBUTION_MAP.md`](./CONTRIBUTION_MAP.md) *(40 files)* |

---

## 5. System Architecture

```mermaid
flowchart LR
    DB[(PostgreSQL 500k<br/>12 Monthly Partitions)] <-->|Parameterized SQL| API[FastAPI Server<br/>CatBoost + TreeSHAP + Sim]
    EXT[Open-Meteo · OSRM<br/>OpenFreeMap · TomTom Opt] <-->|TTL Cache + Fallback| API
    API <-->|HTTPS JSON & SSE| UI[React + TypeScript SPA<br/>8 Operational Views]
```

Full module layout (combined platform architecture):
- `app/ml/` & `sql/` & `scripts/` & `artifacts/` & `benchmarks/` & `submissions/` → Monish (ML & Data Engineering)
- `app/api/` & `app/integrations/` & `app/simulation/` & `frontend/` → Dedeepya (Application & Operations Intelligence)
- `app/core/` & `app/schemas/` & `app/database/repository.py` & `Dockerfile` & `.github/workflows/ci.yml` → Shared Integration Layer

---

## 6. Dataset Engineering & Chronological Methodology ([`DATA.md`](./DATA.md))

| Subset | Records | Share | Date Span (`order_timestamp`) | Source Tag (`data_source`) |
|---|---:|---:|---|---|
| **Public Zomato Delivery Ops** | `38,129` | `7.63%` | `2022-02-11` → `2022-04-06` | `zomato_hf_allenborochin` (`MIT`, via Kaggle `saurabhbadole`) |
| **Seeded Stochastic Expansion** | `461,871` | `92.37%` | `2022-02-11` → `2023-01-31` | `deliveriq_synthetic_v1` (`--seed 42`, `is_synthetic=true`) |
| **Canonical Corpus** | **`500,000`** | **`100.0%`** | `12` Monthly Partitions | Stored in `historical_orders` (`fingerprint: 59027dc1225deb21`) |

- **Strictly Chronological Split (`data/metadata/split_manifest.json`):** `350,000` train (`70%`) → `75,000` validation (`15%`) → `75,000` sealed test (`15%`, targets physically isolated from training and tuning).
- **Leakage Controls (`app/ml/features.py`):** Excludes `835` public rows lacking prediction-point `Time_Orderd`, uses 32 pre-acceptance features only (`assert_no_leakage_columns()`), and separates `urbanization_category` from `canonical_city_name` & spatial `city_zone` across `22` cities (`110` zones).

---

## 7. Machine Learning Pipeline & Model Evaluation ([`docs/ml-methodology.md`](./docs/ml-methodology.md) · [`docs/evaluation.md`](./docs/evaluation.md))

<img src="./docs/diagrams/02-ml-pipeline.svg" alt="DeliverIQ AI ML Pipeline" width="880"/>

### Chronological Validation Comparison (`75,000` rows · `2022-10-10` → `2022-12-06`)

| Model | Validation MAE | RMSE | R² | Median AE | Within ±5 min | Within ±10 min | Train Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Naive Median Baseline (`30.0 min`)** | `11.461 min` | `15.336 min` | `-0.0427` | `9.000 min` | `29.27%` | `54.91%` | `0.01s` |
| **Random Forest (`n_estimators=80`)** | `3.845 min` | `5.016 min` | `0.8885` | `3.133 min` | `71.71%` | `95.52%` | `48.63s` |
| **CatBoost (`deliveriq-catboost-v1.1.0`)** | **`3.541 min`** | **`4.678 min`** | **`0.9030`** | **`2.861 min`** | **`75.52%`** | **`96.71%`** | `200.02s` |

- **Public Zomato Holdout Check (`26,690` train / `5,719` holdout):** CatBoost achieves **`3.811 min`** MAE (`R² = 0.7375`) vs **`7.771 min`** baseline.
- **Festival Distribution Shift (`artifacts/festival_shift_report.json`):** Normal validation MAE (`3.377 min`) shifts `+0.986 min` (`4.363 min`) on observed validation festivals and `+6.805 min` (`10.182 min`) under synthetic extreme festival congestion stress.

---

## 8. PostgreSQL Partitioning, SQL Features & Benchmarks ([`docs/sql-performance.md`](./docs/sql-performance.md))

<img src="./docs/diagrams/03-database-architecture.svg" alt="DeliverIQ AI PostgreSQL Architecture" width="880"/>

- **Event-Time Causal Windows (`sql/features.sql`):** Computes `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` over completed deliveries joined strictly via `cd.delivered_at < o.prediction_timestamp`, guaranteeing in-flight orders are never leaked.
- **Measured `EXPLAIN ANALYZE` Speedups (`benchmarks/explain_analyze_summary.json`):**

| Benchmark Query | Before Indexing | After Indexing | Speedup | Plan Evidence |
|---|---:|---:|---:|---|
| **Q1: Zone-Month SLA Rollup** | `31.93 ms` | `3.21 ms` | **`9.96x`** | Prunes 12/13 partitions → scans only `historical_orders_2022_10` |
| **Q2: Rider As-Of 20-Order Window** | `3,346.26 ms` | `1.61 ms` | **`2,082.30x`** | `Sort + Seq Scan` → `idx_orders_rider_deliv_ts` backward Index Scan |
| **Q3: Zone Prev-Hour Completed Lookup** | `130.62 ms` | `0.57 ms` | **`231.18x`** | Parallel `Seq Scan` → `idx_orders_zone_deliv_ts` Index Scan |

---

## 9. Operations Intelligence, External APIs & Simulation

- **Delay Intelligence:** Parameterized queries in `app/database/repository.py` evaluate zone SLA breach rates, traffic saturation, multi-order rider stacking, peak-hour gaps, and high-prep kitchens against configurable thresholds (`app/core/config.py`).
- **Delivery Simulator:** `SimulationStore` (TTL + LRU eviction) interpolates vehicle position along OSRM street GeoJSON polygons with SSE telemetry, animated weather/roadblock overlays, and explicit `SIMULATED DELIVERY` labeling.
- **External Integrations:** Open-Meteo weather, OSRM / OpenRouteService street geometry, OpenFreeMap vector tiles, and optional TomTom Orbis Traffic Flow (`Simulated` mode when unkeyed). *(Owned by Dedeepya — see [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md) for full details and live preview on `https://deliveriq-517801.web.app/`.)*

---

## 10. Installation, Reproduction & Testing

```powershell
# 1. Environment & PostgreSQL setup
git clone https://github.com/Monish-says/Deliveriq-ai.git
cd Deliveriq-ai
Copy-Item .env.example .env
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
docker compose up -d postgres

# 2. Reproduce 500k corpus, load DB, train model & validate predictions (Monish pipeline)
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
.venv\Scripts\python.exe scripts/train_model.py --seed 42
.venv\Scripts\python.exe scripts/generate_submission.py
.venv\Scripts\python.exe scripts/validate_submission.py

# 3. Run ML, Data & PostgreSQL automated tests
.venv\Scripts\python.exe -m pytest tests/test_data.py tests/test_ml.py tests/test_sql.py -v
```

*(Once Dedeepya's application modules in [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md) are merged, run `.venv\Scripts\python.exe -m pytest -v`, `uvicorn app.main:app`, and `cd frontend && npm install && npm test && npm run build`.)*

---

## 11. Documentation & Reference Links

- **Team & Ownership:** [`CONTRIBUTION_MAP.md`](./CONTRIBUTION_MAP.md) · [`MONISH_FILES.md`](./MONISH_FILES.md) · [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md) · [`DEDEEPIYA_ONBOARDING.md`](./DEDEEPIYA_ONBOARDING.md) · [`CONTRIBUTING.md`](./CONTRIBUTING.md) · [`AI_USAGE.md`](./AI_USAGE.md)
- **Data & ML Docs:** [`DATA.md`](./DATA.md) · [`docs/data-model.md`](./docs/data-model.md) · [`docs/data-provenance.md`](./docs/data-provenance.md) · [`docs/ml-methodology.md`](./docs/ml-methodology.md) · [`docs/evaluation.md`](./docs/evaluation.md) · [`docs/sql-feature-engineering.md`](./docs/sql-feature-engineering.md) · [`docs/sql-performance.md`](./docs/sql-performance.md)
- **Architecture & Operations:** [`docs/architecture.md`](./docs/architecture.md) · [`docs/deployment.md`](./docs/deployment.md) · [`docs/runbook.md`](./docs/runbook.md) · [`docs/limitations.md`](./docs/limitations.md) · [`LICENSE`](./LICENSE)

**Attributions:** Public Zomato Delivery Operations Dataset ([`allenborochin/zomato_delivery_EDA`](https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA) / Kaggle `saurabhbadole`, MIT License), Open-Meteo (CC BY 4.0), Project OSRM (BSD-2-Clause), and OpenFreeMap / OpenStreetMap contributors (ODbL).
