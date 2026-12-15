

# DeliverIQ AI

**Food Delivery Duration Prediction, Operational Delay Analytics, and Route Simulation**

<a href="https://deliveriq-517801.web.app/"><img src="https://img.shields.io/badge/Live%20Demo-deliveriq--517801.web.app-brightgreen?style=for-the-badge" alt="Live Demo"></a>

<a href="./.github/workflows/ci.yml"><img src="https://img.shields.io/badge/CI-GitHub_Actions-2088FF?logo=github-actions&logoColor=white" alt="CI"></a>
<a href="./requirements.txt"><img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python"></a>
<a href="./docs/architecture.md"><img src="https://img.shields.io/badge/FastAPI-0.168-009688?logo=fastapi&logoColor=white" alt="FastAPI"></a>
<a href="./sql/schema.sql"><img src="https://img.shields.io/badge/PostgreSQL-17_%2F_18-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL"></a>
<a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>

**ValueHealth AI Internship Hackathon — Track B (Food Delivery Time Prediction, Classical ML)**

[**Live Web App**](https://deliveriq-517801.web.app/) ·
[**Live API Docs**](https://deliveriq-ai-api.onrender.com/docs) ·
[**Architecture**](./docs/architecture.md) ·
[**Evaluation**](./docs/evaluation.md) ·
[**Module Ownership**](./CONTRIBUTION_MAP.md)

</div>

---

## Table of Contents

1. [Overview](#overview)
2. [Application Screenshots](#application-screenshots)
3. [Live Deployment](#live-deployment)
4. [Technology Stack](#technology-stack)
5. [System Architecture](#system-architecture)
6. [Dataset & Temporal Split](#dataset--temporal-split)
7. [Machine Learning Results](#machine-learning-results)
8. [PostgreSQL Schema, SQL Window Features & Benchmarks](#postgresql-schema-sql-window-features--benchmarks)
9. [Local Setup & Execution](#local-setup--execution)
10. [Team & Module Ownership](#team--module-ownership)
11. [Known Limitations & Credits](#known-limitations--credits)

---

## Overview

DeliverIQ AI predicts end-to-end food delivery time at the moment of order acceptance (`prediction_timestamp`), explains per-order drivers with exact TreeSHAP values, analyzes historical bottlenecks across 500,000 partitioned PostgreSQL records, and simulates courier routes on real road networks.

### Problem & Engineering Scope

- **Leakage-Safe ETA Regression:** Predicts total delivery minutes using only variables known at order acceptance, excluding post-acceptance pickup timestamps, actual preparation time, and in-flight orders.
- **Event-Time SQL Feature Engineering:** Computes trailing 20-order courier averages (`ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING`) and previous-hour zone completion metrics strictly over orders where `delivered_at < prediction_timestamp`.
- **Distribution-Shift Diagnostics:** Evaluates prediction error drift between normal operating conditions and high-congestion festival periods without touching the sealed test holdout.
- **Operations & Route Simulation:** Pairs filtered SQL delay analytics with an interactive MapLibre GL JS + OSRM street-network simulator (`SIMULATED DELIVERY`).

---

## Application Screenshots

<p align="center">Screenshots of the deployed application at <a href="https://deliveriq-517801.web.app/">deliveriq-517801.web.app</a></p>

<p align="center">
  <b>Overview</b><br/>
  <img src="./docs/screenshots/overview.png" alt="Overview" width="880"/>
</p>

<p align="center">
  <b>Delivery Prediction</b><br/>
  <img src="./docs/screenshots/delivery-preddiction.jpeg" alt="Delivery Prediction" width="880"/>
</p>

<p align="center">
  <b>Data Intelligence</b><br/>
  <img src="./docs/screenshots/dataintelligence.jpeg" alt="Data Intelligence" width="880"/>
</p>

<p align="center">
  <b>Model Performance</b><br/>
  <img src="./docs/screenshots/model-performance.png" alt="Model Performance" width="880"/>
</p>

<p align="center">
  <b>Festival Impact</b><br/>
  <img src="./docs/screenshots/festival-impact.png" alt="Festival Impact" width="880"/>
</p>

<p align="center">
  <b>Live Route Simulator</b><br/>
  <img src="./docs/screenshots/live-simulator.png" alt="Live Route Simulator" width="880"/>
</p>

---

## Live Deployment
<div align="center">

<img src="./docs/diagrams/01-system-architecture.svg" alt="DeliverIQ AI System Architecture" width="920"/>

<p align="center">
  <img src="./docs/diagrams/07-deployment-architecture.svg" alt="DeliverIQ AI Deployment Architecture" width="880"/>
</p>

| Component             | Platform           | Live Endpoint                                                                         |
|-----------------------|--------------------|---------------------------------------------------------------------------------------|
| **Web Frontend**      | Firebase Hosting   | [`https://deliveriq-517801.web.app/`](https://deliveriq-517801.web.app/)              |
| **REST + SSE API**    | Render (Docker)    | [`https://deliveriq-ai-api.onrender.com/`](https://deliveriq-ai-api.onrender.com/)    |
| **OpenAPI Reference** | FastAPI Swagger    | [`https://deliveriq-ai-api.onrender.com/docs`](https://deliveriq-ai-api.onrender.com/docs) |
| **Database**          | Neon PostgreSQL    | `500,000` partitioned historical order records (SSL pooler)                           |

---

## Technology Stack

| Layer                 | Tools                                                                                                   |
|-----------------------|---------------------------------------------------------------------------------------------------------|
| **ML & Data**         | Python 3.12, Pandas, NumPy, Scikit-learn, CatBoost (`1.2.10`), `shap` (TreeSHAP)                        |
| **Database**         | PostgreSQL 17 / 18, Monthly Range Partitioning, Window Functions, B-tree & BRIN Indexes, `psycopg3`     |
| **Backend**           | FastAPI, Uvicorn, Pydantic v2, `httpx`, Server-Sent Events (SSE)                                        |
| **Frontend & Maps**   | React 19, TypeScript, Vite, Tailwind CSS, Recharts, MapLibre GL JS, Turf.js                             |
| **External APIs**     | Open-Meteo (weather), OSRM / OpenRouteService (road routing), OpenFreeMap tiles, optional TomTom Traffic |
| **Testing & Ops**     | Pytest, Vitest, Docker, Docker Compose, GitHub Actions                                                  |

---

## System Architecture

```mermaid
flowchart LR
    DB[(PostgreSQL 500k<br/>12 Monthly Partitions)] <-->|Parameterized SQL| API[FastAPI Backend<br/>CatBoost + TreeSHAP + Simulator]
    EXT[Open-Meteo · OSRM<br/>OpenFreeMap · TomTom Opt] <-->|TTL Cache + Fallback| API
    API <-->|HTTPS JSON & SSE| UI[React + TypeScript App<br/>Analytics & MapLibre Views]
```

### Repository Layout

```
deliveriq-ai/
├── app/
│   ├── core/            # Environment config, logging, version metadata
│   ├── database/        # psycopg3 connection pool & parameterized SQL queries
│   ├── ml/              # Leakage checks, geographic normalization, training, TreeSHAP, inference
│   ├── schemas/         # Pydantic request/response schemas
│   ├── api/             # FastAPI REST & SSE routers
│   ├── integrations/    # Open-Meteo, OSRM/ORS, TomTom, and tile probes
│   └── simulation/      # Polyline route interpolation & disruption state engine
├── sql/                 # Partitioned schema, causal window queries, indexes, benchmarks
├── scripts/             # Data ingestion, synthetic generator, DB loader, training, submission validator
├── frontend/            # React + TypeScript + Vite dashboard and MapLibre route simulator
├── artifacts/           # Serialized model_bundle.joblib (v1.1.0) and evaluation JSONs
├── benchmarks/          # Before/after EXPLAIN ANALYZE PostgreSQL plan outputs
├── submissions/         # 75,000-row sealed_test_predictions.csv
├── docs/                # Technical documentation, SVG diagrams and screenshots
└── tests/               # Pytest suite covering data, ML leakage, SQL, API, and simulation
```

---

## Dataset & Temporal Split

Full details: [`DATA.md`](./DATA.md)

| Subset                    |       Rows |   Share | Date Window (`order_timestamp`) | Source Tag                                                                 |
|---------------------------|-----------:|--------:|---------------------------------|----------------------------------------------------------------------------|
| **Public Zomato Records** |   `38,129` | `7.63%` | `2022-02-11` → `2022-04-06`     | `zomato_hf_allenborochin` (`MIT`, via Kaggle `saurabhbadole`)              |
| **Synthetic Expansion**   |  `461,871` | `92.37%` | `2022-02-11` → `2023-01-31`    | `deliveriq_synthetic_v1` (`--seed 42`, `is_synthetic=true`)                |
| **Combined Warehouse**    | **`500,000`** | **`100.0%`** | `12` Monthly Partitions    | `historical_orders` (`fingerprint: 59027dc1225deb21`)                      |

- **Cleaning & Normalization:** Dropped `835` public records missing order-placement `Time_Orderd` (rather than back-computing from pickup time), parsed `3,510` Excel day-fraction timestamps, mapped `multiple_deliveries + 1` to `active_rider_orders`, and separated `urbanization_category` (`Metropolitan`, `Urban`, `Semi-Urban`) from `22` canonical cities and `110` spatial delivery zones (`app/ml/geo.py`).
- **Chronological Split (`data/metadata/split_manifest.json`):**
  - **Train (`70%`):** `350,000` orders (`2022-02-11` → `2022-10-10`)
  - **Validation (`15%`):** `75,000` orders (`2022-10-10` → `2022-12-06`)
  - **Sealed Test (`15%`):** `75,000` orders (`2022-12-06` → `2023-01-31`, target labels kept isolated from training and model selection)

---

## Machine Learning Results

Full details: [`docs/ml-methodology.md`](./docs/ml-methodology.md) · [`docs/evaluation.md`](./docs/evaluation.md)

<p align="center">
  <img src="./docs/diagrams/02-ml-pipeline.svg" alt="DeliverIQ AI ML Pipeline" width="880"/>
</p>

Models train directly from PostgreSQL (`split IN ('train', 'val')`) over **32 pre-acceptance features** checked by `assert_no_leakage_columns()`.

### Validation Set Comparison (`75,000` orders)

| Model                                      | Validation MAE |       RMSE |       R² |  Median AE | Within ±5 min | Within ±10 min |  Fit Time |
|--------------------------------------------|---------------:|-----------:|---------:|-----------:|--------------:|---------------:|----------:|
| **Naive Median Baseline (`30.0 min`)**     |   `11.461 min` | `15.336 min` | `-0.0427` | `9.000 min` |      `29.27%` |       `54.91%` |   `0.01s` |
| **Random Forest (`n_estimators=80`)**      |    `3.845 min` |  `5.016 min` |  `0.8885` | `3.133 min` |      `71.71%` |       `95.52%` |  `48.63s` |
| **CatBoost (`deliveriq-catboost-v1.1.0`)** |  **`3.541 min`** | **`4.678 min`** | **`0.9030`** | **`2.861 min`** | **`75.52%`** | **`96.71%`** | `200.02s` |

- **Public Zomato Chronological Holdout (`26,690` train / `5,719` holdout):** CatBoost reaches **`3.811 min`** MAE (`R² = 0.7375`) vs **`7.771 min`** median baseline.
- **Festival Distribution Shift (`artifacts/festival_shift_report.json`):** Validation MAE moves from `3.377 min` (normal conditions) to `4.363 min` on observed validation festivals (`+0.986 min`) and `10.182 min` (`+6.805 min`) under synthetic severe festival congestion stress.

---

## PostgreSQL Schema, SQL Window Features & Benchmarks

Full details: [`docs/sql-performance.md`](./docs/sql-performance.md)

<p align="center">
  <img src="./docs/diagrams/03-database-architecture.svg" alt="DeliverIQ AI PostgreSQL Architecture" width="880"/>
</p>

- **Schema & Partitioning (`sql/schema.sql`):** `historical_orders` is partitioned by month (`PARTITION BY RANGE (order_timestamp)`) across 12 monthly tables (`2022_02`..`2023_01`) plus `default`, with foreign keys to `city_zones_ref`, `restaurants_ref`, and `riders_ref`.
- **Causal Window Features (`sql/features.sql`):** Pairs `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` with a `LATERAL` join enforcing `cd.delivered_at < o.prediction_timestamp`, so orders still in transit at prediction time cannot leak into historical averages.
- **`EXPLAIN ANALYZE` Index Benchmarks (`500,000` rows · `benchmarks/explain_analyze_summary.json`):**

| Query                              |   Pre-Index | Post-Index |      Speedup | Execution Plan Change                                                                 |
|------------------------------------|------------:|-----------:|-------------:|---------------------------------------------------------------------------------------|
| **Q1: Zone-Month SLA Rollup**      |  `31.93 ms` |  `3.21 ms` |    **`9.96x`** | Partition pruning (`1/13` partitions: `historical_orders_2022_10`) + Bitmap Index Scan |
| **Q2: Rider As-Of 20-Order History** | `3,346.26 ms` |  `1.61 ms` | **`2,082.30x`** | Full `Sort + Seq Scan` → backward Index Scan (`idx_orders_rider_deliv_ts`)            |
| **Q3: Zone Prev-Hour Lookup**      | `130.62 ms` |  `0.57 ms` |  **`231.18x`** | Parallel `Seq Scan` → Index Scan (`idx_orders_zone_deliv_ts`)                          |

---

## Local Setup & Execution

### 1. Clone and Install

```powershell
git clone https://github.com/Monish-says/Deliveriq-ai.git
cd Deliveriq-ai
Copy-Item .env.example .env
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### 2. Build Data, Load Database, Train & Validate

```powershell
docker compose up -d postgres
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
.venv\Scripts\python.exe scripts/train_model.py --seed 42
.venv\Scripts\python.exe scripts/generate_submission.py
.venv\Scripts\python.exe scripts/validate_submission.py
```

### 3. Start Backend (port 8000) and Frontend (port 5173)

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
cd frontend ; npm install ; npm run dev
```

### Running Tests

```powershell
# Python test suite (data, ML leakage, PostgreSQL SQL, API, simulation)
.venv\Scripts\python.exe -m pytest -v

# Validate 75,000-row sealed test submission CSV
.venv\Scripts\python.exe scripts/validate_submission.py

# Frontend unit tests and production build
cd frontend ; npm test -- --run ; npm run build
```

---

## Team & Module Ownership

Full details: [`CONTRIBUTION_MAP.md`](./CONTRIBUTION_MAP.md)

| Member                                                  | Area                                    | Owned Components |
|---------------------------------------------------------|-----------------------------------------|------------------|
| **Monish** ([`@Monish-says`](https://github.com/Monish-says)) | **Machine Learning & Data Engineering** | Public/synthetic data pipeline (`scripts/`), geographic normalization (`app/ml/geo.py`), PostgreSQL partitioned schema, causal SQL windows & `EXPLAIN ANALYZE` benchmarks (`sql/`, `benchmarks/`), CatBoost/RF training & TreeSHAP (`app/ml/`, `artifacts/`), sealed-test predictions (`submissions/`), and data/ML/SQL tests (`tests/test_data.py`, `test_ml.py`, `test_sql.py`) |
| **Dedeepya**                                            | **Application & Operations Intelligence** | FastAPI routers (`app/main.py`, `app/api/`), threshold-based Delay Intelligence & filtered zone/rider analytics (`app/database/repository.py`), Open-Meteo/OSRM/MapLibre adapters (`app/integrations/`), route simulation engine (`app/simulation/`), React + TypeScript dashboard (`frontend/`), and API/simulation/UI tests |

---

## Known Limitations & Credits

Full details: [`docs/limitations.md`](./docs/limitations.md)

- **Public vs Synthetic Dates:** Public Zomato observations end on `2022-04-06`; later monthly partitions (`2022-05`–`2023-01`) use seeded synthetic orders (`is_synthetic=true`), so chronological validation and public-only holdout accuracy are reported separately in [`docs/evaluation.md`](./docs/evaluation.md).
- **Simulated Telemetry:** Map rider motion interpolates along returned OSRM street geometry (`SIMULATED DELIVERY`, not live courier GPS), and traffic defaults to scenario mode unless `TOMTOM_API_KEY` is set.
- **Data & Service Credits:** Public Zomato Delivery Operations Dataset ([`allenborochin/zomato_delivery_EDA`](https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA) / Kaggle `saurabhbadole`, MIT License), Open-Meteo (CC BY 4.0), Project OSRM (BSD-2-Clause), and OpenFreeMap / OpenStreetMap contributors (ODbL).
