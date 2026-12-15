# DELIVERIQ AI — AUDIT-DRIVEN REMEDIATION REPORT

**Remediation Date:** 2026-12-14  
**Project Root:** `c:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai`  
**Audit Reference:** [FINAL_TECHNICAL_AUDIT.md](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/FINAL_TECHNICAL_AUDIT.md)  
**Outcome:** **ALL AUDIT FINDINGS RESOLVED & RE-VERIFIED END-TO-END** (`28/28` Pytest passing, `3/3` Vitest passing, Vite production build clean, `75,000` PostgreSQL-sourced sealed-test predictions validated, `8/8` UI tabs verified in Chromium with zero console or HTTP errors).

---

## 1. Executive Summary

Following the forensic engineering audit, every high, medium, and low finding was resolved without rebuilding the application or altering historical delivery targets. Historical artifacts from the original verified baseline were preserved in `artifacts/archive_v1/` (`deliveriq-catboost-v1.0.0`, Validation MAE `3.5445 min`, RMSE `4.6816 min`, R² `0.9028`).

An in-place PostgreSQL 17 geographical migration separated raw Zomato urbanization categories (`Metropolitan`, `Urban`, `Semi-Urban`) from 110 spatial `city_zone` sectors across 22 canonical cities while preserving all `500,000` records (`target_sum = 16,461,599.90`). The full ML pipeline (`app/ml/train.py`, `scripts/train_model.py`, `scripts/generate_submission.py`) was updated to extract canonically from PostgreSQL (`dataset_fingerprint_sha256_16 = 59027dc1225deb21`) and retrained as **`deliveriq-catboost-v1.1.0`**, achieving **`3.5414 min` Validation MAE** (`RMSE = 4.6781`, `R² = 0.9030`) — outperforming both Random Forest (`3.8449 min` MAE) and archived v1 (`3.5445 min` MAE, `-0.0031 min` MAE delta).

---

## 2. Issue-by-Issue Remediation Matrix

### A. High-Priority Audit Findings

| Audit ID | Severity | Resolution | Summary of Implementation & Verification | Primary Changed File(s) |
|---|---|---|---|---|
| **DEL-1** | **High** | **Fixed** | Replaced unconditional rule firing in `_build_delay_recommendations` with configurable threshold gates (`min_zone_delay_pct`, `min_traffic_delay_pct`, `min_workload_gap_min`, `min_peak_gap_min`, `min_prep_time_min`). Incorporated `by_traffic` analytics (`Low` baseline vs worst congestion tier) and matched `is_peak_hour` explicitly instead of assuming row index `0`. Normal operating scenarios now return `[]` with a clean `status_note`. | [repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py), [config.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/core/config.py) |
| **DEL-2** | **High** | **Fixed** | Added parameterized SQL filtering (`city`, `city_zone`, `start_date`, `end_date`) across `get_delays`, `get_zones`, and `get_riders`, wired `/api/v1/analytics/delays`, and rebuilt `DelayIntelPage.tsx` with canonical city, dependent spatial zone (resets on city change), and date-range controls. Note: also fixed a live-browser-discovered SQL alias bug in `_build_where_clause(..., alias="o")` where string replacement previously corrupted `%(city_zone)s` into `%(o.city_zone)s`. | [repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py), [analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/analytics.py), [DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx) |
| **GEO-1** | **High** | **Fixed** | Created [geo.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/geo.py) to separate `raw_city_name`, `canonical_city_name`, `urbanization_category` (`Metropolitan`/`Urban`/`Semi-Urban`), coordinate-based `city_zone` spatial sectors (`Central`, `North-East`, `North-West`, `South-East`, `South-West`), `latitude`/`longitude`, and `location_precision` (`observed_gps` vs `simulated_city_centroid_offset`). Executed in-place SQL migration `001_geo_normalization.sql` preserving all `500,000` PostgreSQL rows and recomputed causal 1-hour spatial zone history via `sync_pg_zone_history.py`. | [geo.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/geo.py), [schema.sql](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/sql/schema.sql), [001_geo_normalization.sql](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/sql/migrations/001_geo_normalization.sql), [apply_geo_migration.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/apply_geo_migration.py), [sync_pg_zone_history.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/sync_pg_zone_history.py), [generate_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/generate_data.py), [prepare_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/prepare_data.py), [load_database.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/load_database.py) |
| **PRED-1** | **High** | **Fixed** | Added deterministic preset helper (`weatherPresets.ts`) wired into both `PredictPage.tsx` and `SimulatorPage.tsx`. Switching manual weather (e.g., `Rainy` -> `Sunny`) immediately resets `rainfall_mm` to `0.0` and updates `temperature_c` and `weather_source = 'manual'`. Exposed editable `Temperature (°C)` and `Rainfall (mm)` controls and live/manual/simulated source badge. | [weatherPresets.ts](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/utils/weatherPresets.ts), [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx), [SimulatorPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/SimulatorPage.tsx) |
| **API-1** | **High** | **Fixed** | Replaced hardcoded `MapLibre Vector Tiles` status with cached HTTP GET + MapLibre v8 JSON schema validation (`version == 8`, non-empty `sources`, non-empty `layers`) in `check_map_style_status()`. Returns `Connected` only on verified HTTP 200 v8 style, `Degraded` on invalid style JSON, and `Unavailable` if unreachable. | [map_style.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/integrations/map_style.py), [integrations.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/integrations.py) |
| **UI-1** | **High** | **Fixed** | Integrated `/api/v1/analytics/zones` and `/api/v1/analytics/riders` into both `DataIntelPage.tsx` (filterable Top Spatial Zones & Highest-Duration Riders tables) and `DelayIntelPage.tsx` (Filtered Zone Delay Profile & Rider Workload/Rating charts). Note: also fixed a live-browser-caught field-key mismatch (`total_orders`, `completed_orders`, `avg_workload`) between PostgreSQL SQL responses and TypeScript interfaces. | [client.ts](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/api/client.ts), [api.ts](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/types/api.ts), [DataIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DataIntelPage.tsx), [DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx) |

### B. Medium-Priority Audit Findings

| Audit ID | Severity | Resolution | Summary of Implementation & Verification | Primary Changed File(s) |
|---|---|---|---|---|
| **PRED-2** | **Medium** | **Fixed** | Exposed `urbanization_category`, `temperature_c`, `rainfall_mm`, `vehicle_condition`, and an expandable *Advanced Historical Priors* drawer (`rider_hist_avg_20`, `rider_hist_order_count`, `zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count`) on `PredictPage.tsx` covering all 32 model features (`23` numeric + `9` categorical). | [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx), [features.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/features.py) |
| **PRED-3** | **Medium** | **Fixed** | Added unique `prediction_id` (`pred-<uuid12>`), `weather_source`, complete `input_summary` echo, and `feature_sources` provenance classification map (`FEATURE_SOURCE_CLASSIFICATION`) to `PredictionResponse`, with an interactive inspector panel in `PredictPage.tsx`. | [prediction.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/prediction.py), [inference.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/inference.py), [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx) |
| **DEL-3** | **Medium** | **Fixed** | Added structured evidence fields (`affected_city`, `affected_zone`, `comparison_baseline`, `relevant_period`, `source_query`, `generated_timestamp`) to `OperationalRecommendation`, populated dynamically in `_build_delay_recommendations` and `analytics_festivals`, and displayed on UI recommendation cards. | [analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/analytics.py), [repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py), [DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx) |
| **ML-1** | **Medium** | **Fixed** | Derived `training_config.rf_params` directly from `rf_model.get_params()` in `train.py`; `model_comparison.json` now accurately reports `rf_params.n_estimators == 80`. | [train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py) |
| **ML-2** | **Medium** | **Fixed** | Updated `app/ml/train.py`, `scripts/train_model.py`, and `scripts/generate_submission.py` to extract canonical splits, public Zomato subsets, and sealed-test features directly from PostgreSQL (`AnalyticsRepository.extract_*`), writing a fingerprinted cache (`pg_training_cache.parquet`) and `training_lineage_manifest.json` (`--from-parquet` retained only as explicit override). | [train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py), [train_model.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/train_model.py), [generate_submission.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/generate_submission.py), [repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py) |
| **ML-3** | **Medium** | **Fixed** | Separated `evaluation_provenance` into `combined_training_provenance`, `synthetic_chronological_validation` (`100%` synthetic period disclaimer), and `public_zomato_chronological_holdout` (`26,690` train / `5,719` holdout, CatBoost MAE `3.8107 min`), exposed via `/api/v1/analytics/model` and displayed clearly on `ModelPerfPage.tsx`. | [train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py), [analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/analytics.py), [ModelPerfPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/ModelPerfPage.tsx) |
| **VER-1** | **Medium** | **Fixed** | Updated `get_git_commit_sha()` to read `GIT_COMMIT_SHA` env variable / config setting prior to local `.git` metadata lookup (returning `"unavailable"` cleanly when neither is present), and wired `ARG GIT_COMMIT_SHA=unavailable` + `ENV` into `Dockerfile` and `docker-compose.yml`. | [version.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/core/version.py), [Dockerfile](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/Dockerfile), [docker-compose.yml](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/docker-compose.yml) |
| **SEC-1** | **Medium** | **Fixed** | Rebuilt `SimulationStore` around `collections.OrderedDict` with configurable `ttl_sec` (`3600s` default) and `max_items` (`500` default) LRU + inactive-first eviction and explicit `cleanup_expired()`, preventing unbounded memory growth while preserving active sessions. | [engine.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/simulation/engine.py), [config.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/core/config.py) |
| **SEC-2** | **Medium** | **Fixed** | Restricted FastAPI CORS configuration to `allow_credentials=False`, `allow_methods=["GET", "POST", "OPTIONS"]`, and `allow_headers=["Content-Type", "Authorization"]`. | [main.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/main.py) |

### C. Low-Priority Audit Findings

| Audit ID | Severity | Resolution | Summary of Implementation & Verification | Primary Changed File(s) |
|---|---|---|---|---|
| **ML-4** | **Low** | **Fixed** | Enforced explicit slicing `df.drop(columns=forbidden_present)` inside `compute_engineered_features()` with warning log whenever leakage/ID columns are present in caller DataFrames. | [features.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/features.py) |
| **DB-1** | **Low** | **Fixed** | Replaced inline Python query strings in `run_db_benchmarks.py` with `load_benchmark_queries_from_sql()`, parsing `sql/query_benchmarks.sql` directly and updating zone literals in `query_benchmarks.sql` to `Mumbai - Central` / `Bengaluru - Central`. | [run_db_benchmarks.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/run_db_benchmarks.py), [query_benchmarks.sql](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/sql/query_benchmarks.sql) |
| **SIM-1** | **Low** | **Fixed** | Switched `SimulatorPage.tsx` live playback to `EventSource` SSE (`/api/v1/simulations/{id}/stream`) with automatic HTTP polling fallback on stream error, and cleanly terminated the server SSE loop in `app/api/simulations.py` when state transitions to `completed`, `paused`, or `ready`. | [SimulatorPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/SimulatorPage.tsx), [simulations.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/simulations.py) |
| **SIM-2** | **Low** | **Fixed** | Updated `SimulationInstance.inject_event("route_disruption")` to perturb ahead-of-rider route geometry vertices and recompute `cum_distances` / `geom_total_km` alongside distance/ETA penalty, while leaving `ml_predicted_duration_min` unchanged. | [engine.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/simulation/engine.py) |
| **SEC-3** | **Low** | **Fixed** | Added `/api/`, `/health`, and `/version` Nginx `proxy_pass http://backend:8000` reverse-proxy directives (with SSE buffering disabled on `/api/`) to `frontend/nginx.conf`. | [nginx.conf](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/nginx.conf) |

---

## 3. Automated Tests Added & Verification Results

### Pytest Suite (`28 passed, 0 failed` in `13.42s`)
Executed via `.venv\Scripts\python.exe -m pytest -v`:
- **New/Updated Geo & Data Tests ([tests/test_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_data.py)):**
  - Updated `test_zomato_canonical_transform_excludes_missing_order_time_and_normalizes_city` to verify `canonical_city_name == "Mumbai"`, `raw_city_name == "MUM | Metropolitian"`, `urbanization_category == "Metropolitan"`, `city_zone == "Mumbai - Central"`, and `location_precision == "observed_gps"`.
  - Added `test_canonical_city_and_urbanization_separation` testing `resolve_canonical_city`, `normalize_urbanization_category`, coordinate quadrant separation around Kanpur centroid, and `"simulated_city_centroid_offset"` fallback labeling when raw coordinates are missing.
- **New ML Metadata & Prediction Schema Tests ([tests/test_ml.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_ml.py)):**
  - Updated `test_trained_model_inference_and_shap_additivity` to assert `prediction_id`, `len(input_summary) == 32`, and SHAP reconstruction accuracy.
  - Added `test_prediction_feature_classification_and_metadata_consistency` verifying `MODEL_FEATURE_COLUMNS ⊆ FEATURE_SOURCE_CLASSIFICATION`, disjointness from `LEAKAGE_AND_ID_COLUMNS`, `training_config.rf_params.n_estimators == 80`, and presence of `evaluation_provenance`.
- **New Delay Recommendation, Filter, Map Style, Git SHA & Simulation API Tests ([tests/test_api.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_api.py)):**
  - Expanded `test_predict_and_explain_endpoints_with_valid_payload` for repeatability, unique `prediction_id`, `weather_source`, `input_summary` echo, and high-stress scenario shift (`+5 min` increase).
  - Added `test_delay_recommendations_thresholds_normal_vs_bottlenecks` verifying `[]` on healthy baselines and all 5 recommendations (including reversed `by_peak` order proofing `is_peak_hour=True` lookup).
  - Added `test_delay_filters_zones_and_riders_forwarding` verifying query parameter forwarding (`city`, `city_zone`, `start_date`, `end_date`).
  - Added `test_build_where_clause_preserves_placeholders_with_alias` asserting `%(city_zone)s` preservation with `alias="o"` AND executing live `/api/v1/analytics/zones?city=Kanpur&city_zone=Kanpur+-+Central` + `/riders` against PostgreSQL.
  - Added `test_map_style_probe_and_git_sha_env_fallback` verifying MapLibre `Connected` / `Degraded` / `Unavailable` probes and `GIT_COMMIT_SHA` fallback.
  - Added `test_simulation_endpoints_lifecycle_and_sse_stream` verifying simulation CRUD, deterministic `step`, and `GET /api/v1/simulations/{id}/stream` SSE output.
- **New Simulation Store Lifecycle & Disruption Tests ([tests/test_simulation.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_simulation.py)):**
  - Added `test_simulation_store_ttl_expiration_and_lru_eviction` verifying deterministic clock TTL expiration, `cleanup_expired()`, and LRU eviction.
  - Added `test_route_disruption_modifies_geometry_and_preserves_ml_baseline`.

### Frontend Tests & Build (`3 passed, 0 failed`; build clean in `18.78s`)
Executed via `cd frontend && npm test && npm run build`:
- Added assertions in [app.test.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/__tests__/app.test.tsx) verifying `getWeatherPresetForCondition('Sunny')` resets `rainfall_mm === 0`, `formatWeatherSourceBadge`, `buildAnalyticsQueryString`, and typed analytics client helpers.
- `tsc -b && vite build` compiled all 2,342 modules with zero errors.

---

## 4. Measured Post-Remediation Results

### Model Retraining & v1 Baseline Comparison (`artifacts/model_comparison.json`)
Trained directly from PostgreSQL `historical_orders` (`total_db = 500,000`, `train = 350,000`, `val = 75,000`, `dataset_fingerprint_sha256_16 = 59027dc1225deb21`):

| Candidate Model | Synthetic Chronological Val MAE | RMSE | R² | MedAE | Within ±5m | Within ±10m |
|---|---:|---:|---:|---:|---:|---:|
| **Naive median baseline (`30.0 min`)** | **11.4610 min** | 15.3358 min | -0.0427 | 9.0000 min | 29.27% | 54.91% |
| **Random Forest (`n_estimators=80`)** | **3.8449 min** | 5.0155 min | 0.8885 | 3.1327 min | 71.71% | 95.52% |
| **CatBoost (`deliveriq-catboost-v1.1.0`)** | **3.5414 min** | **4.6781 min** | **0.9030** | **2.8614 min** | **75.52%** | **96.71%** |
| *Archived v1 (`deliveriq-catboost-v1.0.0`)* | *3.5445 min* | *4.6816 min* | *0.9028* | *2.8688 min* | *75.59%* | *96.73%* |

- **Public-Only Zomato Chronological Holdout (`26,690` train / `5,719` holdout ending `2022-03-31`):** Baseline MAE `7.7711 min` → CatBoost `3.8107 min` MAE (`RMSE = 4.9304 min`, `R² = 0.7375`).
- **Festival Shift Evaluation (`artifacts/festival_shift_report.json`):** Observed Normal MAE `3.3772 min` (`77.48%` ±5m) → Observed Festival MAE `4.3628 min` (`+0.9856 min`) → Simulated Stress Shift MAE `10.1817 min` (`+6.8045 min`).
- **Sealed-Test Submission (`scripts/generate_submission.py` -> `scripts/validate_submission.py`):** Generated `75,000` predictions directly from PostgreSQL `split = 'sealed_test'`; validation PASSED (`min = 5.4`, `median = 30.58`, `mean = 33.62`, `max = 106.07 min`).

### PostgreSQL Benchmarks After Spatial Migration (`benchmarks/explain_analyze_summary.json`)
Measured via `scripts/run_db_benchmarks.py` directly executing `sql/query_benchmarks.sql` across `500,000` migrated partitioned rows (`22` canonical cities, `110` spatial zones):
- `q1_zone_month_aggregation` (`Mumbai - Central`, Oct 2022 partition pruned): `31.932 ms` → **`3.207 ms`** (`9.96x` speedup via `Bitmap Index Scan`).
- `q2_rider_asof_history`: `3,346.263 ms` → **`1.607 ms`** (`2,082.3x` speedup).
- `q3_zone_prev_hour_scan` (`Bengaluru - Central`): `130.616 ms` → **`0.565 ms`** (`231.18x` speedup).

### Live Stack & Headless Browser E2E Verification
- **Live HTTP API Check:** `/health` `200` (`500,000` DB orders, `deliveriq-catboost-v1.1.0`), live Open-Meteo (`Sunny`, `14.1°C`), live OSRM (`7.529 km`, `267` points), honest `Traffic Telemetry: Simulated`, live MapLibre v8 HTTP 200 verification (`55` layers), deterministic prediction (`13.58 min` base vs `86.01 min` stress), and dynamic filter narrowing (`500,000` → `13,797` Kanpur → `2,304` Kanpur - Central → `1,298` Kanpur Oct).
- **Live Browser Walkthrough (`http://127.0.0.1:5173`):** All 8 tabs passed inspection with zero JS console errors and zero failed HTTP requests after resolving the two live-QA-discovered bugs (`get_zones` `%(o.city_zone)s` alias collision and `DataIntelPage` column key alignment).

---

## 5. Remaining Limitations

1. **Public Dataset Temporal Horizon:** Because `allenborochin/zomato_delivery_EDA` terminates on `2022-04-06`, the chronological validation (`2022-10`–`2022-12`) and sealed-test (`2022-12`–`2023-01`) sets consist strictly of stochastically generated synthetic records, and real-world post-April 2022 generalization is not directly observable.
2. **Spatial Coordinates Precision:** Zomato observations carry `observed_gps`, whereas synthetic expansion records and demo simulator presets use centroid-anchored offsets explicitly tagged `simulated_city_centroid_offset` / `is_synthetic_demo: true`.
3. **External Traffic Simulation:** `TOMTOM_API_KEY` is unconfigured in local development, so Traffic Telemetry accurately reports `Simulated` rather than live road-segment speeds.
4. **Local Git SHA Fallback:** `deliveriq-ai/` has no local `.git` metadata directory, so `/version` returns `git_commit_sha: "unavailable"` locally unless `GIT_COMMIT_SHA` is supplied in environment variables or Docker build args.
5. **Untested / Deferred Micro-Items:** While `training_config.rf_params` parity and CatBoost inference/SHAP are unit-tested, an isolated mock test exercising the `Random Forest` inference branch inside `ModelInferenceService` and DOM component tests via `@testing-library/react` remain outside the lightweight dependency footprint, and the updated Docker Compose stack was verified locally via native Python 3.12 + PostgreSQL 17 + Vite processes rather than built inside Docker Desktop.
