# DeliverIQ AI — Deployment Architecture

DeliverIQ AI runs locally via Python/Node or Docker Compose, and deploys on a free-tier cloud stack using Firebase Hosting, Render, and Neon PostgreSQL.

![DeliverIQ AI Deployment Architecture](./diagrams/07-deployment-architecture.svg)

---

## 1. Production Services

| Tier | Service | Live URL / Endpoint | Configuration |
|---|---|---|---|
| **Web Frontend** | **Firebase Hosting** | [`https://deliveriq-517801.web.app/`](https://deliveriq-517801.web.app/) | Static Vite/React bundle built with `VITE_API_BASE_URL=https://deliveriq-ai-api.onrender.com` (`firebase.json`, `.firebaserc`). |
| **Backend API + ML** | **Render Web Service** | [`https://deliveriq-ai-api.onrender.com/`](https://deliveriq-ai-api.onrender.com/) | Root `Dockerfile` (`render.yaml`, `--workers 1` within `512 MB` RAM, serving FastAPI + `deliveriq-catboost-v1.1.0`). |
| **Database** | **Neon PostgreSQL** | Cloud SSL Pooler (`Singapore AWS`) | `500,000` rows across 12 monthly partitions (`scripts/seed_cloud_db.py`), connected over SSL with prepared statements disabled for PgBouncer compatibility (`app/database/connection.py`). |
| **External APIs** | Open-Meteo, OSRM, OpenFreeMap | Server-side / MapLibre GL | No paid keys required; optional `OPENROUTESERVICE_API_KEY` and `TOMTOM_API_KEY` read from server environment variables. |

---

## 2. CI & Environment Isolation

- **Continuous Integration (`.github/workflows/ci.yml`):** Validates PostgreSQL 17 schema creation, causal SQL window queries, ML/data tests, and frontend TypeScript/Vitest builds on pushes and pull requests targeting `main`.
- **Credential Boundaries:** `.env`, local PostgreSQL data (`.pgdata/`), `.firebase/` caches, `.venv/`, and `node_modules/` are excluded via `.gitignore`. `DATABASE_URL` and any optional API keys live strictly in server environment variables and are never exposed to client JavaScript.
