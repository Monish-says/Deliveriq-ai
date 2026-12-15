-- ============================================================================
-- DeliverIQ AI — Evidence-Backed Indexes for 500k Partitioned Orders
-- ============================================================================

-- 1. Composite B-tree for zone analytics, peak filtering, and time-range queries
CREATE INDEX IF NOT EXISTS idx_orders_zone_ts
    ON historical_orders (city_zone, order_timestamp);

-- 2. Composite B-tree for rider timeline lookups
CREATE INDEX IF NOT EXISTS idx_orders_rider_order_ts
    ON historical_orders (rider_id, order_timestamp);

-- 3. Composite B-tree for leakage-safe as-of completed rider history lookup (delivered_at < prediction_timestamp)
CREATE INDEX IF NOT EXISTS idx_orders_rider_deliv_ts
    ON historical_orders (rider_id, delivered_at DESC, order_id DESC);

-- 4. Composite B-tree for previous-1-hour completed zone aggregation
CREATE INDEX IF NOT EXISTS idx_orders_zone_deliv_ts
    ON historical_orders (city_zone, delivered_at DESC);

-- 5. BRIN index on order_timestamp leveraging chronological physical clustering
CREATE INDEX IF NOT EXISTS idx_orders_order_ts_brin
    ON historical_orders USING BRIN (order_timestamp) WITH (pages_per_range = 64);
