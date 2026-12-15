# Contributor Standards & Integration Workflow

This document defines the technical standards, environment setup, and review workflow for **DeliverIQ AI** ([`https://github.com/Monish-says/Deliveriq-ai`](https://github.com/Monish-says/Deliveriq-ai)) across **Monish's Machine Learning and Data Engineering** modules ([`MONISH_FILES.md`](./MONISH_FILES.md)) and **Dedeepya's Application and Operations Intelligence** modules ([`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md), [`DEDEEPIYA_ONBOARDING.md`](./DEDEEPIYA_ONBOARDING.md)).

---

## 1. Non-Negotiable Engineering Rules

1. **Zero Target Leakage:** Never pass post-prediction outcomes (`actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, `actual_delivery_time_min`) into feature pipelines or inference requests.
2. **Sealed-Test Integrity:** Never load `data/processed/sealed_test_labels.parquet` or PostgreSQL `split='sealed_test'` targets inside training, hyperparameter search, or model selection code.
3. **Honest Telemetry:** Never present simulated traffic, fallback coordinates, or rule-adjusted ETA as real-time GPS or live API telemetry. Preserve `is_live_data`, `is_fallback_geometry`, `is_synthetic`, and `SIMULATED DELIVERY`.
4. **Parameterized SQL & No Committed Secrets:** Use parameterized psycopg placeholders (`%(param)s`) everywhere in `app/database/`. Never commit `.env`, database URIs with passwords, or personal API tokens.

---

## 2. Clone & Local Environment Setup

```bash
# Clone the shared GitHub repository
git clone https://github.com/Monish-says/Deliveriq-ai.git
cd Deliveriq-ai

# Configure personal Git authorship for commits (each team member uses their own account)
git config user.name "Your Full Name"
git config user.email "your-github-email@example.com"

# Copy environment template
cp .env.example .env
```

### Python Backend & ML Environment (`uv` / Python 3.12)
```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
```

### PostgreSQL 17 Database Setup
Start PostgreSQL using Docker Compose (or configure local PostgreSQL 17 on port `5433` matching `.env`):
```powershell
docker compose up -d postgres
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
```

### Start FastAPI Backend & React Frontend (Once `DEDEEPIYA_FILES.md` Modules Are Merged)
```powershell
# Terminal 1: FastAPI (http://localhost:8000 · Swagger: /docs)
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2: React + TypeScript + Vite (http://localhost:5173)
cd frontend
npm install
npm run dev
```

---

## 3. Running Automated Checks Before Committing

```powershell
# Data, ML leakage, and SQL window tests (Monish's suite)
.venv\Scripts\python.exe -m pytest tests/test_data.py tests/test_ml.py tests/test_sql.py -v

# Full backend + API + simulation tests (after Dedeepya merges application modules)
.venv\Scripts\python.exe -m pytest -v

# Sealed-test submission integrity verification
.venv\Scripts\python.exe scripts/validate_submission.py

# Frontend unit tests & build (after Dedeepya merges frontend/)
cd frontend ; npm test -- --run ; npm run build
```

---

## 4. Branch & Pull Request Workflow

1. Sync `main` and create a scoped branch matching your ownership module (`MONISH_FILES.md` or `DEDEEPIYA_FILES.md`):
   ```bash
   git checkout main
   git pull origin main
   git checkout -b feat/your-module-change
   ```
2. Implement changes cleanly without altering the other contributor's module contracts unexpectedly.
3. Commit with your own Git identity and push to your feature branch:
   ```bash
   git add <changed-files>
   git commit -m "feat(scope): clear summary of change"
   git push -u origin feat/your-module-change
   ```
4. Open a Pull Request targeting `main` on GitHub so CI (`.github/workflows/ci.yml`) validates changes before merging.
5. Once reviewed and merged into GitHub `main`, live production updates can be synchronized with the Render GitLab deployment remote separately.
