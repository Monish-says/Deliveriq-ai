# DeliverIQ AI — Model Evaluation & Festival Distribution-Shift Report

## 1. Chronological Data Split (`data/metadata/split_manifest.json`)

All models were trained and compared strictly on a chronological split extracted canonically from PostgreSQL `historical_orders` (`total_db=500,000`, `dataset_fingerprint_sha256_16=59027dc1225deb21`, consisting of `38,129` cleaned Zomato public records + `461,871` stochastic synthetic records). **Sealed test labels (`data/processed/sealed_test_labels.parquet`, and PostgreSQL `split='sealed_test'` targets) were never accessed during training, early stopping, or evaluation.**

| Split | Records | Share | Time Window (`prediction_timestamp`) |
|---|---:|---:|---|
| **Train** | 350,000 | 70.0% | `2022-02-11 00:06:23+05:30` → `2022-10-10 06:42:51+05:30` |
| **Validation** | 75,000 | 15.0% | `2022-10-10 06:50:31+05:30` → `2022-12-06 21:43:13+05:30` |
| **Sealed Test** | 75,000 | 15.0% | `2022-12-06 21:43:18+05:30` → `2023-01-31 23:59:05+05:30` |

---

## 2. Candidate Model Comparison (Chronological Validation)

Primary selection metric: **MAE (minutes)**.

| Model | Validation MAE | RMSE | R² | Median AE | Within ±5m | Within ±10m | Train Time |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Naive median baseline (`30.0 min`)** | **11.461 min** | 15.336 min | -0.0427 | 9.000 min | 29.27% | 54.91% | 0.01s |
| **Random Forest Regressor** (`n_estimators=80`) | **3.845 min** | 5.016 min | 0.8885 | 3.133 min | 71.71% | 95.52% | 48.63s |
| **CatBoost Regressor (`deliveriq-catboost-v1.1.0`)** | **3.541 min** | **4.678 min** | **0.9030** | **2.861 min** | **75.52%** | **96.71%** | 200.02s |

**Winner:** **CatBoost Regressor** (`iterations=550`, `best_iteration=549`, `depth=6`, `learning_rate=0.085`, `loss_function='MAE'`), reducing MAE by **69.1%** relative to the naive baseline and **0.304 min** relative to Random Forest (improving `-0.0031 min` MAE over archived `deliveriq-catboost-v1.0.0` baseline `3.5445 min` following city and urbanization normalization).

### Evaluation Provenance Separation (`evaluation_provenance`)
- **Synthetic-Source Chronological Validation (`2022-10-10` → `2022-12-06`):** `75,000` validation records (`100.0%` synthetic because public Zomato observations terminate on `2022-04-06`). Accordingly, the `3.541 min` MAE summarizes generalization on the non-public synthetic chronological validation period.
- **Public-Source Zomato Chronological Holdout (`2022-02-11` → `2022-04-06`):** Separate chronological evaluation on genuine Zomato observations alone (`26,690` train / `5,719` chronological holdout ending `2022-03-31`, `deliveriq-catboost-v1.1.0`):
  - Naive median baseline Validation MAE: **`7.771 min`** (`40.58%` within ±5m, `71.32%` within ±10m)
  - CatBoost Validation MAE: **`3.811 min`**, RMSE: `4.930 min`, R²: `0.7375` (`71.11%` within ±5m, `95.56%` within ±10m)

---

## 3. Feature Importance & Permutation Attribution (`artifacts/explainability.json`)

Top predictors driving `deliveriq-catboost-v1.1.0` predictions (measured on 12,000 validation rows for MAE permutation importance):

| Rank | Feature | Global Importance (%) | Permutation MAE Increase (min) |
|---:|---|---:|---:|
| 1 | `distance_x_traffic` (Distance × Traffic Interaction) | 29.30% | `+5.167 min` (±0.064) |
| 2 | `prep_plus_workload` (Prep Time + Workload Index) | 12.52% | `+2.293 min` (±0.044) |
| 3 | `distance_km` (Delivery Distance) | 10.43% | `+1.652 min` (±0.010) |
| 4 | `is_festival` (Festival Period) | 11.60% | `+1.572 min` (±0.030) |
| 5 | `city` (Canonical City Fixed Effect) | 2.18% | `+0.366 min` (±0.016) |
| 6 | `distance_band` (Distance Band) | 3.97% | `+0.269 min` (±0.006) |
| 7 | `rider_hist_avg_20` (Causal Trailing 20-Order Rider Avg) | 8.65% | `+0.267 min` (±0.007) |

---

## 4. Error Patterns Across Operating Regimes

- **By Traffic Density (Validation):** `Low` (`3.387 min` MAE, avg `24.85m`) → `Medium` (`3.488 min` MAE, avg `30.55m`) → `High` (`3.602 min` MAE, avg `36.61m`) → `Jam` (`3.780 min` MAE, avg `45.13m`).
- **By Weather:** `Sunny` (`3.506 min` MAE) → `Cloudy` (`3.546 min` MAE) → `Windy` (`3.550 min` MAE) → `Rainy` (`3.590 min` MAE) → `Fog` (`3.601 min` MAE) → `Stormy` (`3.641 min` MAE).

---

## 5. Festival-Season Distribution Shift (`artifacts/festival_shift_report.json`)

Evaluated strictly on eligible validation slices (`data/processed/festival_shift_eval.parquet`) — **never on sealed test**:

| Evaluation Slice | Sample Size | MAE | RMSE | Within ±5m | MAE Shift vs Normal |
|---|---:|---:|---:|---:|---:|
| **Observed Validation Normal** | 10,000 | **3.377 min** | 4.431 min | 77.48% | — |
| **Observed Validation Festival** | 10,864 | **4.363 min** | 5.607 min | 64.90% | **`+0.986 min`** |
| **Synthetic Festival Stress Shift** *(simulated)* | 6,000 | **10.182 min** | 11.679 min | 20.38% | **`+6.805 min`** |

### Documented Synthetic Stress Assumptions vs Observed Relationships
- **Observed Data:** In real Zomato records, `Festival = Yes` (`784` orders) averages `45.47 min` vs `26.19 min` normal. Across the 500k PostgreSQL corpus, festival orders (`66,392` rows) average `50.24 min` (`86.67%` delayed ≥35 min, `72.7%` High/Jam traffic, `2.38` mean active orders) vs `30.27 min` normal (`29.73%` delayed).
- **Simulated Stress Assumptions:** In the synthetic stress slice (`synthetic_festival_stress_shift`), normal validation rows are shifted by +1 traffic tier, +1 active rider order, `+2.5–6.0 min` prep time, and `+N(10.5, 3.8) min` congestion shock to test out-of-distribution robustness when unmodeled extreme festival delays occur. Notice MAE jumps `+6.80 min` under unmodeled shock, motivating wider P85 customer ETA buffers during festivals.

---

## 6. Sealed-Test Submission Verification

- Generated `submissions/sealed_test_predictions.csv` across all **`75,000`** sealed-test rows directly from PostgreSQL (`split = 'sealed_test'`) using `deliveriq-catboost-v1.1.0`.
- Validated by `scripts/validate_submission.py`: `0` duplicates, exact row-order `order_id` match against `sealed_test_features.parquet`, `0` NaN/Inf values, min `5.4 min`, median `30.58 min`, mean `33.62 min`, max `106.07 min`.
