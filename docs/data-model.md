# DeliverIQ AI — Canonical Data Model

## Relational & Partitioned Schema (`sql/schema.sql`)

DeliverIQ AI separates normalized dimension tables from a partitioned `historical_orders` fact table designed for fast single-table analytics and ML extraction:

![DeliverIQ AI Database Architecture](./diagrams/03-database-architecture.svg)

```mermaid
erDiagram
    city_zones_ref ||--o{ restaurants_ref : "hosts"
    city_zones_ref ||--o{ historical_orders : "categorizes"
    restaurants_ref ||--o{ historical_orders : "receives"
    riders_ref ||--o{ historical_orders : "delivers"

    city_zones_ref {
        varchar city_zone PK
        varchar city
        varchar canonical_city_name
        varchar zone_sector
        double centroid_lat
        double centroid_lon
    }
    restaurants_ref {
        varchar restaurant_id PK
        varchar city
        varchar city_zone FK
        double restaurant_lat
        double restaurant_lon
    }
    riders_ref {
        varchar rider_id PK
        varchar primary_city
        varchar vehicle_type
    }
    historical_orders {
        varchar order_id PK
        timestamptz order_timestamp PK
        timestamptz prediction_timestamp
        varchar canonical_city_name
        varchar urbanization_category
        varchar city_zone FK
        varchar restaurant_id FK
        varchar rider_id FK
        double distance_km
        double actual_delivery_time_min
        boolean is_synthetic
        varchar split
    }
```

---

## Why Use Reference Tables + Wide Partitioned Fact Table?

- **Integrity Across 500,000 Rows:** Foreign keys to `city_zones_ref` (`110` spatial zones across `22` canonical cities), `restaurants_ref`, and `riders_ref` prevent spelling drift between fact records.
- **Fast Option Lookups:** `/api/v1/options` loads cities, sectors, and zone baselines cleanly without scanning 500k rows.
- **Zero-Join ML Training Queries:** Wide denormalized fact columns allow `app/ml/train.py` and `sql/features.sql` to extract chronological splits cleanly from `historical_orders`.

---

## Prediction-Time vs Post-Prediction Column Boundary

| Availability | Columns | Usage |
|---|---|---|
| **Prediction Point (`order_acceptance`)** | `distance_km`, `estimated_prep_time_min`, `order_hour`, `order_day`, `is_weekend`, `is_peak_hour`, `is_festival`, `weather_condition`, `temperature_c`, `rainfall_mm`, `traffic_level`, `rider_rating`, `active_rider_orders`, `vehicle_type`, `vehicle_condition`, `order_type`, `city`, `urbanization_category`, `city_zone`, causal `rider_hist_avg_20`, `rider_hist_order_count`, `zone_prev_hour_avg_delivery`, `zone_prev_hour_order_count` | Permitted in ML training (`32` model features), validation, sealed-test inference, and `/api/v1/predict`. |
| **Post-Prediction Outcomes** | `actual_prep_time_min`, `pickup_timestamp`, `delivered_at`, `actual_delivery_time_min` | Strictly blocked from ML features (`LEAKAGE_AND_ID_COLUMNS`). Used solely as ground truth or strictly earlier completed outcomes (`c.delivered_at < o.prediction_timestamp`). |
| **Provenance & Geo Flags** | `data_source`, `is_synthetic`, `split`, `raw_city_name`, `location_precision` | Separates `zomato_hf_allenborochin` (`is_synthetic=false`) from `deliveriq_synthetic_v1` (`is_synthetic=true`) and `observed_gps` vs `simulated_city_centroid_offset`. |
