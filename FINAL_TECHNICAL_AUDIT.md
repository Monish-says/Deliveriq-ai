# DELIVERIQ AI — FINAL TECHNICAL AUDIT

**Initial Forensic Audit Date:** 2026-12-14 *(read-only inspection before remediation)*  
**Post-Remediation Verification Date:** 2026-12-14 *(re-verified after resolving all 6 High, 9 Medium, and 5 Low audit findings — see [REMEDIATION_REPORT.md](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/REMEDIATION_REPORT.md))*  
**Scope:** End-to-end forensic engineering, ML lineage, PostgreSQL, external API, simulation, UI-to-backend, security, and QA audit of `c:\Users\hemke\OneDrive\Desktop\BridgeSoft\TASK-1\deliveriq-ai`.  

> [!NOTE]
> **Post-Remediation Status Update:** Every finding (`DEL-1`, `DEL-2`, `DEL-3`, `GEO-1`, `PRED-1`, `PRED-2`, `PRED-3`, `API-1`, `UI-1`, `ML-1`..`ML-4`, `VER-1`, `SEC-1`..`SEC-3`, `DB-1`, `SIM-1`, `SIM-2`) recorded during the initial read-only audit below has been **FIXED and re-verified** via live PostgreSQL queries (`500,000` rows preserved), PostgreSQL-sourced retraining (`deliveriq-catboost-v1.1.0`, Validation MAE `3.5414 min`, R² `0.9030`), sealed-test prediction validation (`75,000` rows), Pytest (`28 passed`), Vitest (`3 passed`), Vite production build (`18.78s`), and full 8-tab browser verification (`0` console or HTTP errors). Historical audit findings below are preserved verbatim for traceability alongside final closure status in Section 15.

---

## 1. Overall Implementation Status

| Subsystem | Status | Key Findings Summary |
|---|---|---|
| **Model Training & Data Lineage** | **PARTIALLY VERIFIED** | Zero target/sealed-test leakage; CatBoost metrics reproduce identically (`3.5445 min` MAE). However, training reads Parquet exports rather than PostgreSQL directly, validation/test splits are 100% synthetic due to Zomato date cutoff (`2022-04-06`), and `model_comparison.json` logs `rf_params.n_estimators=100` while `train.py` trains `80` trees. |
| **Model Evaluation & Reproducibility** | **VERIFIED** | Independent recalculation on `val.parquet` matches saved metrics to 4 decimals. Separate real-Zomato chronological holdout (`5,719` rows) confirms `3.8164 min` MAE (`R² = 0.7375`). |
| **Dynamic Prediction Workflow** | **PARTIALLY VERIFIED** | FastAPI deterministically invokes singleton CatBoost (`16.00 == 16.00`) and responds sensitively across 9 controlled scenarios. Gaps: `PredictPage.tsx` leaves hidden `rainfall_mm=3.2` when manually switching weather to `Sunny`, hides 7 model features from manual input, and `PredictionResponse` omits `prediction_id` and full input echo. |
| **Delay Intelligence & Recommendations** | **PARTIALLY VERIFIED** | Rules query live 500k PostgreSQL aggregates and values change by city filter (`Type C: fixed rules over live SQL`). Gaps: rules fire unconditionally without baseline/severity thresholds, `by_traffic` is unused in `_build_delay_recommendations`, `date`/`city_zone` filters are missing, and structured evidence fields (`affected_zone`, `source_query`, `generated_timestamp`, `comparison_baseline`, `relevant_period`) are absent. |
| **City & Geographical Normalization** | **FAILED / DEFECTIVE MODELING** | Raw Zomato `City` (`Metropolitian`/`Urban`/`Semi-Urban`) is an order-level urbanization tier, NOT a physical neighborhood. `Kanpur - Metropolitan`, `Kanpur - Urban`, and `Kanpur - Semi-Urban` share identical raw bounding boxes (`26.4635–26.4921, 80.2998–80.3729`) and centroids within ~250 m across all 22 cities. |
| **PostgreSQL 17 Warehouse & Partitioning** | **VERIFIED** | Live PostgreSQL 17.5 confirmed with `500,000` rows, `500,000` distinct `order_id`s, `13` partitions (`2022-02`..`2023-01` + `default`), `19` CHECKs, `3` FKs, and real `EXPLAIN ANALYZE` speedups (`833.87x` on rider as-of query, `209.88x` on zone 1-hour scan). Minor: `run_db_benchmarks.py` embeds queries in Python instead of reading `sql/query_benchmarks.sql`. |
| **Leakage-Safe SQL Window Features** | **VERIFIED** | `sql/features.sql` uses `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` with strict `delivered_at < o.prediction_timestamp` as-of filtering. Cross-checked against `455` live DB rows (`0` mismatches). |
| **External API Integrations** | **PARTIALLY VERIFIED** | Live Open-Meteo (`23.8°C`, `Sunny`), live OSRM (`7.529 km` road vs `5.283 km` straight, cached `4.3 ms`), OpenFreeMap style (`HTTP 200`), and honest TomTom `Simulated` status verified. Defect: `MapLibre Vector Tiles` status in `app/api/integrations.py` is hardcoded `Connected` without probing `VITE_MAP_STYLE_URL`. |
| **Interactive Delivery Simulation** | **VERIFIED** | Backend `SimulationStore` interpolates coordinates along OSRM polyline, separates `ml_predicted_duration_min` (`19.96m`) from `scenario_adjusted_eta_min` (`31.23m`), and passes `start`/`step`/`pause`/`resume`/`events`/`reset`. Minor: UI polls every 400 ms instead of using `/stream` SSE. |
| **UI-to-Backend Integration** | **PARTIALLY VERIFIED** | All 8 UI tabs render real backend/PostgreSQL data. Gap: `GET /api/v1/analytics/zones` and `/riders` are implemented and healthy in FastAPI but unconsumed by `DataIntelPage.tsx` or any other frontend page. |
| **Version & System Status** | **PARTIALLY VERIFIED** | `/version` returns `git_commit_sha: "unavailable"` because `deliveriq-ai/` has no `.git` directory and `Dockerfile` injects no SHA build env. `MapLibre Vector Tiles` status check is hardcoded. |
| **Security & Packaging** | **PARTIALLY VERIFIED** | Parameterized SQL, gitignored `.env`, and server-side API keys verified. Gaps: unbounded in-memory `SimulationStore` growth, permissive `allow_methods=["*"]`/`allow_headers=["*"]` with `allow_credentials=True`, and missing `/api` proxy in `frontend/nginx.conf`. |
| **Automated Test Coverage** | **PARTIALLY VERIFIED** | 19 Pytest + 2 Vitest tests pass, but simulation HTTP/SSE routes, analytics routes (`/zones`, `/riders`, `/delays`), React component rendering, RF inference branch, and recommendation non-firing edge cases lack tests. |

**Finding Count by Severity:** `0 Critical` · `5 High` · `9 Medium` · `5 Low`

---

## 2. Model and Data-Lineage Findings

### End-to-End Pipeline Trace
Observed actual execution path across codebase and artifacts:
1. **Raw Ingestion:** [scripts/download_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/download_data.py) downloads `zomato_cleaned.csv` (`38,964` rows, MIT license, `allenborochin/zomato_delivery_EDA`, originally Kaggle `saurabhbadole/zomato-delivery-operations-analytics-dataset`).
2. **Synthetic Expansion:** [scripts/generate_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/generate_data.py) generates `461,871` rows (`seed=42`, `is_synthetic=True`, `data_source='deliveriq_synthetic_v1'`).
3. **Canonical Preparation & Split:** [scripts/prepare_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/prepare_data.py) drops `835` Zomato rows lacking `Time_Orderd`, retains `38,129` public rows + `461,871` synthetic rows = `500,000` canonical records, computes causal as-of history via `compute_causal_history_features()`, and writes `historical_orders.parquet`, `train.parquet` (`350,000`), `val.parquet` (`75,000`), `sealed_test_features.parquet` (`75,000`), and `sealed_test_labels.parquet` (`75,000`).
4. **PostgreSQL Ingestion (Parallel Consumer):** [scripts/load_database.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/load_database.py) streams `data/processed/historical_orders.parquet` into PostgreSQL (`500,000` rows).
5. **Model Training:** [scripts/train_model.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/train_model.py) → `train_and_evaluate()` ([app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py)) reads **`data/processed/train.parquet`** and **`val.parquet`** directly (NOT PostgreSQL), fits Median Baseline, Random Forest, and CatBoost (`iterations=550`, `best_iteration=548`, `depth=6`, `learning_rate=0.085`, `loss_function='MAE'`), and persists `artifacts/model_bundle.joblib`.
6. **Inference:** [app/ml/inference.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/inference.py) loads `model_bundle.joblib` once via `ModelInferenceService.load()` and applies the exact saved `CatBoostTabularPreprocessor` (`cb_preprocessor`) and 31-feature schema.

### Feature Verification (31 Features, Zero Leakage)
Verified directly inside `artifacts/model_bundle.joblib` (`feature_columns`):
- **Numeric (23):** `distance_km`, `estimated_prep_time_min`, `order_hour`, `order_day`, `is_weekend`, `is_peak_hour`, `is_festival`, `temperature_c`, `rainfall_mm`, `rider_rating`, `active_rider_orders`, `vehicle_condition`, `rider_hist_avg_20`, `rider_hist_order_count`, `zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count`, `weather_severity_score`, `traffic_severity_score`, `hour_sin`, `hour_cos`, `distance_x_traffic`, `prep_plus_workload`, `rider_experience_log`.
- **Categorical (8):** `city`, `city_zone`, `weather_condition`, `traffic_level`, `vehicle_type`, `order_type`, `distance_band`, `prep_time_category`.
- **Leakage Check:** `sealed_test_features.parquet` contains zero forbidden post-prediction columns (`set(forbidden) & set(test_f.columns) == set()`). `actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, and `actual_delivery_time_min` are blocked by `LEAKAGE_AND_ID_COLUMNS` ([app/ml/features.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/features.py#L14-L32)).

### Findings
- **Finding ML-1 (Medium) — Training Metadata Mismatch (`rf_params.n_estimators`):**
  - *Affected File:* [app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py#L130) vs [app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py#L271) and [artifacts/model_comparison.json](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/artifacts/model_comparison.json#L19).
  - *Root Cause:* `RandomForestRegressor` was instantiated with `n_estimators=80`, while `comparison_payload["training_config"]["rf_params"]` hardcoded `"n_estimators": 100`.
  - *Evidence:* Direct read of `app/ml/train.py` lines 130 & 271 and `model_comparison.json` line 19.
  - *Recommended Fix:* Derive `rf_params` programmatically from `rf_model.get_params()` rather than hardcoding metadata literals.
- **Finding ML-2 (Medium) — Training Consumes Parquet Directly Instead of PostgreSQL/SQL Features:**
  - *Affected File:* [app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py#L97-L108).
  - *Root Cause:* `train_and_evaluate()` reads `train.parquet`/`val.parquet` computed by Python's `compute_causal_history_features()` rather than reading `historical_orders` + `sql/features.sql` from PostgreSQL.
  - *Evidence:* Audit cross-check verified `0` discrepancies across `455` sampled PostgreSQL rows vs Parquet (`rider_hist_avg_20` and `rider_hist_order_count`), confirming numerical equivalence, though the database is bypassed during training.
  - *Recommended Fix:* Add an optional `--from-db` training/feature-materialization flag executing `sql/features.sql` directly into a materialized view or training export.
- **Finding ML-3 (Medium) — Validation & Sealed Test Splits Are 100% Synthetic:**
  - *Affected File:* [scripts/prepare_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/prepare_data.py#L277-L329).
  - *Root Cause:* All `38,129` public Zomato rows span `2022-02-11` to `2022-04-06` and fall completely inside `train.parquet` (`2022-02-11`–`2022-10-10`). `val.parquet` (`75,000`) and `sealed_test` (`75,000`) contain `100%` `is_synthetic=True` rows.
  - *Evidence:* `val_df["is_synthetic"].value_counts()` = `{True: 75000}`; `test_f["is_synthetic"].value_counts()` = `{True: 75000}`.
  - *Recommended Fix:* Retain honest disclosure (already present via `public_zomato_chronological_check`) and consider reporting both real-Zomato and full-corpus holdout metrics in the Model Performance UI page.
- **Finding ML-4 (Low) — Non-Blocking Leakage Check in `compute_engineered_features`:**
  - *Affected File:* [app/ml/features.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/features.py#L134-L137).
  - *Root Cause:* `forbidden_present` check executes `pass` instead of logging or explicitly slicing out forbidden columns at entry (relying on constructing `out` from scratch).
  - *Recommended Fix:* Explicitly drop `LEAKAGE_AND_ID_COLUMNS` from `df` copy or emit a debug warning if present.

---

## 3. Model Evaluation Reproducibility

Independent recalculation was executed directly against `data/processed/val.parquet` (`75,000` rows) using `artifacts/model_bundle.joblib`:

| Metric | Reported (`model_comparison.json`) | Recalculated Live (`val.parquet`) | Match? |
|---|---:|---:|---|
| Naive Median Baseline MAE | `11.461` | `11.461` | **EXACT** |
| Naive Median Baseline RMSE / R² | `15.3358` / `-0.0427` | `15.3358` / `-0.0427` | **EXACT** |
| CatBoost MAE | `3.5445` | `3.5445` | **EXACT** |
| CatBoost RMSE / R² | `4.6816` / `0.9028` | `4.6816` / `0.9028` | **EXACT** |
| CatBoost MedAE / ±5m / ±10m | `2.8688` / `75.59%` / `96.73%` | `2.8688` / `75.59%` / `96.73%` | **EXACT** |
| Random Forest MAE (from saved artifact) | `3.8464` | *(Not re-run; RF estimator not persisted in `model_bundle.joblib`)* | — |

### Why Metrics Are Strong & Public vs Synthetic Breakdown
- **Full Corpus (`val.parquet`, 100% synthetic):** `MAE = 3.5445 min`, `R² = 0.9028`. Because synthetic data was generated from smooth structural equations (distance/speed/traffic/prep/workload + `N(0, 3.1)` noise + `1.5%` rare shocks), tree boosting recovers the underlying structural relationships closely without target leakage.
- **Public Zomato Only (`public_zomato_chronological_check`, `26,690` train / `5,719` val):** Baseline MAE `7.7711 min` → CatBoost MAE **`3.8164 min`** (`RMSE = 4.9304 min`, `R² = 0.7375`, `71.15%` within ±5 min, `95.56%` within ±10 min). Real Zomato data exhibits higher unmeasured variance (`R² = 0.7375` vs `0.9028`), confirming both legitimacy and the synthetic structural difference.

---

## 4. Dynamic Prediction Findings

Executed live HTTP requests against `POST http://127.0.0.1:8000/api/v1/predict`:
- **Determinism:** Calling `/api/v1/predict` twice with identical payloads produced identical output: `16.00 min == 16.00 min`.
- **Singleton Loading:** `ModelInferenceService` loads `model_bundle.joblib` once into `self._bundle` under a thread lock ([app/ml/inference.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/inference.py#L35-L50)); no retraining occurs per request.
- **Controlled Sensitivity Tests (all deltas from `baseline_low = 16.00 min`):**
  - `distance_km=15.0` → **`31.68 min`** (`moderate`)
  - `estimated_prep_time_min=28.0` → **`26.70 min`**
  - `traffic_level='Jam'` → **`23.98 min`**
  - `weather_condition='Stormy', rainfall_mm=15.0, temperature_c=22.0` → **`22.70 min`**
  - `rider_rating=3.2` → **`20.38 min`**
  - `active_rider_orders=4` → **`27.31 min`**
  - `order_hour=20` → **`16.08 min`**
  - `is_festival=True` → **`25.77 min`**
- **Frontend Request Behavior:** [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx#L104-L117) dispatches `POST /api/v1/predict` and `POST /api/v1/explain` on form submission (`Predict Delivery Time & Explain`), not automatically on every dropdown/keystroke change.

### Findings
- **Finding PRED-1 (High) — Stale Hidden `rainfall_mm` and `temperature_c` in `PredictPage.tsx`:**
  - *Affected File:* [frontend/src/pages/PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx#L20-L23) and lines 236–248.
  - *Root Cause:* Initial form state sets `weather_condition: 'Rainy'`, `temperature_c: 27.5`, `rainfall_mm: 3.2`. Changing the `Weather` dropdown manually (e.g., to `Sunny`) does NOT reset `rainfall_mm` to `0.0`, nor are `temperature_c` and `rainfall_mm` editable inputs in the form.
  - *Evidence:* `rainfall_mm` contributes directly to `weather_severity_score` (`features.py` line 190) and CatBoost (`2.74%` importance), causing manual `Sunny` predictions to carry stale `3.2 mm` rainfall unless Open-Meteo is synced.
  - *Recommended Fix:* Expose `temperature_c` and `rainfall_mm` as editable fields and synchronize sensible defaults (`rainfall_mm = 0.0` for `Sunny`/`Cloudy`/`Windy`/`Fog`) whenever `weather_condition` changes manually.
- **Finding PRED-2 (Medium) — Hidden Model Inputs in UI vs 31-Feature Model Schema:**
  - *Affected File:* [frontend/src/pages/PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx#L21-L34).
  - *Root Cause:* `temperature_c`, `rainfall_mm`, `vehicle_condition` (`1`), `rider_hist_avg_20` (`27.0`), `rider_hist_order_count` (`35`), `zone_prev_hour_avg_delivery`, and `zone_prev_hour_order_count` (`18`) are passed silently from state without manual form controls.
  - *Recommended Fix:* Add an expandable "Advanced Telemetry & Historical Priors" section in `PredictPage.tsx` allowing override/inspection of all model inputs.
- **Finding PRED-3 (Medium) — `PredictionResponse` Missing `prediction_id` and Complete Input Feature Summary:**
  - *Affected File:* [app/schemas/prediction.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/prediction.py#L87-L101) and [app/ml/inference.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/inference.py#L132-L145).
  - *Root Cause:* `PredictionResponse` returns `predicted_delivery_time_min`, `model_version`, `prediction_timestamp`, `input_source`, and `top_factors` (top 6 SHAP items), omitting a unique `prediction_id` and full `input_summary` dictionary.
  - *Recommended Fix:* Generate `prediction_id: str` (UUID) per request and attach `input_summary` echoing normalized feature values.

---

## 5. Delay Intelligence Findings

**Classification:** **Type C — Fixed rule templates applied over live PostgreSQL aggregate query results** (NOT hardcoded static text).  
Live query verification on `GET /api/v1/analytics/delays`:
- `city=None`: `overall_delay_rate_pct = 37.29%`, `recs = ['rec-zone-capacity:51.8%', 'rec-batching-cap:+23.5 min', 'rec-peak-prep:45.2%', 'rec-rest-prep:21.8 min']`
- `city=Goa`: `overall_delay_rate_pct = 30.03%`, `recs = ['rec-zone-capacity:30.3%', 'rec-batching-cap:+24.3 min', 'rec-peak-prep:36.4%', 'rec-rest-prep:19.26 min']`
- `city=Mumbai`: `overall_delay_rate_pct = 45.9%`, `recs = ['rec-zone-capacity:46.4%', 'rec-batching-cap:+23.6 min', 'rec-peak-prep:54.6%', 'rec-rest-prep:19.65 min']`
- `city=Kanpur`: `overall_delay_rate_pct = 32.56%`, `recs = ['rec-zone-capacity:35.5%', 'rec-batching-cap:+23.5 min', 'rec-peak-prep:40.3%', 'rec-rest-prep:19.78 min']`

### Findings
- **Finding DEL-1 (High) — Unconditional Rule Firing Regardless of Normal Operating Baseline:**
  - *Affected File:* [app/database/repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py#L520-L599) (`_build_delay_recommendations`).
  - *Root Cause:* Every rule checks only list existence (`if top_delay_zones:`, `if by_workload and len(...) >= 2:`, `if by_peak and len(...) >= 2:`, `if slow_restaurants:`) with zero minimum delay/threshold gates. Additionally, `by_traffic` is passed as an argument (line 522) and never used, and `by_peak` is sorted by `avg_delivery_min DESC`, meaning a healthy slice where off-peak exceeds peak would mislabel `Off-Peak Hours` as `Peak-Hour Bottleneck`.
  - *Evidence:* Direct inspection of lines 520–599; `rec-zone-capacity` hardcodes `severity="high"` even if a filtered slice had low delay rates.
  - *Recommended Fix:* Gate each recommendation on clear operational thresholds (e.g., `delay_pct >= 25.0`, workload gap `>= 5.0 min` for `active_orders >= 3`, explicit `is_peak_hour=True` vs `False` delta `>= 3.0 min`, `avg_actual_prep_min >= 18.0 min`), and add a traffic-congestion rule using `by_traffic`.
- **Finding DEL-2 (High) — Missing Date-Range and City-Zone Filters on Delay Intelligence:**
  - *Affected Files:* [app/api/analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/analytics.py#L61-L67), [app/database/repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py#L145-L152), [frontend/src/pages/DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx#L47-L59).
  - *Root Cause:* `/api/v1/analytics/delays` accepts only `city`, omitting `city_zone`, `start_date`, and `end_date`.
  - *Recommended Fix:* Add `city_zone`, `start_date`, and `end_date` query parameters to `get_delays` and expose corresponding filter controls in `DelayIntelPage.tsx`.
- **Finding DEL-3 (Medium) — Incomplete Structured Evidence Fields on `OperationalRecommendation`:**
  - *Affected File:* [app/schemas/analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/analytics.py#L10-L21).
  - *Root Cause:* Schema exposes `id`, `category`, `severity`, `title`, `finding`, `recommendation`, `metric_label`, `metric_value`, omitting structured `affected_city`, `affected_zone`, `comparison_baseline`, `relevant_period`, `source_query`, and `generated_timestamp`.
  - *Recommended Fix:* Add those optional/typed fields to `OperationalRecommendation` and populate them inside `_build_delay_recommendations`.

---

## 6. City Normalization Findings

### Root Cause of `Kanpur - Metropolitan` vs `Kanpur - Urban` vs `Kanpur - Semi-Urban`
Direct inspection of `data/raw/zomato_cleaned.csv` and PostgreSQL (`historical_orders`, `city_zones_ref`) proves:
- In raw Zomato (`38,964` rows), `City` contains only urbanization classifications: `Metropolitian` (`30,036`, misspelled), `Urban` (`8,782`), and `Semi-Urban` (`146`), whereas actual Indian cities (`22` prefixes like `KNP`, `MUM`, `BANG`) are encoded in `Delivery_person_ID`.
- **Geographical Overlap Evidence (Kanpur):**
  - Raw Zomato `KNP` `Metropolitian` (`469` rows): lat `26.4635–26.4921`, lon `80.2998–80.3729`
  - Raw Zomato `KNP` `Urban` (`144` rows): lat `26.4635–26.4921`, lon `80.2998–80.3729` (**identical bounding box**)
  - PostgreSQL `city_zones_ref` centroids:
    - `Kanpur - Metropolitan` (`urban_tier='Metropolitan'`): `(26.4878, 80.3178)`
    - `Kanpur - Semi-Urban` (`urban_tier='Semi-Urban'`): `(26.4889, 80.3190)`
    - `Kanpur - Urban` (`urban_tier='Urban'`): `(26.4862, 80.3172)` (~150–250 m apart)
- **Finding GEO-1 (High) — City & Urbanization Tier Conflated as Spatial `city_zone`:**
  - *Affected Files:* [scripts/prepare_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/prepare_data.py#L104-L105) (`city_zone = city_names + " - " + urban_tier`), [scripts/generate_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/generate_data.py#L199-L205).
  - *Root Cause:* Both pipelines merge `city` and `urban_tier` into `city_zone` independently of coordinates, inflating `city_zones_ref` to `66` overlapping entities (`22 cities × 3 tiers`) and causing analytics to rank `Semi-Urban` vs `Metropolitan` noise as separate spatial districts.
  - *Recommended Fix:* Store `urban_tier` separately from spatial `delivery_zone` (clustered by coordinates/quadrants or restaurant prefix cluster) while preserving raw source labels.

### Proposed Canonical Location Mapping (Sample Across Verified Cities)

| Original Source Prefix / Label | Raw Urbanization (`City`) | Canonical City | Administrative Region (Tier) | Proposed Spatial Delivery Zone | Observed Centroid (Lat, Lon) |
|---|---|---|---|---|---|
| `KNPRES*` / `Metropolitian` | `Metropolitian` (raw typo) | `Kanpur` | `Metropolitan` | `Kanpur - Central` *(spatial cluster)* | `26.4878, 80.3178` |
| `KNPRES*` / `Urban` | `Urban` | `Kanpur` | `Urban` | `Kanpur - Central` *(same spatial bbox)* | `26.4862, 80.3172` |
| `KNPRES*` / `Semi-Urban` | `Semi-Urban` | `Kanpur` | `Semi-Urban` | `Kanpur - Central` *(same spatial bbox)* | `26.4889, 80.3190` |
| `MUMRES*` / `Metropolitian` | `Metropolitian` | `Mumbai` | `Metropolitan` | `Mumbai - Suburbs / Core` | `19.1220, 72.8347` |
| `BANGRES*` / `Metropolitian` | `Metropolitian` | `Bengaluru` | `Metropolitan` | `Bengaluru - Core / East` | `12.9702, 77.6405` |

---

## 7. PostgreSQL Findings

Verified via direct `psycopg` connection to `postgresql://deliveriq:***@localhost:5433/deliveriq`:
- **Database Version:** `PostgreSQL 17.5 on x86_64-windows, compiled by msvc-19.44.35209, 64-bit`.
- **Tables & Partitions:** Base tables `city_zones_ref` (`66`), `restaurants_ref` (`1,605`), `riders_ref` (`4,469`), partitioned parent `historical_orders`, and `13` child partitions (`historical_orders_2022_02` .. `historical_orders_2023_01` + `historical_orders_default`).
- **Row & Integrity Counts:** `500,000` total rows, `500,000` distinct `order_id`s (`0` duplicates), `38,129` public Zomato rows + `461,871` synthetic rows, timestamp span `2022-02-11 00:04:57+05:30` to `2023-01-31 23:58:38+05:30`.
- **Preserved Nulls:** `rider_rating` (`11,760`), `rider_age` (`9,476`), `temperature_c` (`45,084`), `rainfall_mm` (`45,084`), `rider_hist_avg_20` (`4,525`), `zone_prev_hour_avg_delivery` (`99,057`).
- **Constraints & Indexes:** `19` CHECK constraints, `3` Foreign Keys (`city_zone`, `restaurant_id`, `rider_id`), composite PK `(order_id, order_timestamp)`, and `5` custom indexes (`idx_orders_zone_ts`, `idx_orders_rider_order_ts`, `idx_orders_rider_deliv_ts`, `idx_orders_zone_deliv_ts`, `idx_orders_order_ts_brin`).
- **Live `EXPLAIN ANALYZE` Verification:** Executed Q1 live: PostgreSQL pruned 12/13 partitions and scanned only `historical_orders_2022_10` via `Bitmap Index Scan` in **`3.929 ms`** (`benchmarks/explain_analyze_summary.json` also confirms `833.87x` speedup on `q2_rider_asof_history` and `209.88x` on `q3_zone_prev_hour_scan`).
- **Finding DB-1 (Low) — Benchmark Script Duplicates SQL Instead of Parsing `sql/query_benchmarks.sql`:**
  - *Affected Files:* [scripts/run_db_benchmarks.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/run_db_benchmarks.py#L18-L68) vs [sql/query_benchmarks.sql](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/sql/query_benchmarks.sql).
  - *Root Cause:* `run_db_benchmarks.py` stores `BENCHMARK_QUERIES` inline as Python strings rather than loading `sql/query_benchmarks.sql`.
  - *Recommended Fix:* Parameterize `sql/query_benchmarks.sql` and execute it directly from `run_db_benchmarks.py`.

---

## 8. SQL Leakage Findings

- **Status:** **VERIFIED**.
- [sql/features.sql](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/sql/features.sql) defines CTE `completed_deliveries` using `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` (plus `19 PRECEDING AND CURRENT ROW` for as-of join) over `WHERE delivered_at IS NOT NULL AND actual_delivery_time_min IS NOT NULL`, joined strictly via `WHERE cd.rider_id = o.rider_id AND cd.delivered_at < o.prediction_timestamp`.
- Live PostgreSQL verification across `455` orders (`SYN-AGR-RDR0013`, `SYN-AGR-RDR0045`, `SYN-AGR-RDR0082`) yielded **`0` avg mismatches** and **`0` count mismatches** against stored values; `tests/test_sql.py` additionally verifies exclusion of in-flight orders (`delivered_at >= prediction_timestamp`) and cold-start riders (`0` prior completions).

---

## 9. API Integration Findings

- **Open-Meteo ([app/integrations/weather.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/integrations/weather.py)):** **VERIFIED.** Live request returned `23.8°C`, `weather_code=0`, `Sunny`, `rainfall_mm=0.0`, `wind_speed_kmh=11.3`, `is_live_data=True`. Verified weather feeds directly into ML inference (`Stormy` + `15 mm` increased predicted duration by `+6.70 min` over `Sunny`).
- **OSRM Routing ([app/integrations/routing.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/integrations/routing.py)):** **VERIFIED.** Live request returned `267` GeoJSON road coordinates, `road_distance_km=7.529` vs `straight_line_distance_km=5.283`, `provider='osrm'`, caching hit reduced latency from `1,358.5 ms` to `4.3 ms`.
- **MapLibre + OpenFreeMap ([SimulatorPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/SimulatorPage.tsx#L14-L30)):** **VERIFIED.** `https://tiles.openfreemap.org/styles/positron` returned HTTP `200` (`25,202` bytes), attribution is rendered (`© OpenStreetMap contributors · OpenFreeMap`), and fallback OSM raster style exists on error.
- **TomTom Traffic ([app/integrations/traffic.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/integrations/traffic.py)):** **VERIFIED.** Unconfigured `TOMTOM_API_KEY` returns `status='Simulated'`, `provider='scenario_fallback'`, `is_live_data=False`.
- **Finding API-1 (High) — Hardcoded `Connected` Status for MapLibre Vector Tiles:**
  - *Affected File:* [app/api/integrations.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/integrations.py#L86-L96).
  - *Root Cause:* `integrations_status()` unconditionally appends `IntegrationStatusItem(name="MapLibre Vector Tiles", status="Connected", is_live_data=True)` without checking `VITE_MAP_STYLE_URL` reachability.
  - *Recommended Fix:* Configure `MAP_STYLE_URL` in backend `Settings` and execute a cached `HEAD`/`GET` probe returning `Degraded` or `Disconnected` if unreachable.

---

## 10. Map and Simulation Findings

- **Backend-Authoritative State Verified:** Live test on `/api/v1/simulations`:
  - Created `sim-893564be11` (`status='ready'`, `ml_predicted_duration_min=19.96`, `scenario_adjusted_eta_min=19.96`, starting at OSRM road-snapped origin `(19.134, 72.824927)`).
  - After `start` + `step(8s @ 2x)`: `status='running'`, `elapsed=8.0 min`, `progress=40.08%`, `remaining_distance_km=4.511`, `remaining_eta_min=11.96`, coordinates interpolated cleanly along OSRM polyline `(19.127498, 72.847197)`.
  - After `pause` + `sudden_rainfall` (`severe`) + `traffic_congestion` (`moderate`): `ml_predicted_duration_min` remained **`19.96`**, while `scenario_adjusted_eta_min` increased to **`31.23`**, `weather_condition='Stormy'`, `events=2`.
  - After `resume` → `reset`: `status='ready'`, `elapsed=0.0`, `scenario_adjusted_eta_min=19.96`, `events=0`.
- **Finding SIM-1 (Low) — Frontend Uses Polling Instead of Implemented SSE `/stream` Endpoint:**
  - *Affected Files:* [frontend/src/pages/SimulatorPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/SimulatorPage.tsx#L152-L163) vs [app/api/simulations.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/simulations.py#L64-L81).
  - *Recommended Fix:* Switch `SimulatorPage.tsx` to `EventSource` consuming `/api/v1/simulations/{id}/stream` with polling fallback.
- **Finding SIM-2 (Low) — `route_disruption` Increments Distance Without Rerouting Polyline:**
  - *Affected File:* [app/simulation/engine.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/simulation/engine.py#L186-L189).
  - *Root Cause:* `route_disruption` adds numeric `detour_km` to `total_distance_km` without altering `route_geometry`.
  - *Recommended Fix:* Document as synthetic detour distance scalar or generate a waypoint perturbation when triggered.

---

## 11. UI-to-Backend Integration Findings

- **Finding UI-1 (High) — Implemented `/api/v1/analytics/zones` and `/api/v1/analytics/riders` Endpoints Are Unwired in UI:**
  - *Affected Files:* [app/api/analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/analytics.py#L70-L85), [frontend/src/api/client.ts](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/api/client.ts#L59-L66), [frontend/src/pages/DataIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DataIntelPage.tsx).
  - *Root Cause:* Both endpoints work and return PostgreSQL data (`66` zones / `22` cities; rider workload/rating/vehicle/top-strained tables), and `apiClient.getZones()` / `apiClient.getRiders()` exist, yet no page invokes or displays them (despite Section 14.4.G calling for City-zone statistics and Rider performance in Data Intelligence).
  - *Recommended Fix:* Fetch `getZones()` and `getRiders()` in `DataIntelPage.tsx` and render city-zone & rider-performance tables/charts.

---

## 12. Version Endpoint Findings

- **Live Output:** `GET /version` returns `{"app_name":"DeliverIQ AI","app_version":"1.0.0","environment":"development","git_commit_sha":"unavailable","model_version":"deliveriq-catboost-v1.0.0"}`.
- **Finding VER-1 (Medium) — `git_commit_sha` Reports `"unavailable"` Locally and in Docker:**
  - *Affected Files:* [app/core/version.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/core/version.py#L12-L28), [Dockerfile](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/Dockerfile).
  - *Root Cause:* `get_git_commit_sha()` returns `"unavailable"` if `(PROJECT_ROOT / ".git").exists()` is `False` (as in `deliveriq-ai/` inside the parent workspace, or inside Docker images where `.git` is absent/excluded) and does not check `GIT_COMMIT_SHA` / `APP_COMMIT_SHA` environment variables.
  - *Recommended Fix (Post-Audit Implementation Plan):*
    1. Check `os.getenv("GIT_COMMIT_SHA")` / `settings.git_commit_sha` first in `get_git_commit_sha()`.
    2. Walk up or run `git rev-parse --short HEAD` cleanly if inside a git worktree (only when explicitly configured/repo-owned), and accept `ARG GIT_COMMIT_SHA=unavailable` + `ENV GIT_COMMIT_SHA=$GIT_COMMIT_SHA` in `Dockerfile` and `docker-compose.yml` for CI/CD builds.

---

## 13. Security Findings

- **Verified Controls:** Parameterized psycopg SQL placeholders (`%(name)s`), `.env` and `.pgdata/` ignored via `.gitignore` (`git check-ignore -v .env` confirmed), and external API keys kept strictly server-side.
- **Finding SEC-1 (Medium) — Unbounded In-Memory `SimulationStore` Memory Growth:**
  - *Affected File:* [app/simulation/engine.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/simulation/engine.py#L244-L286).
  - *Root Cause:* `self._items` dict never expires or evicts old/completed simulations, creating an unauthenticated memory-exhaustion vector under repeated `POST /api/v1/simulations` calls.
  - *Recommended Fix:* Add TTL/LRU eviction (`max_items=500`, `ttl_sec=3600`).
- **Finding SEC-2 (Medium) — Permissive CORS Headers & Methods with Credentials:**
  - *Affected File:* [app/main.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/main.py#L51-L57).
  - *Root Cause:* `allow_credentials=True` paired with `allow_methods=["*"]` and `allow_headers=["*"]`.
  - *Recommended Fix:* Restrict `allow_methods` (`GET`, `POST`, `OPTIONS`) and `allow_headers` (`Content-Type`, `Authorization`), and disable `allow_credentials` unless cookie/session auth is introduced.
- **Finding SEC-3 (Low) — Container Nginx Configuration Lacks Backend `/api` Proxy:**
  - *Affected File:* [frontend/nginx.conf](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/nginx.conf).
  - *Root Cause:* Static Nginx serves only SPA fallback (`try_files`), forcing browser cross-origin calls to `localhost:8000` in Docker deployments.
  - *Recommended Fix:* Add `location /api/` and `/health` `proxy_pass http://backend:8000;` block for single-origin container routing.

---

## 14. Failed or Missing Tests

Executed test suites pass (`19` Pytest + `2` Vitest), with the following coverage gaps identified:
1. **Missing Simulation & Analytics HTTP Integration Tests ([tests/test_api.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_api.py)):** No endpoint tests cover `/api/v1/analytics/{overview,delays,zones,riders,festivals,model,data}`, `/api/v1/options`, `/api/v1/integrations/status`, or `/api/v1/simulations*` (including `/stream` SSE).
2. **Missing Recommendation Threshold Unit Tests:** No test validates that `_build_delay_recommendations` withholds high-severity warnings when delay metrics are below thresholds.
3. **Missing Random Forest Inference/SHAP Test ([tests/test_ml.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/tests/test_ml.py)):** Only the winning CatBoost bundle is tested; the RF branch in `explain_single_prediction()` and `ModelInferenceService` lacks a unit test, and `train.py` metadata parity (`rf_params`) is untested.
4. **Missing React Component / DOM Tests ([frontend/src/__tests__/app.test.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/__tests__/app.test.tsx)):** `app.test.tsx` tests only Turf.js and `ApiError`; React page rendering, form state resets, and error boundaries are untested in Vitest (`@testing-library/react` not installed).

---

## 15. Prioritized Remediation Tasks & Closure Status

| Priority | ID | Severity | Affected File(s) | Corrective Action | Final Status (2026-12-14) |
|---|---|---|---|---|---|
| **P1** | `DEL-1` | **High** | [app/database/repository.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/database/repository.py) | Gate every recommendation in `_build_delay_recommendations` on numeric thresholds, wire `by_traffic`, and fix `by_peak` sorting assumption. | **FIXED & VERIFIED** |
| **P1** | `DEL-2` | **High** | [app/api/analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/analytics.py), [DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx) | Add `city_zone`, `start_date`, and `end_date` filtering to `/api/v1/analytics/delays` and the UI. | **FIXED & VERIFIED** |
| **P1** | `GEO-1` | **High** | [scripts/prepare_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/prepare_data.py), [scripts/generate_data.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/generate_data.py), [app/ml/geo.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/geo.py) | Separate `urbanization_category` (`Metropolitan`/`Urban`/`Semi-Urban`) from spatial `city_zone` (`Central`/`North-East`/etc.) across DB & pipeline. | **FIXED & VERIFIED** |
| **P1** | `PRED-1` | **High** | [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx), [weatherPresets.ts](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/utils/weatherPresets.ts) | Expose `temperature_c`/`rainfall_mm` inputs and reset rainfall to `0.0` when non-rain weather is manually selected. | **FIXED & VERIFIED** |
| **P1** | `API-1` | **High** | [app/api/integrations.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/api/integrations.py), [map_style.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/integrations/map_style.py) | Replace hardcoded `MapLibre Vector Tiles` status with an actual cached HTTP probe against configured `MAP_STYLE_URL`. | **FIXED & VERIFIED** |
| **P1** | `UI-1` | **High** | [DataIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DataIntelPage.tsx), [DelayIntelPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/DelayIntelPage.tsx) | Wire `apiClient.getZones()` and `apiClient.getRiders()` into Data Intelligence & Delay Intelligence UI charts and tables. | **FIXED & VERIFIED** |
| **P2** | `ML-1` | **Medium** | [app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py) | Populate `rf_params` directly from `rf_model.get_params()` to fix `n_estimators` (`80` vs `100`) mismatch. | **FIXED & VERIFIED** |
| **P2** | `PRED-2/3` | **Medium** | [app/schemas/prediction.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/prediction.py), [PredictPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/PredictPage.tsx) | Add `prediction_id` + `input_summary` + `feature_sources` to `PredictionResponse`, and expose advanced rider/zone prior controls in UI. | **FIXED & VERIFIED** |
| **P2** | `DEL-3` | **Medium** | [app/schemas/analytics.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/schemas/analytics.py) | Add structured `affected_city`, `affected_zone`, `comparison_baseline`, `relevant_period`, `source_query`, and `generated_timestamp` fields. | **FIXED & VERIFIED** |
| **P2** | `VER-1` | **Medium** | [app/core/version.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/core/version.py), [Dockerfile](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/Dockerfile) | Read `GIT_COMMIT_SHA` env/build-arg before `.git` fallback. | **FIXED & VERIFIED** |
| **P2** | `SEC-1/2` | **Medium** | [app/simulation/engine.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/simulation/engine.py), [app/main.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/main.py) | Add TTL/LRU eviction to `SimulationStore` and tighten CORS methods/headers. | **FIXED & VERIFIED** |
| **P2** | `ML-2/3` | **Medium** | [app/ml/train.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/train.py), [ModelPerfPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/ModelPerfPage.tsx) | Make PostgreSQL canonical training/submission source and surface synthetic vs public holdout provenance on `ModelPerfPage.tsx`. | **FIXED & VERIFIED** |
| **P3** | `ML-4/DB-1/SIM-1/2/SEC-3` | **Low** | [features.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/app/ml/features.py), [run_db_benchmarks.py](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/scripts/run_db_benchmarks.py), [SimulatorPage.tsx](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/src/pages/SimulatorPage.tsx), [nginx.conf](file:///C:/Users/hemke/OneDrive/Desktop/BridgeSoft/TASK-1/deliveriq-ai/frontend/nginx.conf) | Enforce leakage drop guard, parse `sql/query_benchmarks.sql`, consume SSE `/stream` + detour geometry perturbation in simulator, add `/api` proxy to `nginx.conf`, and expand Pytest (`28`) / Vitest (`3`) suites. | **FIXED & VERIFIED** |
