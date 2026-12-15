-- ============================================================================
-- DeliverIQ AI — PostgreSQL 17 Schema with Monthly Range Partitioning
-- Includes separated canonical city, urbanization category, and spatial zone fields
-- ============================================================================

CREATE TABLE IF NOT EXISTS city_zones_ref (
    city_zone           VARCHAR(96) PRIMARY KEY,
    city                VARCHAR(64) NOT NULL,
    canonical_city_name VARCHAR(64) NOT NULL,
    zone_sector         VARCHAR(32) NOT NULL CHECK (zone_sector IN ('Central', 'North-East', 'North-West', 'South-East', 'South-West')),
    centroid_lat        DOUBLE PRECISION,
    centroid_lon        DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS restaurants_ref (
    restaurant_id   VARCHAR(64) PRIMARY KEY,
    city            VARCHAR(64) NOT NULL,
    city_zone       VARCHAR(96) NOT NULL REFERENCES city_zones_ref(city_zone),
    restaurant_lat  DOUBLE PRECISION,
    restaurant_lon  DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS riders_ref (
    rider_id        VARCHAR(64) PRIMARY KEY,
    primary_city    VARCHAR(64) NOT NULL,
    vehicle_type    VARCHAR(32) NOT NULL CHECK (vehicle_type IN ('motorcycle', 'scooter', 'electric_scooter', 'bicycle'))
);

-- Monthly range-partitioned historical orders fact table
CREATE TABLE IF NOT EXISTS historical_orders (
    order_id                    VARCHAR(64) NOT NULL,
    order_timestamp             TIMESTAMPTZ NOT NULL,
    prediction_timestamp        TIMESTAMPTZ NOT NULL,
    city                        VARCHAR(64) NOT NULL,
    raw_city_name               VARCHAR(96) NOT NULL,
    canonical_city_name         VARCHAR(64) NOT NULL,
    urbanization_category       VARCHAR(32) NOT NULL CHECK (urbanization_category IN ('Metropolitan', 'Urban', 'Semi-Urban')),
    city_zone                   VARCHAR(96) NOT NULL REFERENCES city_zones_ref(city_zone),
    restaurant_id               VARCHAR(64) NOT NULL REFERENCES restaurants_ref(restaurant_id),
    rider_id                    VARCHAR(64) NOT NULL REFERENCES riders_ref(rider_id),
    latitude                    DOUBLE PRECISION,
    longitude                   DOUBLE PRECISION,
    location_precision          VARCHAR(48) NOT NULL DEFAULT 'observed_gps'
                                CHECK (location_precision IN ('observed_gps', 'simulated_city_centroid_offset')),
    restaurant_lat              DOUBLE PRECISION,
    restaurant_lon              DOUBLE PRECISION,
    customer_lat                DOUBLE PRECISION,
    customer_lon                DOUBLE PRECISION,
    distance_km                 DOUBLE PRECISION NOT NULL CHECK (distance_km > 0 AND distance_km <= 50),
    estimated_prep_time_min     DOUBLE PRECISION NOT NULL CHECK (estimated_prep_time_min > 0 AND estimated_prep_time_min <= 120),
    actual_prep_time_min        DOUBLE PRECISION CHECK (actual_prep_time_min IS NULL OR (actual_prep_time_min >= 0 AND actual_prep_time_min <= 180)),
    pickup_timestamp            TIMESTAMPTZ,
    delivered_at                TIMESTAMPTZ,
    weather_condition           VARCHAR(32) NOT NULL,
    temperature_c               DOUBLE PRECISION CHECK (temperature_c IS NULL OR (temperature_c BETWEEN -20 AND 60)),
    rainfall_mm                 DOUBLE PRECISION CHECK (rainfall_mm IS NULL OR (rainfall_mm >= 0 AND rainfall_mm <= 500)),
    traffic_level               VARCHAR(16) NOT NULL CHECK (traffic_level IN ('Low', 'Medium', 'High', 'Jam')),
    rider_rating                DOUBLE PRECISION CHECK (rider_rating IS NULL OR (rider_rating BETWEEN 1.0 AND 5.0)),
    rider_age                   DOUBLE PRECISION CHECK (rider_age IS NULL OR (rider_age BETWEEN 16 AND 80)),
    active_rider_orders         INTEGER NOT NULL CHECK (active_rider_orders BETWEEN 1 AND 10),
    vehicle_type                VARCHAR(32) NOT NULL CHECK (vehicle_type IN ('motorcycle', 'scooter', 'electric_scooter', 'bicycle')),
    vehicle_condition           INTEGER NOT NULL CHECK (vehicle_condition BETWEEN 0 AND 3),
    order_type                  VARCHAR(32) NOT NULL,
    order_hour                  SMALLINT NOT NULL CHECK (order_hour BETWEEN 0 AND 23),
    order_day                   SMALLINT NOT NULL CHECK (order_day BETWEEN 0 AND 6),
    is_weekend                  BOOLEAN NOT NULL,
    is_peak_hour                BOOLEAN NOT NULL,
    is_festival                 BOOLEAN NOT NULL,
    festival_name               VARCHAR(96),
    rider_hist_avg_20           DOUBLE PRECISION,
    rider_hist_order_count      INTEGER NOT NULL DEFAULT 0 CHECK (rider_hist_order_count >= 0),
    zone_prev_hour_avg_delivery DOUBLE PRECISION,
    zone_prev_hour_order_count  INTEGER NOT NULL DEFAULT 0 CHECK (zone_prev_hour_order_count >= 0),
    actual_delivery_time_min    DOUBLE PRECISION NOT NULL CHECK (actual_delivery_time_min > 0 AND actual_delivery_time_min <= 240),
    data_source                 VARCHAR(64) NOT NULL,
    is_synthetic                BOOLEAN NOT NULL,
    split                       VARCHAR(16) NOT NULL DEFAULT 'train' CHECK (split IN ('train', 'val', 'sealed_test')),
    PRIMARY KEY (order_id, order_timestamp),
    CHECK (prediction_timestamp >= order_timestamp),
    CHECK (delivered_at IS NULL OR delivered_at >= order_timestamp)
) PARTITION BY RANGE (order_timestamp);

-- Monthly partitions spanning 2022-02 through 2023-02 (UTC-aligned month boundaries)
CREATE TABLE IF NOT EXISTS historical_orders_2022_02 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-02-01 00:00:00+00') TO ('2022-03-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_03 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-03-01 00:00:00+00') TO ('2022-04-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_04 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-04-01 00:00:00+00') TO ('2022-05-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_05 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-05-01 00:00:00+00') TO ('2022-06-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_06 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-06-01 00:00:00+00') TO ('2022-07-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_07 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-07-01 00:00:00+00') TO ('2022-08-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_08 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-08-01 00:00:00+00') TO ('2022-09-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_09 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-09-01 00:00:00+00') TO ('2022-10-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_10 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-10-01 00:00:00+00') TO ('2022-11-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_11 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-11-01 00:00:00+00') TO ('2022-12-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2022_12 PARTITION OF historical_orders
    FOR VALUES FROM ('2022-12-01 00:00:00+00') TO ('2023-01-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_2023_01 PARTITION OF historical_orders
    FOR VALUES FROM ('2023-01-01 00:00:00+00') TO ('2023-02-01 00:00:00+00');
CREATE TABLE IF NOT EXISTS historical_orders_default PARTITION OF historical_orders
    DEFAULT;
