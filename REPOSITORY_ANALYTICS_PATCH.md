# Shared File Guide — `app/database/repository.py`

`app/database/repository.py` is **already present** in the initial shared GitHub repository (`Monish-says/Deliveriq-ai`) because Monish's ML training and sealed-test pipeline (`app/ml/train.py`, `scripts/generate_submission.py`) imports canonical extraction queries from `AnalyticsRepository`.

**Do not replace the entire file blindly or overwrite Monish's extraction methods.**

---

## Clean Responsibility Split Inside `class AnalyticsRepository`

### Preserved Monish Methods (Keep Intact)
- `PG_TRAINING_FEATURE_COLUMNS` (module constant, lines 18–54)
- `__init__(self, db=None)` (lines 60–62)
- `extract_training_dataset_from_postgres(...)` (lines 657–715)
- `extract_public_orders_from_postgres(...)` (lines 717–731)
- `extract_sealed_test_features_from_postgres(...)` (lines 733–748)
- `_normalize_rows(...)` (lines 751–759)

### Dedeepya's Assigned Operational Analytics & Recommendation Methods
Extracted verbatim in [`patches/repository_analytics_methods.py`](./patches/repository_analytics_methods.py) for reference, inspection, and future PR enhancements:

| Method | Line Range (Source) | Responsibility |
|---|---|---|
| `_build_where_clause` | `65–87` | Parameterized SQL `WHERE` filter builder (`canonical_city_name`, `city_zone`, `start_date`, `end_date`) |
| `get_overview` | `89–204` | Executive KPIs, hourly order/duration trends, zone summary, traffic & weather breakdowns |
| `get_delays` | `206–371` | Filtered Delay Intelligence breakdowns (`by_traffic`, `by_weather`, `by_peak_hour`, `by_workload`, `slow_restaurants`) |
| `get_zones` | `373–428` | Spatial zone & city aggregate comparisons joined against `city_zones_ref` |
| `get_riders` | `430–523` | Active order workload, rating bands, vehicle breakdown & strained rider metrics |
| `get_festival_db_stats` | `525–582` | Normal vs festival volume, prep, congestion, and zone sensitivity metrics |
| `get_data_intelligence` | `584–636` | Public/synthetic composition, partition row counts, and date spans |
| `get_dynamic_options` | `638–655` | Distinct canonical cities and spatial zones driving dynamic UI dropdowns |
| `_build_delay_recommendations` | `762–921` | Configurable threshold-gated operational recommendation generator comparing measured metrics against baselines |

---

## Safe Update Workflow

1. Inspect `app/database/repository.py` in your fresh clone of `https://github.com/Monish-says/Deliveriq-ai`.
2. Compare against `patches/repository_analytics_methods.py` if editing threshold rules, SQL breakdowns, or recommendation phrasing.
3. Modify only your analytics/recommendation methods inside `class AnalyticsRepository`, then run `pytest tests/test_api.py tests/test_ml.py -v` before committing so both modules remain verified cleanly.
