# Member 1 File Ownership Manifest — Monish (`Monish-says`)

**Module:** Machine Learning & Data Engineering  
**GitHub Repository:** [`https://github.com/Monish-says/Deliveriq-ai`](https://github.com/Monish-says/Deliveriq-ai)  
**Upload Status:** Included in the initial GitHub `main` upload (together with shared project infrastructure listed in [CONTRIBUTION_MAP.md](./CONTRIBUTION_MAP.md)).

---

## 1. Technical Responsibilities

- Sourcing, licensing verification, and anomaly profiling of public Zomato delivery data (`allenborochin/zomato_delivery_EDA` / Kaggle `saurabhbadole`)
- Deterministic fixed-seed synthetic expansion (`461,871` records) to reach the Track B `500,000`-row corpus
- Canonical cleaning, target-leakage prevention, and canonical city / urbanization normalization (`GEO-1`)
- Monthly range-partitioned PostgreSQL schema design, foreign-key constraints, and chunked ingestion (`local` & Neon cloud)
- Leakage-safe SQL window feature engineering (`ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` + strict `delivered_at < prediction_timestamp` as-of logic)
- B-tree & BRIN indexing and `EXPLAIN ANALYZE` before/after performance benchmarking
- Chronological 70% / 15% / 15% train / validation / sealed-test splitting with isolated test labels
- Naive Median Baseline, Random Forest (`n_estimators=80`), and CatBoost regression training & model persistence
- Exact native TreeSHAP explanations, permutation importance, and festival-season distribution-shift evaluation
- Sealed-test prediction generation and integrity validation
- Unit and PostgreSQL integration testing for data, ML leakage, and SQL window correctness

---

## 2. Exact File Allocation (55 Files)

### ML Pipeline (`app/ml/`)
| File Path | Role |
|---|---|
| `app/ml/__init__.py` | ML package initialization |
| `app/ml/features.py` | Canonical 32 pre-acceptance features, `LEAKAGE_AND_ID_COLUMNS`, `assert_no_leakage_columns()`, and `FEATURE_SOURCE_CLASSIFICATION` |
| `app/ml/geo.py` | **Shared Data Contract (Primary Author: Monish):** `CANONICAL_CITY_CENTROIDS`, `CITY_ALIAS_MAP`, `URBANIZATION_TYPO_MAP`, and spatial sector zoning (consumed by Dedeepya's API options & dashboard filters) |
| `app/ml/preprocessing.py` | `CatBoostTabularPreprocessor` and Random Forest `ColumnTransformer` + `OneHotEncoder` pipeline |
| `app/ml/train.py` | Reproducible extraction from PostgreSQL, baseline/RF/CatBoost training, uncertainty quantile calibration, public holdout sanity check |
| `app/ml/evaluate.py` | MAE, RMSE, R², MedAE, tolerance bands (±5/±10 min), error slicing, and festival-shift evaluation |
| `app/ml/explain.py` | Global CatBoost/RF importances, validation permutation importance, exact native TreeSHAP attributions, natural-language summaries |
| `app/ml/inference.py` | Thread-safe cached `ModelInferenceService` enforcing training-identical preprocessing & feature provenance echo |

### PostgreSQL Database Layer (`app/database/`)
| File Path | Role |
|---|---|
| `app/database/__init__.py` | Database package initialization |
| `app/database/connection.py` | `DatabaseManager` managing `psycopg_pool`, Neon PgBouncer `prepare_threshold=None`, and schema initialization |
| `app/database/repository.py` | **Shared Ownership Contract (Uploaded in DB Core Module):** Monish owns `PG_TRAINING_FEATURE_COLUMNS`, `export_training_and_val_frames()`, and `fetch_distinct_entities()` for ML training/ingestion. Dedeepya owns operational Delay Intelligence & analytics queries (`get_overview`, `get_delays`, `_build_delay_recommendations`, `get_zones`, `get_riders`, `get_festivals`, `get_model_and_festival_payload`, `get_data_intelligence`) |

### SQL Schema, Features, Migrations & Benchmarks (`sql/`)
| File Path | Role |
|---|---|
| `sql/schema.sql` | Relational dimension tables (`city_zones_ref`, `restaurants_ref`, `riders_ref`) and 12 monthly partitions + `default` on `historical_orders` |
| `sql/features.sql` | Causal SQL window feature query using `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` with `LATERAL` as-of `delivered_at < prediction_timestamp` |
| `sql/indexes.sql` | 4 composite B-tree indexes + 1 BRIN time-range index |
| `sql/query_benchmarks.sql` | Repeatable Q1–Q3 benchmark statements (zone-month, rider 20-order window, zone 1-hour scan) |
| `sql/migrations/001_geo_normalization.sql` | Non-destructive migration adding separated `raw_city_name`, `canonical_city_name`, `urbanization_category`, and spatial coordinates |

### Data, Database & ML Scripts (`scripts/`)
| File Path | Role |
|---|---|
| `scripts/download_data.py` | Downloads `allenborochin/zomato_delivery_EDA` CSV, records SHA-256 & source profile metadata |
| `scripts/generate_data.py` | Generates `461,871` seeded stochastic synthetic records (`--scale dev|full`, `--seed 42`) |
| `scripts/prepare_data.py` | Cleans, normalizes GEO-1, runs causal as-of history sweep, and writes strict chronological train/val/sealed-test splits |
| `scripts/load_database.py` | Applies DDL/indexes and executes chunked `COPY`/batch ingestion of 500,000 orders into PostgreSQL |
| `scripts/apply_geo_migration.py` | Applies `001_geo_normalization.sql` cleanly against existing databases |
| `scripts/sync_pg_zone_history.py` | Recomputes/synchronizes causal PostgreSQL zone/rider history columns |
| `scripts/seed_cloud_db.py` | Streams local Parquet/PostgreSQL corpus to cloud Neon SSL PostgreSQL (`--database-url`) |
| `scripts/train_model.py` | CLI runner orchestrating canonical PostgreSQL training (`app.ml.train`) |
| `scripts/run_db_benchmarks.py` | Runs before/after `EXPLAIN (ANALYZE, FORMAT JSON)` benchmarks across 500,000 rows |
| `scripts/generate_submission.py` | Generates sealed-test predictions directly from PostgreSQL `split='sealed_test'` without accessing labels |
| `scripts/validate_submission.py` | Audits `submissions/sealed_test_predictions.csv` for row alignment, duplicates, NaNs, and valid positive ranges |

### Model Artifacts, Benchmarks, Provenance Metadata & Submission Outputs
| File Path | Role |
|---|---|
| `artifacts/model_bundle.joblib` | Serialized winning CatBoost `deliveriq-catboost-v1.1.0` + RF comparison pipeline + residual quantiles |
| `artifacts/model_comparison.json` | Validation metrics (`11.461m` / `3.845m` / `3.541m` MAE), evaluation provenance, public Zomato holdout metrics |
| `artifacts/explainability.json` | Cached global importance & validation permutation importance outputs |
| `artifacts/festival_shift_report.json` | Normal vs observed festival vs synthetic stress distribution-shift metrics & segment errors |
| `artifacts/archive_v1/explainability.json` | Archived v1.0.0 baseline explainability snapshot prior to GEO-1 remediation |
| `artifacts/archive_v1/festival_shift_report.json` | Archived v1.0.0 festival shift baseline |
| `artifacts/archive_v1/model_comparison.json` | Archived v1.0.0 metrics (`3.5445 min` MAE) retained for candidate comparison |
| `benchmarks/explain_analyze_before.json` | Pre-index PostgreSQL execution plans |
| `benchmarks/explain_analyze_after.json` | Post-index + `ANALYZE` execution plans showing partition pruning & Index Scans |
| `benchmarks/explain_analyze_summary.json` | Verified speedups (`9.96x`, `2,082.30x`, `231.18x`) |
| `data/metadata/public_source_profile.json` | Public Zomato SHA-256, columns, target stats, and raw anomaly counts |
| `data/metadata/synthetic_manifest.json` | Seed `42` synthetic generation parameters & date spans |
| `data/metadata/data_quality_report.json` | Null summary, dropped invalid timestamps (`835`), and cleaning audit |
| `data/metadata/split_manifest.json` | Exact row counts and UTC/IST boundary timestamps across `train` / `val` / `sealed_test` |
| `data/metadata/training_lineage_manifest.json` | PostgreSQL training extraction timestamp, row verification, and SHA-256 corpus fingerprint |
| `data/metadata/pg_analytics_snapshot.json` | Exported 500k PostgreSQL summary snapshot enabling zero-DB standalone verification |
| `submissions/sealed_test_predictions.csv` | Validated `75,000`-row prediction output for sealed test orders |

### ML, Data & SQL Test Suite (`tests/`)
| File Path | Role |
|---|---|
| `tests/test_data.py` | Verifies synthetic seed reproducibility, Zomato Excel-time parsing, leakage-free row dropping, and GEO-1 separation |
| `tests/test_ml.py` | Verifies leakage guard rejection, chronological split bounds, causal sweep future-exclusion, SHAP additivity, feature classification |
| `tests/test_sql.py` | Verifies explicit `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` SQL syntax and live PostgreSQL cold-start / in-flight exclusion |

### ML & Database Documentation & Diagrams (`docs/`)
| File Path | Role |
|---|---|
| `docs/data-model.md` | Canonical schema ERD, FK design rationale, prediction-time vs outcome columns |
| `docs/data-provenance.md` | Public dataset MIT attribution, raw cleaning audit, and synthetic corpus methodology |
| `docs/ml-methodology.md` | 32-feature taxonomy, leakage guardrails, chronological splitting, and TreeSHAP math |
| `docs/evaluation.md` | Candidate comparisons, public Zomato holdout check, permutation importance, and festival shift findings |
| `docs/sql-feature-engineering.md` | Leakage-safe `LATERAL` + preceding-20 SQL window feature specification |
| `docs/sql-performance.md` | Monthly partitioning trade-offs, B-tree/BRIN strategy, and `EXPLAIN ANALYZE` speedups |
| `docs/diagrams/02-ml-pipeline.svg` | End-to-end ML training & sealed-test isolation diagram |
| `docs/diagrams/03-database-architecture.svg` | Relational + monthly partitioned PostgreSQL schema diagram |
