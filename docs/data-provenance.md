# DeliverIQ AI — Data Provenance & Source Attribution

DeliverIQ AI separates real-world historical observations from stochastically generated expansion records at both the file and SQL warehouse layers.

## 1. Public Source Dataset

| Attribute | Verified Value |
|---|---|
| **Distribution Source** | [`allenborochin/zomato_delivery_EDA`](https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA) (`zomato_cleaned.csv`) |
| **Original Kaggle Source** | [`saurabhbadole/zomato-delivery-operations-analytics-dataset`](https://www.kaggle.com/datasets/saurabhbadole/zomato-delivery-operations-analytics-dataset) |
| **License** | MIT License (`data/metadata/public_source_profile.json`) |
| **Raw Dimensions** | `38,964` rows × `22` columns (`sha256: a76ed049...`) |
| **Date Range** | `2022-02-11` to `2022-04-06` (`44` unique days, `22` Indian cities, `390` restaurants, `1,170` riders) |
| **Target Column** | `Time_taken (min)` (min `10.0`, median `26.0`, mean `26.58`, max `54.0`) |

### Observed Data Quality Issues & Corrective Actions (`scripts/prepare_data.py`)

1. **Missing Prediction-Point Timestamp (`Time_Orderd`):** `835` rows lacked `Time_Orderd` even though post-acceptance `Time_Order_picked` existed. To prevent target leakage from back-calculating placement time from pickup time, all `835` rows were excluded cleanly (`38,129` public records retained).
2. **Excel Day-Fraction Time Strings:** `3,510` rows encoded time as fractional Excel decimals (e.g., `'0.833333333'` -> `20:00`, `'1'` -> `24:00` midnight rollover). Parsed cleanly into timezone-aware `Asia/Kolkata` timestamps.
3. **24-Hour Rollover Strings:** `738` `Time_Order_picked` strings crossed `24:xx:xx` and were rolled forward by one calendar day cleanly.
4. **Canonical City & Urbanization Separation (`app/ml/geo.py`):**
   - Preserved original label in `raw_city_name`.
   - Normalized Zomato's `Metropolitian` typo (`30,036` rows) into `urbanization_category` (`Metropolitan`, `Urban`, `Semi-Urban`).
   - Extracted canonical city names (`22` cities via `CITY_ALIAS_MAP`) and partitioned spatial sectors (`city_zone`: `Central`, `North-East`, `North-West`, `South-East`, `South-West`) around observed restaurant medians (`110` total spatial zones).
5. **Semantic Mapping Clarification:** Mapped `multiple_deliveries` (`0`–`3` extra drops) to `active_rider_orders = multiple_deliveries + 1`.
6. **Natural Missingness Retained:** Preserved missing numeric `temperature_c` and `rainfall_mm` (`NULL` on public rows without sensor values), plus missing `rider_rating` (`1,055` public rows) and `rider_age` (`1,019` public rows).

---

## 2. Corpus Composition (`500,000` Historical Orders)

Because Track B evaluates database engineering over ~500,000 rows across a full year, `scripts/generate_data.py` generates `461,871` deterministically seeded synthetic orders (`--seed 42`) spanning `2022-02-11` through `2023-01-31`.

| Slice | Record Count | Share | `data_source` | `is_synthetic` | `location_precision` |
|---|---:|---:|---|---|---|
| **Public Zomato (cleaned)** | `38,129` | `7.63%` | `zomato_hf_allenborochin` | `false` | `observed_gps` |
| **Synthetic Expansion** | `461,871` | `92.37%` | `deliveriq_synthetic_v1` | `true` | `simulated_city_centroid_offset` |
| **Canonical Total** | **`500,000`** | **`100.0%`** | Both (`historical_orders`) | Tagged per row | Tagged per row |

### Synthetic Generation Principles (`scripts/generate_data.py`)
- Grounded in the `22` observed Indian city centroids, seasonal monsoon weather curves, `3,299` persistent synthetic riders, and `1,215` synthetic kitchens.
- Overlapping stochastic noise and `1.5%` tail congestion shocks prevent deterministic lookup memorization.
- Injects realistic imperfections (~`2.5%` missing ratings, ~`2.0%` missing ages, ~`1.5%` missing weather telemetry, ~`0.8%` formatting noise) audited by `scripts/prepare_data.py`.

---

## 3. Provenance & Generalization Caveat

Because public Zomato timestamps end on `2022-04-06`, the chronological validation (`2022-10-10`–`2022-12-06`) and sealed test (`2022-12-06`–`2023-01-31`) splits consist exclusively of synthetic records (`evaluation_provenance.synthetic_chronological_validation`). A separate chronological holdout check trained and evaluated strictly on public Zomato records (`26,690` train / `5,719` holdout) is documented in [evaluation.md](./evaluation.md).
