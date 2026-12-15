# DeliverIQ AI — System Architecture

## Architectural Pattern: Modular Monolith

DeliverIQ AI uses a cleanly separated **modular monolithic architecture** designed for deterministic CPU inference, high-throughput SQL analytics over `500,000` partitioned historical records, and low-latency geospatial simulation.

![DeliverIQ AI Overall System Architecture](./diagrams/01-system-architecture.svg)

```mermaid
flowchart TB
    subgraph Data["Offline Data & ML Pipeline"]
        ZOM[Public Zomato CSV<br/>38,129 valid rows] --> PREP[scripts/prepare_data.py<br/>GEO-1 + Causal Sweep + 70/15/15 Split]
        SYN[scripts/generate_data.py<br/>461,871 seeded synthetic rows] --> PREP
        PREP --> PG[(PostgreSQL 17/18<br/>500k Partitioned Orders)]
        PG --> TRAIN[app/ml/train.py<br/>Median / RF / CatBoost]
        TRAIN --> BUNDLE[artifacts/model_bundle.joblib<br/>deliveriq-catboost-v1.1.0]
    end

    subgraph API["FastAPI Serving Layer (app/main.py)"]
        GW[REST + SSE Endpoints<br/>/health · /version · /api/v1/*]
        INF[CatBoost Inference<br/>& Exact TreeSHAP]
        OPS[Dynamic Delay Intelligence<br/>& Threshold Evaluator]
        SIM[SimulationStore &<br/>Polyline Engine]
        EXT[Adapters: Open-Meteo,<br/>OSRM / ORS, TomTom]
        GW --> INF --> BUNDLE
        GW --> OPS --> PG
        GW --> SIM --> EXT
    end

    subgraph UI["React + TypeScript SPA (frontend/)"]
        TABS[8 Interactive Operational Views<br/>Recharts · MapLibre GL JS · Turf.js]
    end

    UI <-->|HTTPS JSON + SSE| GW
```

---

## Core Subsystems

1. **Data & Causal Feature Pipeline (`scripts/`, `app/ml/features.py`):** Combines MIT-licensed Zomato operations records (`allenborochin/zomato_delivery_EDA`) with seeded stochastic data (`500,000` total rows), enforces GEO-1 canonical city/urbanization separation (`app/ml/geo.py`), guarantees strictly pre-acceptance features, and splits chronologically (`350k` train / `75k` val / `75k` sealed test).
2. **Classical ML & TreeSHAP Engine (`app/ml/`):** Trains Naive Median Baseline (`11.461 min` MAE), Random Forest (`3.845 min` MAE), and CatBoost (`3.541 min` MAE), plus exact per-prediction TreeSHAP attributions and empirical residual bands. See [ml-methodology.md](./ml-methodology.md).
3. **PostgreSQL Data Warehouse (`sql/`, `app/database/`):** Monthly range-partitioned `historical_orders` linked via foreign keys to normalized city-zone, restaurant, and rider dimensions, accelerated with 5 indexes (`2,082.30x` as-of speedup). See [sql-performance.md](./sql-performance.md).
4. **Delay Intelligence & Simulation (`app/database/repository.py`, `app/simulation/engine.py`):** Threshold-gated operational bottleneck detection paired with interactive MapLibre GL JS street-route simulation (`SIMULATED DELIVERY`). See [delay-intelligence.md](./delay-intelligence.md) and [delivery-simulation.md](./delivery-simulation.md).
