# DeliverIQ AI — Dataset Engineering & Provenance (`DATA.md`)

For extended quality audit details and coordinate precision rules, see [docs/data-provenance.md](./docs/data-provenance.md) and [docs/data-model.md](./docs/data-model.md).

## 1. Public Data Source & Attribution

- **Dataset:** [`allenborochin/zomato_delivery_EDA`](https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA) (`zomato_cleaned.csv`)
- **Original Source:** [Kaggle — `saurabhbadole/zomato-delivery-operations-analytics-dataset`](https://www.kaggle.com/datasets/saurabhbadole/zomato-delivery-operations-analytics-dataset)
- **License:** MIT License
- **Observed Raw Size:** `38,964` rows × `22` columns (`2022-02-11` to `2022-04-06`, 44 distinct dates, 22 Indian cities, 390 restaurants, 1,170 couriers)
- **Target Column:** `Time_taken (min)` (min `10.0`, median `26.0`, mean `26.58`, max `54.0`)

### Observed Quirks & Cleaning Steps (`scripts/prepare_data.py`)
1. **Missing Prediction-Point Timestamps:** `835` rows had `NaN` in `Time_Orderd` while `Time_Order_picked` was populated. Rather than imputing order placement time from post-acceptance pickup time (which would introduce temporal leakage), those `835` rows were logged in `data/metadata/data_quality_report.json` and excluded, leaving **`38,129`** valid timestamped public records.
2. **Excel Time Serial Fractions:** `Time_Orderd` and `Time_Order_picked` contained Excel day-fraction strings (e.g., `'0.833333333'` → `20:00`, `'0.791666667'` → `19:00`, `'1'` → `24:00` midnight rollover). Parsed cleanly into full `Asia/Kolkata` timestamps.
3. **24-Hour Rollover Pickup Strings:** Strings such as `'24:15:00'` in `Time_Order_picked` were resolved to `00:15:00` on the following calendar day.
4. **Canonical City & Spatial Zone Separation (`app/ml/geo.py`, `GEO-1`):** Separated Zomato's `City` field (`Metropolitian`, `Urban`, `Semi-Urban`) into explicit **`urbanization_category`** (`Metropolitan` typo normalized) rather than mixing urbanization tier into `city_zone`. Extracted canonical city names (`Mumbai`, `Bengaluru`, `Kanpur`, `Prayagraj`, etc.) via `CITY_ALIAS_MAP` while preserving the original string in **`raw_city_name`**. Assigned spatial `city_zone` sectors relative to each city centroid (`Central` within `±0.015°`, `North-East`, `North-West`, `South-East`, `South-West`) across 22 canonical cities (`110` spatial zones). Observed Zomato coordinates carry `location_precision = 'observed_gps'`; records missing GPS or generated synthetically carry `location_precision = 'simulated_city_centroid_offset'`.
5. **Semantic Field Mapping:** `multiple_deliveries` in Zomato documents additional stops in the trip (`0`–`3`). Accordingly, `active_rider_orders` is mapped explicitly as `multiple_deliveries + 1` (`1`–`4` total active orders).
6. **Preserved Natural Missingness:** Preserved missing `rider_rating` (`1,055` raw public rows) and `rider_age` (`1,019` raw public rows), and left `temperature_c` / `rainfall_mm` as `NULL`/`NaN` on Zomato rows because the public CSV includes categorical `Weather_conditions` without numeric sensor measurements.

---

## 2. Canonical Schema Fields

| Category | Column Names | Type / Constraint Summary |
|---|---|---|
| **Identifiers & Time** | `order_id`, `order_timestamp`, `prediction_timestamp`, `split` | Composite PK `(order_id, order_timestamp)`, `split IN ('train', 'val', 'sealed_test')` |
| **Geography (`GEO-1`)** | `city`, `raw_city_name`, `canonical_city_name`, `urbanization_category`, `city_zone`, `latitude`, `longitude`, `restaurant_lat`, `restaurant_lon`, `customer_lat`, `customer_lon`, `location_precision` | 22 canonical cities, 110 spatial zones (`city_zones_ref` FK), explicit GPS provenance |
| **Logistics & Entities** | `restaurant_id`, `rider_id`, `distance_km`, `estimated_prep_time_min`, `rider_rating`, `rider_age`, `active_rider_orders`, `vehicle_type`, `vehicle_condition`, `order_type` | FKs to `restaurants_ref` and `riders_ref`; positive range CHECK constraints |
| **Context & Weather** | `weather_condition`, `temperature_c`, `rainfall_mm`, `traffic_level`, `order_hour`, `order_day`, `is_weekend`, `is_peak_hour`, `is_festival`, `festival_name` | Natural missingness preserved (`9.02%` temp/rain missing across 500k rows) |
| **Causal SQL History** | `rider_hist_avg_20`, `rider_hist_order_count`, `zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count` | Computed strictly from completed orders where `delivered_at < prediction_timestamp` |
| **Post-Prediction & Target** | `actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, `actual_delivery_time_min` | Strictly blocked from inference (`actual_delivery_time_min` is target label) |
| **Provenance Flags** | `data_source`, `is_synthetic` | `'zomato_hf_allenborochin'` (`38,129`) vs `'deliveriq_synthetic_v1'` (`461,871`) |

---

## 3. Stochastic Synthetic Expansion (`scripts/generate_data.py`)

To reach the **500,000-row** Track B scale across 12 monthly PostgreSQL range partitions (`2022-02-11` to `2023-01-31`), `461,871` synthetic records are generated with fixed seed (`--seed 42`) and explicitly flagged (`data_source = 'deliveriq_synthetic_v1'`, `is_synthetic = True`):
- **22 Grounded City Centroids:** Uses observed Indian city centroids, city congestion multipliers, monsoon rainfall seasonality, and diurnal temperature patterns.
- **Persistent Entities:** `3,299` synthetic riders and `1,215` synthetic kitchens with latent speed/prep heterogeneity so SQL historical window features reflect real entity persistence.
- **Overlapping Stochastic Noise:** Non-deterministic delivery durations respond probabilistically to distance, traffic, rider workload (`active_rider_orders`), weather severity, kitchen bottlenecks, and Indian festival windows (`Maha Shivaratri`, `Holi`, `Eid`, `Dussehra`, `Diwali`, `Christmas`, `New Year`), plus `1.5%` heavy-tail delay shocks.
- **Realistic Imperfections:** Injects ~`2.5%` missing ratings, ~`2.0%` missing rider ages, ~`1.5%` missing weather telemetry, and ~`0.8%` categorical casing/whitespace anomalies cleaned in `scripts/prepare_data.py`.

---

## 4. Dataset Limitations & Biases

1. **Temporal Coverage Cutoff:** Public Zomato observations span `44` days (`2022-02-11`–`2022-04-06`), so chronological validation and sealed test splits (`2022-10`–`2023-01`) consist entirely of synthetic rows. A dedicated chronological holdout over genuine public Zomato rows alone is separately evaluated in `docs/evaluation.md`.
2. **Pre-Acceptance Preparation Approximation:** Because the public CSV lacks checkout-time estimated preparation durations, pre-acceptance `estimated_prep_time_min` is modeled from prior distributions without inspecting `Time_Order_picked`.
3. **No Live Traffic Sensor Archive:** Traffic tiers follow Zomato's 4-level categorical taxonomy (`Low`, `Medium`, `High`, `Jam`) rather than continuous historical loop-detector speeds.

---

## 5. Reproduction & Chronological Split Summary

Large raw and processed Parquet/CSV artifacts are gitignored and deterministically reproducible via:
```powershell
# Full Track B corpus (500,000 rows: 38,129 public + 461,871 synthetic)
.venv\Scripts\python.exe scripts/download_data.py
.venv\Scripts\python.exe scripts/generate_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/prepare_data.py --scale full --seed 42
.venv\Scripts\python.exe scripts/load_database.py --chunk-size 50000
.venv\Scripts\python.exe scripts/train_model.py --seed 42
.venv\Scripts\python.exe scripts/generate_submission.py
.venv\Scripts\python.exe scripts/validate_submission.py
```

### Chronological Split (`full` scale)
- **Train (`70%`):** `350,000` records (`2022-02-11 00:06:23+05:30` → `2022-10-10 06:42:51+05:30`)
- **Validation (`15%`):** `75,000` records (`2022-10-10 06:50:31+05:30` → `2022-12-06 21:43:13+05:30`)
- **Sealed Test (`15.0%`):** `75,000` records (`2022-12-06 21:43:18+05:30` → `2023-01-31 23:59:05+05:30`), isolated as separate `sealed_test_features.parquet` and `sealed_test_labels.parquet`.
