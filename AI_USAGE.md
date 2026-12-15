# AI Development Tools & Verification Log (`AI_USAGE.md`)

## AI Tooling Used
- **Antigravity Coding Assistant (Gemini):** Used for scaffolding the modular Python/FastAPI/React/SQL project structure, drafting data processing and simulation modules, writing automated test suites, and diagnosing execution errors during verification.

All generated code, SQL queries, ML metrics, and UI integrations were executed and verified locally against Python 3.12, PostgreSQL 17, and Vite/TypeScript builds.

---

## Genuine Defects Caught & Corrected During Verification

1. **Feature Ordering Bug in Festival Distribution-Shift Evaluator (`app/ml/evaluate.py`)**
   - *What failed:* During initial `scripts/train_model.py` execution on the 500k corpus, `evaluate_festival_distribution_shift` raised `KeyError: 'distance_band'` after CatBoost training completed.
   - *Root cause:* `normal_sub` and `all_fest_sub` DataFrame slices were created before `tmp["distance_band"] = pd.cut(...)` was assigned on `tmp`, so the slices lacked the `distance_band` column.
   - *Fix:* Moved `tmp["distance_band"] = pd.cut(...)` above the slice definitions in `app/ml/evaluate.py` and re-ran full training and validation end-to-end.

2. **Pandas 3 Timestamp Resolution Assumption (`scripts/prepare_data.py`)**
   - *What could fail:* In Pandas 3.1.2, calling `.astype("int64")` directly on timezone-aware `datetime64` series preserves non-nanosecond resolutions (e.g., `us`) depending on source construction, whereas `one_hour_ns = 3600 * 1_000_000_000` in `compute_causal_history_features` assumed nanosecond integers.
   - *Fix:* Explicitly normalized timestamps with `.dt.tz_convert("UTC").dt.as_unit("ns").astype("int64")` before integer comparison in the min-heap sweep, verified directly via `tests/test_ml.py::test_causal_history_sweep_excludes_in_flight_and_future_orders`.

3. **TypeScript Vite Environment Typing & Unused Import (`frontend/`)**
   - *What failed:* `tsc -b && vite build` failed on the first build pass with `TS2339: Property 'env' does not exist on type 'ImportMeta'` (`client.ts`, `SimulatorPage.tsx`) and `TS6133: 'Navigation' is declared but its value is never read` (`PredictPage.tsx`).
   - *Fix:* Added `frontend/src/vite-env.d.ts` (`/// <reference types="vite/client" />`) and removed the unused `Navigation` import, after which `tsc -b && vite build` succeeded cleanly.

4. **Git Commit SHA Isolation & Local PostgreSQL Daemon Handling (`app/core/version.py`)**
   - *What was observed:* Because `deliveriq-ai/` was created inside an existing parent workspace (`TASK-1`), running `git rev-parse` without checking for a project-local `.git` directory would have reported the parent repository's commit SHA on `/version`.
   - *Fix:* Guarded `get_git_commit_sha()` in `app/core/version.py` with `(PROJECT_ROOT / ".git").exists()` so `/version` reports `"unavailable"` honestly when DeliverIQ has no local `.git` repository.
