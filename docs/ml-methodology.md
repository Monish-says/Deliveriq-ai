# DeliverIQ AI — Machine Learning Methodology

DeliverIQ AI formulates food delivery duration prediction (`actual_delivery_time_min`) as a supervised regression task evaluated strictly chronologically at the moment of order acceptance (`prediction_timestamp`).

![DeliverIQ AI ML Pipeline](./diagrams/02-ml-pipeline.svg)

---

## 1. Prediction Point & Target Leakage Guardrails (`app/ml/features.py`)

Features must reflect only information available **at order acceptance** (`prediction_timestamp = order_timestamp + 30s`).

- **Blocked Columns (`LEAKAGE_AND_ID_COLUMNS`):** `actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, `actual_delivery_time_min`, `delivery_speed`, raw entity IDs (`order_id`, `restaurant_id`, `rider_id`), timestamps, and provenance metadata are asserted absent before fitting or inference (`assert_no_leakage`).
- **Pre-Acceptance Prep Estimate:** `estimated_prep_time_min` is generated from order-time priors rather than `Time_Order_picked`.
- **Event-Time Causal History:** Trailing rider (`rider_hist_avg_20`, `rider_hist_order_count`) and previous-hour zone (`zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count`) metrics only aggregate orders whose `delivered_at < current.prediction_timestamp` (implemented in `sql/features.sql` and replicated by a deterministic min-heap sweep in `scripts/prepare_data.py`).

---

## 2. Model Input Schema (32 Features)

| Feature Group | Columns |
|---|---|
| **Numeric Base (16)** | `distance_km`, `estimated_prep_time_min`, `order_hour`, `order_day`, `is_weekend`, `is_peak_hour`, `is_festival`, `temperature_c`, `rainfall_mm`, `rider_rating`, `active_rider_orders`, `vehicle_condition`, `rider_hist_avg_20`, `rider_hist_order_count`, `zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count` |
| **Engineered Numeric (7)** | `weather_severity_score`, `traffic_severity_score`, `hour_sin`, `hour_cos`, `distance_x_traffic`, `prep_plus_workload`, `rider_experience_log` |
| **Categorical (9)** | `city`, `urbanization_category`, `city_zone`, `weather_condition`, `traffic_level`, `vehicle_type`, `order_type`, `distance_band`, `prep_time_category` |

Every inference call in `app/ml/inference.py` echoes these 32 features alongside their explicit provenance tag (`user_provided`, `automatically_derived`, `api_enriched_or_user`, `database_derived_or_user`).

---

## 3. Chronological Split & Canonical Extraction

`app/ml/train.py` extracts training (`350,000` rows) and validation (`75,000` rows) directly from PostgreSQL `historical_orders` (`total_db_rows=500,000`, fingerprint `59027dc1225deb21`), physically filtering `split IN ('train', 'val')` so `sealed_test` (`75,000` rows, `15.0%`) targets never enter training or hyperparameter selection.

```mermaid
flowchart LR
    PG[(PostgreSQL historical_orders<br/>500k rows · canonical source)] -->|split = train| TR[Train: 350,000<br/>Feb–Oct 2022]
    PG -->|split = val| VA[Validation: 75,000<br/>Oct–Dec 2022]
    PG -->|split = sealed_test features only| ST[Sealed Test: 75,000<br/>Dec 2022–Jan 2023]
    TR --> FIT[Fit Naive Median / RF n=80 / CatBoost]
    VA --> EVAL[MAE Selection + TreeSHAP + Shift Eval]
    FIT --> BUNDLE[artifacts/model_bundle.joblib]
    ST --> SUB[submissions/sealed_test_predictions.csv]
```

---

## 4. Candidate Models & Explainability

- **Naive Median Baseline:** Constant median (`30.0 min` on training split).
- **Random Forest Regressor:** `n_estimators=80`, `max_depth=16`, `min_samples_leaf=8`, `max_features=0.65`, `max_samples=100,000` paired with a median-imputing `ColumnTransformer` + `OneHotEncoder`.
- **CatBoost Regressor (`deliveriq-catboost-v1.1.0`):** `iterations=550`, `best_iteration=549`, `depth=6`, `learning_rate=0.085`, `loss_function="MAE"`, native missing numeric handling and ordered categorical handling.
- **Exact TreeSHAP (`app/ml/explain.py`):** Computed at request time via CatBoost native `Pool(..., type="ShapValues")` so individual driver deltas sum exactly (`base_value + sum(phi_i) == prediction`).
- **Calibrated Uncertainty Band:** Empirical `P15`–`P85` validation residual offsets stored in the serialized model bundle produce calibrated prediction intervals (`expected_range_low_min`, `expected_range_high_min`).
