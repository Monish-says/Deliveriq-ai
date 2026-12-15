# DeliverIQ AI — Leakage-Safe SQL Feature Engineering & Partitioning

## 1. Leakage-Prevention Design (`sql/features.sql`)

A common failure mode in temporal delivery modeling is sorting orders by `order_timestamp` and running `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING`. That causes **in-flight target leakage**: if Order A was placed at `18:00` and took `45 min` (`delivered_at = 18:45`), while Order B was placed at `18:20`, Order A's actual duration is **not yet known** at `18:20`.

DeliverIQ AI solves this in PostgreSQL using a two-step event-time design:

1. **Completed-Delivery Preceding Window (`completed_deliveries` CTE)**
   - Filters strictly to completed orders (`delivered_at IS NOT NULL AND actual_delivery_time_min IS NOT NULL`).
   - Orders per rider deterministically (`PARTITION BY rider_id ORDER BY delivered_at ASC, order_id ASC`).
   - Computes both `ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING` (strictly preceding 20 completed orders prior to each completion) and `ROWS BETWEEN 19 PRECEDING AND CURRENT ROW` (`trailing_20_completed_avg` at each completion timestamp).
   - PostgreSQL handles riders with fewer than 20 (or 0) prior deliveries gracefully (`NULL` average, `0` count).

2. **Strict As-Of Join (`LATERAL`)**
   - For any prediction row `o` at `o.prediction_timestamp`, joins the most recent completed delivery `cd` where:
     ```sql
     WHERE cd.rider_id = o.rider_id
       AND cd.delivered_at < o.prediction_timestamp
     ORDER BY cd.delivered_at DESC, cd.order_id DESC
     LIMIT 1
     ```
   - Guarantees:
     - Current order `o` is excluded (`o.delivered_at > o.prediction_timestamp`).
     - Any earlier-placed order still in transit at `o.prediction_timestamp` is excluded (`delivered_at >= o.prediction_timestamp`).
   - Zone-level previous-hour telemetry applies the exact same event-time boundary:
     `z.delivered_at >= (o.prediction_timestamp - INTERVAL '1 hour') AND z.delivered_at < o.prediction_timestamp`.

## 2. Monthly Range Partitioning (`sql/schema.sql`)

`historical_orders` is implemented as a declarative PostgreSQL 17 `PARTITION BY RANGE (order_timestamp)` table with 12 monthly partitions (`historical_orders_2022_02` through `historical_orders_2023_01`) plus `historical_orders_default`.

- **Why Monthly Partitions?** With ~40k–45k orders/month across 12 months (500,000 rows), monthly partitions match analytics date-range filters and chronological validation/test cutoffs (`2022-10`, `2022-12`).
- **Chronological Evaluation & Archiving:** Chronological train/val/test evaluation slices align cleanly with time-bounded partitions, and older months can be detached or archived (`ALTER TABLE historical_orders DETACH PARTITION ...`) without expensive `DELETE` + `VACUUM` locks.
- **Maintenance Overhead:** Requires pre-creating future monthly partitions (mitigated by `historical_orders_default` safety net) and including the partition key `order_timestamp` in the composite primary key `(order_id, order_timestamp)`.

## 3. Indexing Strategy (`sql/indexes.sql`)

| Index | Definition | Rationale |
|---|---|---|
| `idx_orders_zone_ts` | B-tree `(city_zone, order_timestamp)` | Accelerates zone SLA dashboards & date-filtered aggregations |
| `idx_orders_rider_order_ts` | B-tree `(rider_id, order_timestamp)` | Accelerates rider timeline queries |
| `idx_orders_rider_deliv_ts` | B-tree `(rider_id, delivered_at DESC, order_id DESC)` | Supports backward index scan for as-of 20-order rider history |
| `idx_orders_zone_deliv_ts` | B-tree `(city_zone, delivered_at DESC)` | Accelerates 1-hour completed zone lookups |
| `idx_orders_order_ts_brin` | BRIN `(order_timestamp)` (`pages_per_range = 64`) | Compact block-range index exploiting chronological insert ordering |
