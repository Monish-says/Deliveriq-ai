# DeliverIQ AI — Dynamic Delay Intelligence & Evidence Architecture

Delay Intelligence (`app/database/repository.py`, `app/api/analytics.py`, `frontend/src/pages/DelayIntelPage.tsx`) computes live operational metrics and actionable recommendations strictly from PostgreSQL aggregations—never hardcoded alerts.

![DeliverIQ AI Delay Intelligence Workflow](./diagrams/05-delay-intelligence-workflow.svg)

---

## 1. Context-Consistent Filtering

Every request to `/api/v1/analytics/delays`, `/api/v1/analytics/zones`, and `/api/v1/analytics/riders` accepts four optional parameters:

- `city` (canonical city name, resets `city_zone` when changed in the UI)
- `city_zone` (spatial zone sector, e.g. `Bengaluru - Central`)
- `start_date` and `end_date` (`YYYY-MM-DD`, converted to parameterized `TIMESTAMPTZ` bounds)

All queries build a safe parameterized predicate (`_build_where_clause`) so recommendation cards, breakdown charts, zone comparison tables, rider workload rankings, and slow-restaurant lists all reflect the **exact same filter slice**.

---

## 2. Configurable Threshold Gates (`app/core/config.py`)

`_build_delay_recommendations` in `app/database/repository.py` evaluates five independent bottleneck rules against live query outputs:

| Rule ID | Dimension Evaluated | Default Config Threshold | Comparison Baseline |
|---|---|---|---|
| `zone_delay_hotspot` | Top spatial zone `delay_pct` (`>= 20` orders) | `DELAY_REC_MIN_ZONE_DELAY_PCT = 25.0%` | Filtered period overall delay rate (`overall_delay_rate_pct`) |
| `traffic_congestion_driver` | `Jam` (or `High`) traffic slice `delay_pct` | `DELAY_REC_MIN_TRAFFIC_DELAY_PCT = 40.0%` | Lowest-congestion baseline (`Low` traffic `avg_delivery_min` / `delay_pct`) |
| `rider_workload_strain` | Multi-order batch (`>= 3` active orders) vs `1` order | `DELAY_REC_MIN_WORKLOAD_GAP_MIN = 4.0 min` | Single-order trips (`active_orders == 1`) in same filter scope |
| `peak_hour_congestion` | Explicit `is_peak_hour = True` vs `False` (`COUNT >= 20`) | `DELAY_REC_MIN_PEAK_GAP_MIN = 3.0 min` | Off-peak trips (`is_peak_hour = False`) in same filter scope |
| `kitchen_prep_bottleneck` | Kitchens with highest `avg_est_prep_min` | `DELAY_REC_MIN_PREP_TIME_MIN = 18.0 min` | System baseline prep time (`12.0 min`) |

### Normal-State & Low-Volume Safety
If zero thresholds are exceeded (e.g., an uncongested single-zone slice under threshold) or zero rows match filters, the backend returns an empty `recommendations` list and a quiet `"Normal operating conditions..."` `status_note` instead of raising false alarms.

---

## 3. Recommendation Evidence Contract

Each triggered item (`OperationalRecommendation`) emits auditable fields:
- `id`, `category`, `severity` (`high` | `medium`), `title`
- `affected_city`, `affected_zone`
- `metric_label`, `metric_value`, `comparison_baseline`
- `relevant_period`, `source_query` (`historical_orders: ...`), `generated_timestamp`
- `finding` and concrete `recommendation` text generated solely from measured SQL figures.
