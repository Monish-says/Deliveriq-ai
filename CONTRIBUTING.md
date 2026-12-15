# Development & Contribution Guide

## Engineering Guidelines

1. **Prediction-Point Feature Boundary:** Do not include post-acceptance fields (`actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, `actual_delivery_time_min`) in model features or inference payloads.
2. **Holdout Isolation:** Keep `data/processed/sealed_test_labels.parquet` and PostgreSQL `split='sealed_test'` targets excluded from model training and hyperparameter tuning.
3. **Source Labeling:** Keep simulated traffic, fallback route grids, and interpolated courier positions clearly marked (`is_live_data`, `is_fallback_geometry`, `SIMULATED DELIVERY`).
4. **SQL & Secret Hygiene:** Use parameterized `psycopg` placeholders (`%(name)s`) for all SQL queries, and never commit `.env` files, database URLs with credentials, or API keys.

---

## Local Setup

```bash
git clone https://github.com/Monish-says/Deliveriq-ai.git
cd Deliveriq-ai

git config user.name "Your Name"
git config user.email "your-github-email@example.com"

cp .env.example .env
```

### Python & PostgreSQL 17
```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

docker compose up -d postgres
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
```

### FastAPI & React Dev Servers
```powershell
# Backend (http://localhost:8000)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

---

## Verification Before Opening a Pull Request

```powershell
# Python tests
.venv\Scripts\python.exe -m pytest -v

# Sealed-test CSV check
.venv\Scripts\python.exe scripts/validate_submission.py

# Frontend unit tests and TypeScript production build
cd frontend ; npm test -- --run ; npm run build
```

## Branch & PR Workflow

1. Create a feature branch from `main` (`git checkout -b feat/module-name`).
2. Keep changes scoped to your module boundaries in [`CONTRIBUTION_MAP.md`](./CONTRIBUTION_MAP.md); when updating shared `app/database/repository.py`, preserve existing training extraction methods alongside analytics queries.
3. Push the branch under your GitHub account and open a Pull Request against `main`. Ensure GitHub Actions CI passes before merging.
