# DeliverIQ AI — PostgreSQL Partitioning, Indexing & Query-Plan Performance

PostgreSQL serves as both the canonical training warehouse (`500,000` orders) and the live query engine backing FastAPI analytics and Delay Intelligence.

![DeliverIQ AI Database Architecture](./diagrams/03-database-architecture.svg)

---

## 1. Monthly Range Partitioning (`sql/schema.sql`)

`historical_orders` uses declarative PostgreSQL 17 partitioning (`PARTITION BY RANGE (order_timestamp)`) with **12 monthly child partitions** (`historical_orders_2022_02` through `historical_orders_2023_01`) plus `historical_orders_default`:

- **Why Monthly Partitions?** With ~40k–45k orders per month, monthly bounds match executive date-range analytics and chronological train/validation/sealed-test windows (`2022-10` validation boundary, `2022-12` sealed-test cutoff).
- **Archival Lifecycle:** Aging months can be dropped or archived via `ALTER TABLE historical_orders DETACH PARTITION ...` without full-table vacuum bloat.
- **Maintenance Trade-off:** Requires pre-creating future month tables before ingestion (`historical_orders_default` catches unexpected dates) and including `order_timestamp` in the composite primary key `(order_id, order_timestamp)`.

---

## 2. Index Design Rationale (`sql/indexes.sql`)

| Index Name | Definition | Target Workload |
|---|---|---|
| `idx_orders_zone_ts` | B-tree `(city_zone, order_timestamp)` | Zone SLA rollups & date-filtered Delay Intelligence |
| `idx_orders_rider_order_ts` | B-tree `(rider_id, order_timestamp)` | Courier chronological order timelines |
| `idx_orders_rider_deliv_ts` | B-tree `(rider_id, delivered_at DESC, order_id DESC)` | Leakage-safe backward index scan (`delivered_at < prediction_timestamp`) |
| `idx_orders_zone_deliv_ts` | B-tree `(city_zone, delivered_at DESC)` | Previous-1-hour completed zone completion statistics |
| `idx_orders_order_ts_brin` | BRIN `(order_timestamp)` (`pages_per_range = 64`) | Compact time-range scans exploiting chronological insert order |

---

## 3. Observed `EXPLAIN ANALYZE` Benchmarks (`benchmarks/explain_analyze_summary.json`)

Executed over all **`500,000`** rows via `scripts/run_db_benchmarks.py` (`sql/query_benchmarks.sql`), dropping/recreating secondary indexes and running `ANALYZE historical_orders`:

| Query | Before Indexing | After Indexing + `ANALYZE` | Speedup | Plan Node Shift |
|---|---:|---:|---:|---|
| **Q1: Zone-Month SLA Aggregation** | `31.93 ms` | `3.21 ms` | **9.96x** | `Seq Scan` → `Bitmap Heap / Index Scan` (touches only `1/13` partition: `historical_orders_2022_10`) |
| **Q2: Rider As-Of 20-Order Window** | `3,346.26 ms` | `1.61 ms` | **2,082.30x** | Full `Append + Sort + Seq Scan` → `Index Scan + Merge Append + Limit` (`idx_orders_rider_deliv_ts`) |
| **Q3: Zone Previous-1h Lookup** | `130.62 ms` | `0.57 ms` | **231.18x** | `Parallel Seq Scan` → `Index Scan` (`idx_orders_zone_deliv_ts`) |

Full plan JSON outputs are preserved in [benchmarks/explain_analyze_before.json](../benchmarks/explain_analyze_before.json) and [benchmarks/explain_analyze_after.json](../benchmarks/explain_analyze_after.json). See [sql-feature-engineering.md](./sql-feature-engineering.md) for the exact SQL window query.
