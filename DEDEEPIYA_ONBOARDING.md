# Member 2 Integration Protocol — Application & Operations Intelligence

Target Shared Repository: [`https://github.com/Monish-says/Deliveriq-ai`](https://github.com/Monish-says/Deliveriq-ai)

The initial `main` branch contains **Monish's Machine Learning and Data Engineering modules** alongside shared project configuration, schemas, CI workflows, and core architecture documentation. The Application and Operations Intelligence modules (`app/api/`, `app/integrations/`, `app/simulation/`, `frontend/`, simulation/operations documentation, UI screenshots, and corresponding test suites cataloged in [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md)) are reserved for independent verification, branching, and Pull Request integration under Member 2's GitHub identity.

---

## Step-by-Step Contribution Workflow

1. **Sign into Your Own GitHub Account**
   - Log into GitHub with your own personal account and wait for Monish (`Monish-says`) to send your collaborator invitation under **Repository Settings → Collaborators**.
   - Accept the collaborator invite email or notification on GitHub.

2. **Clone the Shared Repository**
   ```bash
   git clone https://github.com/Monish-says/Deliveriq-ai.git
   cd Deliveriq-ai
   ```

3. **Configure Your Own Git Author Identity**
   ```bash
   git config user.name "Dedeepya"
   git config user.email "your-github-email@example.com"
   ```

4. **Create a Feature Branch for Your Modules**
   ```bash
   git checkout -b feat/app-ops-simulation
   ```

5. **Review the Local Application Reference & Shared Contracts**
   - Review `app/schemas/` (common Pydantic DTOs), `app/core/config.py` (settings & threshold defaults), `app/ml/inference.py` (`ModelInferenceService`), and `app/database/repository.py` (`PG_TRAINING_FEATURE_COLUMNS` vs analytics query slice).
   - Add or refine your assigned files listed in [`DEDEEPIYA_FILES.md`](./DEDEEPIYA_FILES.md):
     - FastAPI server & routers (`app/main.py`, `app/api/*`)
     - External adapters (`app/integrations/*`: Open-Meteo, OSRM / OpenRouteService, TomTom fallback, MapLibre style probe)
     - Delivery simulation engine (`app/simulation/engine.py`)
     - Analytics queries & dynamic threshold recommendations (`app/database/repository.py`)
     - React + TypeScript frontend (`frontend/`)
     - Operations, API & simulation docs (`docs/api-reference.md`, `docs/delay-intelligence.md`, `docs/delivery-simulation.md`, `docs/operations-recommendations.md`) and diagrams/screenshots

6. **Verify Automated Tests Before Pushing**
   ```powershell
   # Backend API, simulation, ML & SQL tests
   .venv\Scripts\python.exe -m pytest -v

   # Frontend Vitest, TypeScript strict check & Vite build
   cd frontend
   npm install
   npm test -- --run
   npm run build
   ```

7. **Commit & Push Under Your Own Identity, Then Open a Pull Request**
   ```bash
   git add app/ frontend/ docs/ tests/
   git commit -m "feat(app): add FastAPI routers, Delay Intelligence analytics, and MapLibre delivery simulator"
   git push -u origin feat/app-ops-simulation
   ```
   - Open a **Pull Request → `main`** on GitHub so `.github/workflows/ci.yml` executes the full Python Pytest + Node Vitest/TypeScript build suite cleanly before merging.
