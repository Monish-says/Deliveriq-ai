# DeliverIQ AI — Operations Runbook

## Prerequisites
- Python 3.10+ (tested on Python 3.12 via `uv`)
- Node.js 20+ & npm (tested on Node 24.4)
- PostgreSQL 17 (either via Docker Compose or local PostgreSQL 17 binaries)

## Step-by-Step Local Execution

### 1. Configure Environment
```powershell
Copy-Item .env.example .env
```
Adjust PostgreSQL or optional API keys (`OPENROUTESERVICE_API_KEY`, `TOMTOM_API_KEY`) in `.env` if desired. Core functionality runs without paid API keys.

### 2. Python Dependencies
```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### 3. Data Pipeline (500,000 Canonical Orders)
```powershell
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
```
For faster development iteration (~50,000 rows), pass `--scale dev`.

### 4. Model Training & Sealed-Test Submission
```powershell
.venv\Scripts\python.exe scripts/train_model.py --seed 42
.venv\Scripts\python.exe scripts/generate_submission.py
.venv\Scripts\python.exe scripts/validate_submission.py
```

### 5. PostgreSQL Setup, Loading & Benchmarks
Start PostgreSQL (`docker compose up -d postgres` or local PostgreSQL 17 on port `5433`), then load data and run `EXPLAIN ANALYZE` benchmarks:
```powershell
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
.venv\Scripts\python.exe scripts/run_db_benchmarks.py
```

### 6. Start Backend & Frontend
Backend (FastAPI on port `8000`):
```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Frontend (Vite React on port `5173`):
```powershell
cd frontend
npm install
npm run dev
```

### 7. Docker Compose Startup (All Services)
```powershell
docker compose up --build
```

### 8. Streamlit Community Cloud Deployment (`streamlit_app.py`)
Run the Streamlit frontend locally:
```powershell
.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```
To deploy cleanly on **Streamlit Community Cloud** (`https://share.streamlit.io`):
1. Push `deliveriq-ai` to a GitHub repository (`artifacts/model_bundle.joblib`, `data/metadata/pg_analytics_snapshot.json`, and `packages.txt` with `libgomp1` for Linux CatBoost OpenMP are included for zero-DB startup).
2. Create a new Streamlit Cloud app pointing to Main file `streamlit_app.py` with **Python 3.12**.
3. Optional: add `DATABASE_URL` (e.g., Neon / Aiven / Supabase PostgreSQL) under **App Settings -> Secrets** to switch from the verified `500,000`-row snapshot to live SQL querying.

### 9. Hugging Face Spaces Deployment (No GitHub Required)
Generate the self-contained Docker SDK upload bundle (~1.6 MB) in `hf_space_bundle/`:
```powershell
.venv\Scripts\python.exe scripts/prepare_hf_bundle.py
```
Then deploy directly to **Hugging Face Spaces** (`https://huggingface.co/spaces`) without GitHub using a Hugging Face **Write** token (`https://huggingface.co/settings/tokens`):
```powershell
.venv\Scripts\python.exe scripts/deploy_hf_space.py
```
*(Or create a **Docker -> Blank** Space on `huggingface.co/new-space` and upload `hf_space_bundle/` contents manually.)*

### 10. 100% Free Multi-Service Cloud Stack (No Billing Card Required)
- **PostgreSQL (`Neon` or `Aiven` 1 GB Free Tier, $0):** Full `500,000`-row DB measures `769 MB` (`<= 1 GB` free quota). Seed from local Parquet via:
  ```powershell
  .venv\Scripts\python.exe scripts/seed_cloud_db.py --database-url "<NEON_OR_AIVEN_SSL_URI>"
  ```
- **Backend API (`Render` Free Web Service, 512 MB RAM, $0):** Defined in `render.yaml` using root `Dockerfile` (`--workers 1`, measured `~245 MB` RSS, CORS configured for Firebase Hosting `deliveriq-517801` & Vercel previews). Set `DATABASE_URL` in Render environment variables.
- **Frontend SPA (`Firebase Hosting Spark` for `deliveriq-517801` or `Vercel`, $0):** Configured in `firebase.json`, `.firebaserc`, and `frontend/vercel.json`:
  ```powershell
  .\scripts\build_frontend_prod.ps1 -ApiBaseUrl "https://<your-render-service>.onrender.com"
  npx --yes firebase-tools deploy --only hosting --project deliveriq-517801
  ```

## Single Automated Test Command
Backend, Data, ML, SQL, and Simulation tests:
```powershell
.venv\Scripts\python.exe -m pytest
```
Frontend unit tests and production build check:
```powershell
cd frontend && npm test && npm run build
```

## Troubleshooting
- **503 on `/api/v1/predict`:** Run `scripts/train_model.py` so `artifacts/model_bundle.joblib` exists.
- **503 on `/api/v1/analytics/*`:** Ensure PostgreSQL is running on `POSTGRES_PORT` (`5433`) and `scripts/load_database.py` has completed.
- **OSRM / Open-Meteo unreachable:** The API automatically falls back to labeled street-grid / weather fallbacks without crashing. Check `/api/v1/integrations/status` for real component state.
- **Map style unreachable:** MapLibre automatically switches to OpenStreetMap raster tiles (`FALLBACK_RASTER_STYLE`) on style error.
