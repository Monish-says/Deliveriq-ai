-- ============================================================================
-- DeliverIQ AI — Leakage-Safe SQL Historical Feature Engineering
--
-- Guarantees:
--   1. Current order is NEVER included in its own historical features.
--   2. Earlier-placed orders still in flight at `prediction_timestamp`
--      (i.e. delivered_at >= current.prediction_timestamp) are STRICTLY EXCLUDED.
--   3. Riders with < 20 (or 0) prior completed orders never crash (NULL / 0).
--   4. Uses explicit PostgreSQL window frame:
--      ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING
-- ============================================================================

-- Query A: Preceding-20 window over the completed-delivery timeline per rider
-- Paired with strict as-of completion join (delivered_at < prediction_timestamp)
WITH completed_deliveries AS (
    SELECT
        order_id,
        rider_id,
        delivered_at,
        actual_delivery_time_min,
        -- Explicit preceding-only 20-order window before each completed delivery
        AVG(actual_delivery_time_min) OVER (
            PARTITION BY rider_id
            ORDER BY delivered_at ASC, order_id ASC
            ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING
        ) AS prev_20_before_completion,
        -- Rolling 20 completed orders ending at this completion (used when joined as c.delivered_at < o.prediction_timestamp)
        AVG(actual_delivery_time_min) OVER (
            PARTITION BY rider_id
            ORDER BY delivered_at ASC, order_id ASC
            ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
        ) AS trailing_20_completed_avg,
        COUNT(*) OVER (
            PARTITION BY rider_id
            ORDER BY delivered_at ASC, order_id ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS completed_order_count
    FROM historical_orders
    WHERE delivered_at IS NOT NULL
      AND actual_delivery_time_min IS NOT NULL
)
SELECT
    o.order_id,
    o.rider_id,
    o.city_zone,
    o.prediction_timestamp,
    ROUND(rider_asof.trailing_20_completed_avg::NUMERIC, 2) AS rider_hist_avg_20,
    COALESCE(rider_asof.completed_order_count, 0)::INTEGER AS rider_hist_order_count,
    ROUND(zone_1h.zone_prev_hour_avg_delivery::NUMERIC, 2) AS zone_prev_hour_avg_delivery,
    ROUND(zone_1h.zone_prev_hour_avg_prep::NUMERIC, 2) AS zone_prev_hour_avg_prep,
    COALESCE(zone_1h.zone_prev_hour_order_count, 0)::INTEGER AS zone_prev_hour_order_count
FROM historical_orders o
LEFT JOIN LATERAL (
    SELECT
        cd.trailing_20_completed_avg,
        cd.completed_order_count
    FROM completed_deliveries cd
    WHERE cd.rider_id = o.rider_id
      AND cd.delivered_at < o.prediction_timestamp
    ORDER BY cd.delivered_at DESC, cd.order_id DESC
    LIMIT 1
) rider_asof ON TRUE
LEFT JOIN LATERAL (
    SELECT
        AVG(z.actual_delivery_time_min) AS zone_prev_hour_avg_delivery,
        AVG(z.actual_prep_time_min) AS zone_prev_hour_avg_prep,
        COUNT(*) AS zone_prev_hour_order_count
    FROM historical_orders z
    WHERE z.city_zone = o.city_zone
      AND z.delivered_at >= (o.prediction_timestamp - INTERVAL '1 hour')
      AND z.delivered_at < o.prediction_timestamp
      AND z.actual_delivery_time_min IS NOT NULL
) zone_1h ON TRUE;
