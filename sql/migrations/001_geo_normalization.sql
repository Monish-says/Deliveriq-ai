-- ============================================================================
-- Migration 001: GEO-1 Canonical City & Spatial Zone Normalization
-- Safely upgrades existing PostgreSQL 500k rows in-place WITHOUT deleting
-- or losing any historical orders. Idempotent and transactional.
-- ============================================================================

BEGIN;

-- 1. Extend city_zones_ref to support spatial zones rather than urbanization tiers
ALTER TABLE city_zones_ref ADD COLUMN IF NOT EXISTS canonical_city_name VARCHAR(64);
ALTER TABLE city_zones_ref ADD COLUMN IF NOT EXISTS zone_sector VARCHAR(32);
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'city_zones_ref' AND column_name = 'urban_tier'
    ) THEN
        ALTER TABLE city_zones_ref ALTER COLUMN urban_tier DROP NOT NULL;
    END IF;
END $$;

-- 2. Add canonical geographical fields onto historical_orders
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS raw_city_name VARCHAR(96);
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS canonical_city_name VARCHAR(64);
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS urbanization_category VARCHAR(32);
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION;
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION;
ALTER TABLE historical_orders ADD COLUMN IF NOT EXISTS location_precision VARCHAR(48);

-- 3. Preserve pre-migration urbanization tier & raw city label before updating city_zone
UPDATE historical_orders
SET
    raw_city_name = COALESCE(
        raw_city_name,
        CASE
            WHEN NOT is_synthetic AND SPLIT_PART(city_zone, ' - ', 2) = 'Metropolitan'
                THEN REGEXP_REPLACE(rider_id, '^ZOM-([A-Z]+)RES.*$', '\1') || ' | Metropolitian'
            WHEN NOT is_synthetic
                THEN REGEXP_REPLACE(rider_id, '^ZOM-([A-Z]+)RES.*$', '\1') || ' | ' || SPLIT_PART(city_zone, ' - ', 2)
            ELSE city || ' | ' || COALESCE(NULLIF(SPLIT_PART(city_zone, ' - ', 2), ''), 'Metropolitan')
        END
    ),
    canonical_city_name = COALESCE(canonical_city_name, city),
    urbanization_category = COALESCE(
        urbanization_category,
        CASE
            WHEN SPLIT_PART(city_zone, ' - ', 2) IN ('Metropolitan', 'Urban', 'Semi-Urban')
                THEN SPLIT_PART(city_zone, ' - ', 2)
            ELSE 'Metropolitan'
        END
    ),
    latitude = COALESCE(latitude, restaurant_lat),
    longitude = COALESCE(longitude, restaurant_lon),
    location_precision = COALESCE(
        location_precision,
        CASE WHEN is_synthetic THEN 'simulated_city_centroid_offset' ELSE 'observed_gps' END
    );

-- 4. Reference table of canonical city centroids matching app/ml/geo.py
CREATE TEMP TABLE tmp_city_centroids (
    canonical_city VARCHAR(64) PRIMARY KEY,
    c_lat DOUBLE PRECISION,
    c_lon DOUBLE PRECISION
) ON COMMIT DROP;

INSERT INTO tmp_city_centroids VALUES
    ('Agra', 27.161661, 78.042990),
    ('Aurangabad', 19.875908, 75.346017),
    ('Bengaluru', 12.970221, 77.640489),
    ('Bhopal', 23.232357, 77.429845),
    ('Chennai', 13.029780, 80.242439),
    ('Coimbatore', 11.010375, 76.976494),
    ('Dehradun', 30.342509, 78.061187),
    ('Goa', 15.544419, 73.766668),
    ('Hyderabad', 17.431477, 78.400350),
    ('Indore', 22.745049, 75.887648),
    ('Jaipur', 26.905190, 75.794592),
    ('Kanpur', 26.476368, 80.320708),
    ('Kochi', 9.987090, 76.296783),
    ('Kolkata', 22.539064, 88.365507),
    ('Ludhiana', 30.893244, 75.821817),
    ('Mumbai', 19.121999, 72.834715),
    ('Mysuru', 12.323194, 76.627961),
    ('Prayagraj', 25.451646, 81.834841),
    ('Pune', 18.546258, 73.842527),
    ('Ranchi', 23.359194, 85.325447),
    ('Surat', 21.171060, 72.789292),
    ('Vadodara', 22.310526, 73.167788);

-- 5. Populate new spatial delivery zones into city_zones_ref before FK updates
INSERT INTO city_zones_ref (city_zone, city, canonical_city_name, zone_sector, centroid_lat, centroid_lon)
SELECT
    o.canonical_city_name || ' - ' || sec.zone_sector AS city_zone,
    o.canonical_city_name AS city,
    o.canonical_city_name,
    sec.zone_sector,
    ROUND(AVG(o.latitude)::numeric, 6)::double precision,
    ROUND(AVG(o.longitude)::numeric, 6)::double precision
FROM historical_orders o
JOIN tmp_city_centroids tc ON tc.canonical_city = o.canonical_city_name
CROSS JOIN LATERAL (
    SELECT CASE
        WHEN ABS(o.latitude - tc.c_lat) <= 0.015 AND ABS(o.longitude - tc.c_lon) <= 0.015 THEN 'Central'
        WHEN o.latitude >= tc.c_lat AND o.longitude >= tc.c_lon THEN 'North-East'
        WHEN o.latitude >= tc.c_lat AND o.longitude <  tc.c_lon THEN 'North-West'
        WHEN o.latitude <  tc.c_lat AND o.longitude >= tc.c_lon THEN 'South-East'
        ELSE 'South-West'
    END AS zone_sector
) sec
GROUP BY o.canonical_city_name, sec.zone_sector
ON CONFLICT (city_zone) DO UPDATE SET
    city = EXCLUDED.city,
    canonical_city_name = EXCLUDED.canonical_city_name,
    zone_sector = EXCLUDED.zone_sector,
    centroid_lat = EXCLUDED.centroid_lat,
    centroid_lon = EXCLUDED.centroid_lon;

-- 6. Re-assign restaurants_ref.city_zone to spatial zone
UPDATE restaurants_ref r
SET city_zone = r.city || ' - ' || CASE
    WHEN ABS(r.restaurant_lat - tc.c_lat) <= 0.015 AND ABS(r.restaurant_lon - tc.c_lon) <= 0.015 THEN 'Central'
    WHEN r.restaurant_lat >= tc.c_lat AND r.restaurant_lon >= tc.c_lon THEN 'North-East'
    WHEN r.restaurant_lat >= tc.c_lat AND r.restaurant_lon <  tc.c_lon THEN 'North-West'
    WHEN r.restaurant_lat <  tc.c_lat AND r.restaurant_lon >= tc.c_lon THEN 'South-East'
    ELSE 'South-West'
END
FROM tmp_city_centroids tc
WHERE tc.canonical_city = r.city;

-- 7. Re-assign historical_orders.city_zone to coordinate-grounded spatial sector
UPDATE historical_orders o
SET city_zone = o.canonical_city_name || ' - ' || CASE
    WHEN ABS(o.latitude - tc.c_lat) <= 0.015 AND ABS(o.longitude - tc.c_lon) <= 0.015 THEN 'Central'
    WHEN o.latitude >= tc.c_lat AND o.longitude >= tc.c_lon THEN 'North-East'
    WHEN o.latitude >= tc.c_lat AND o.longitude <  tc.c_lon THEN 'North-West'
    WHEN o.latitude <  tc.c_lat AND o.longitude >= tc.c_lon THEN 'South-East'
    ELSE 'South-West'
END
FROM tmp_city_centroids tc
WHERE tc.canonical_city = o.canonical_city_name;

-- 8. Remove obsolete urbanization-conflated rows from city_zones_ref
DELETE FROM city_zones_ref WHERE zone_sector IS NULL;

-- 9. Enforce NOT NULL and CHECK constraints cleanly
ALTER TABLE city_zones_ref ALTER COLUMN canonical_city_name SET NOT NULL;
ALTER TABLE city_zones_ref ALTER COLUMN zone_sector SET NOT NULL;
ALTER TABLE historical_orders ALTER COLUMN raw_city_name SET NOT NULL;
ALTER TABLE historical_orders ALTER COLUMN canonical_city_name SET NOT NULL;
ALTER TABLE historical_orders ALTER COLUMN urbanization_category SET NOT NULL;
ALTER TABLE historical_orders ALTER COLUMN location_precision SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_orders_urbanization_category') THEN
        ALTER TABLE historical_orders
            ADD CONSTRAINT chk_orders_urbanization_category
            CHECK (urbanization_category IN ('Metropolitan', 'Urban', 'Semi-Urban'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_orders_location_precision') THEN
        ALTER TABLE historical_orders
            ADD CONSTRAINT chk_orders_location_precision
            CHECK (location_precision IN ('observed_gps', 'simulated_city_centroid_offset'));
    END IF;
END $$;

COMMIT;

ANALYZE city_zones_ref;
ANALYZE restaurants_ref;
ANALYZE historical_orders;
