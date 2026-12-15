-- ============================================================================
-- DeliverIQ AI — Query Plan & Partition Pruning Benchmark Suite
-- Executed before and after index creation by scripts/run_db_benchmarks.py
-- ============================================================================

-- Q1: Zone + Date Range Aggregation (Demonstrates Monthly Partition Pruning + idx_orders_zone_ts)
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT
    city_zone,
    COUNT(*) AS total_orders,
    ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_delivery_min,
    ROUND(AVG(CASE WHEN actual_delivery_time_min >= 35 THEN 1.0 ELSE 0.0 END)::NUMERIC * 100, 2) AS delay_pct
FROM historical_orders
WHERE city_zone = 'Mumbai - Central'
  AND order_timestamp >= '2022-10-01 00:00:00+00'
  AND order_timestamp <  '2022-11-01 00:00:00+00'
GROUP BY city_zone;

-- Q2: Rider As-Of Completed History Lookup (Demonstrates idx_orders_rider_deliv_ts)
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT
    o.order_id,
    o.rider_id,
    o.prediction_timestamp,
    (
        SELECT ROUND(AVG(sub.actual_delivery_time_min)::NUMERIC, 2)
        FROM (
            SELECT c.actual_delivery_time_min
            FROM historical_orders c
            WHERE c.rider_id = o.rider_id
              AND c.delivered_at < o.prediction_timestamp
            ORDER BY c.delivered_at DESC, c.order_id DESC
            LIMIT 20
        ) sub
    ) AS rider_hist_avg_20
FROM historical_orders o
WHERE o.rider_id = 'SYN-MUM-RDR0001'
  AND o.order_timestamp >= '2022-10-01 00:00:00+00'
  AND o.order_timestamp <  '2022-11-01 00:00:00+00'
LIMIT 25;

-- Q3: Chronological Window Scan + Zone 1-Hour Prior Completion Check (Demonstrates BRIN / Partition Pruning)
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT
    COUNT(*) AS completed_last_hour,
    ROUND(AVG(actual_delivery_time_min)::NUMERIC, 2) AS avg_min
FROM historical_orders
WHERE city_zone = 'Bengaluru - Central'
  AND delivered_at >= '2022-10-24 13:00:00+00'
  AND delivered_at <  '2022-10-24 14:00:00+00';
