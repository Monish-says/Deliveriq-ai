# DeliverIQ AI — Deployment Architecture

DeliverIQ AI runs reproducibly locally via Python/Node or Docker Compose, and deploys live on a 100% free-tier multi-cloud stack without requiring paid billing cards.

![DeliverIQ AI Deployment Architecture](./diagrams/07-deployment-architecture.svg)

---

## 1. Live Production Stack

| Tier | Service | Target | Notes |
|---|---|---|---|
| **Frontend SPA** | **Firebase Hosting (Spark)** | [`https://deliveriq-517801.web.app/`](https://deliveriq-517801.web.app/) | Static Vite/React bundle built with `VITE_API_BASE_URL=https://deliveriq-ai-api.onrender.com` via `scripts/build_frontend_prod.ps1`. Configured in `firebase.json` & `.firebaserc`. |
| **Backend API + ML** | **Render Free Web Service** | [`https://deliveriq-ai-api.onrender.com/`](https://deliveriq-ai-api.onrender.com/) | Root `Dockerfile` built automatically from GitLab `main` commits (`render.yaml`, `autoDeployTrigger: commit`, `--workers 1` fitting inside `512 MB` RAM). |
| **SQL Warehouse** | **Neon Serverless PostgreSQL** | Cloud SSL Pooler (`Singapore AWS`) | Holds `500,000` rows across 12 monthly partitions (`seed_cloud_db.py`), connected cleanly over SSL with prepared statements disabled for PgBouncer compatibility (`database.py`). |
| **External APIs** | Open-Meteo, OSRM, OpenFreeMap | Server-side / MapLibre GL | Zero paid keys required; optional `OPENROUTESERVICE_API_KEY` & `TOMTOM_API_KEY` configured server-side in Render env vars. |

---

## 2. Preserving Render Auto-Deploy Alongside GitHub Collaboration

- **Primary Deploy Upstream (`origin`):** `https://gitlab.com/amrita-group9341751/deliveriq-ai.git` remains connected to Render Blueprint (`render.yaml`).
- **Team Submission Upstream (`github`):** `https://github.com/Monish-says/Deliveriq-ai.git` hosts the common repository, two-member review workflow (`MONISH_FILES.md` & `DEDEEPIYA_FILES.md`), and GitHub Actions CI (`.github/workflows/ci.yml`).
- When teammate pull requests are merged into GitHub `main`, sync cleanly to Render via:
  ```powershell
  git push github main
  git push origin main
  ```

---

## 3. Configuration & Secret Boundaries

- `.env`, PostgreSQL data (`.pgdata/`), `.firebase/` caches, `.venv/`, and `node_modules/` are ignored via `.gitignore`.
- `DATABASE_URL` and any optional API keys live exclusively in Render's server environment or local `.env` (never in `frontend/` or tracked Git files).
- Frontend production builds support Vercel cleanly (`frontend/vercel.json`) as an optional alternative to Firebase Hosting.
