"""Chunked PostgreSQL loader for canonical DeliverIQ historical orders.

Populates normalized lookup tables (`city_zones_ref`, `restaurants_ref`, `riders_ref`)
and streams `data/processed/historical_orders.parquet` in chunks via psycopg COPY
so all 500,000 rows load quickly without holding duplicate copies in RAM.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

import pandas as pd
import pyarrow.parquet as pq
import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings, normalize_database_url

FACT_COLUMNS = [
    "order_id",
    "order_timestamp",
    "prediction_timestamp",
    "city",
    "raw_city_name",
    "canonical_city_name",
    "urbanization_category",
    "city_zone",
    "restaurant_id",
    "rider_id",
    "latitude",
    "longitude",
    "location_precision",
    "restaurant_lat",
    "restaurant_lon",
    "customer_lat",
    "customer_lon",
    "distance_km",
    "estimated_prep_time_min",
    "actual_prep_time_min",
    "pickup_timestamp",
    "delivered_at",
    "weather_condition",
    "temperature_c",
    "rainfall_mm",
    "traffic_level",
    "rider_rating",
    "rider_age",
    "active_rider_orders",
    "vehicle_type",
    "vehicle_condition",
    "order_type",
    "order_hour",
    "order_day",
    "is_weekend",
    "is_peak_hour",
    "is_festival",
    "festival_name",
    "rider_hist_avg_20",
    "rider_hist_order_count",
    "zone_prev_hour_avg_delivery",
    "zone_prev_hour_order_count",
    "actual_delivery_time_min",
    "data_source",
    "is_synthetic",
    "split",
]


def _apply_sql_file(conn: psycopg.Connection, path: Path) -> None:
    sql_text = path.read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql_text)
    conn.commit()


def _iter_rows_for_copy(df: pd.DataFrame) -> Iterable[tuple]:
    # Ensure NaN/NaT -> None for PostgreSQL COPY
    clean = df[FACT_COLUMNS].copy()
    for ts_col in ["order_timestamp", "prediction_timestamp", "pickup_timestamp", "delivered_at"]:
        clean[ts_col] = pd.to_datetime(clean[ts_col], utc=True)

    # Convert to Python objects with None for nulls
    records = clean.astype(object).where(pd.notna(clean), None).itertuples(index=False, name=None)
    return records


def extract_reference_tables(pq_path: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Extract normalized lookup tables (zones, restaurants, riders) from canonical Parquet."""
    ref_cols = [
        "city",
        "canonical_city_name",
        "city_zone",
        "restaurant_id",
        "restaurant_lat",
        "restaurant_lon",
        "rider_id",
        "vehicle_type",
    ]
    ref_df = pd.read_parquet(pq_path, columns=ref_cols)
    zones_df = (
        ref_df.groupby(["city_zone", "city", "canonical_city_name"], as_index=False)[["restaurant_lat", "restaurant_lon"]]
        .mean()
    )
    zones_df["zone_sector"] = zones_df["city_zone"].str.split(" - ").str[-1].where(
        zones_df["city_zone"].str.contains(" - "), "Central"
    )
    zones_df = zones_df[["city_zone", "city", "canonical_city_name", "zone_sector", "restaurant_lat", "restaurant_lon"]]

    rest_df = (
        ref_df[["restaurant_id", "city", "city_zone", "restaurant_lat", "restaurant_lon"]]
        .drop_duplicates(subset=["restaurant_id"], keep="first")
    )
    rider_df = (
        ref_df[["rider_id", "city", "vehicle_type"]]
        .drop_duplicates(subset=["rider_id"], keep="first")
    )
    return zones_df, rest_df, rider_df


def load_database(
    parquet_path: Path | None = None,
    chunk_size: int = 50000,
    truncate_first: bool = True,
    apply_indexes: bool = False,
    database_url: str | None = None,
) -> int:
    settings = get_settings()
    data_dir = settings.resolve_path(settings.data_dir)
    pq_path = parquet_path or (data_dir / "processed" / "historical_orders.parquet")
    if not pq_path.exists():
        raise FileNotFoundError(f"Missing processed dataset at {pq_path}")

    conn_url = normalize_database_url(database_url or settings.database_url)
    parsed = urlparse(conn_url)
    host_display = parsed.hostname or settings.postgres_host
    port_display = parsed.port or settings.postgres_port
    db_display = (parsed.path or "").lstrip("/") or settings.postgres_db

    t0 = time.time()
    print(f"Connecting to PostgreSQL at {host_display}:{port_display}/{db_display}...")
    with psycopg.connect(conn_url, connect_timeout=15) as conn:
        _apply_sql_file(conn, PROJECT_ROOT / "sql" / "schema.sql")
        if truncate_first:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE historical_orders, restaurants_ref, riders_ref, city_zones_ref CASCADE;")
            conn.commit()

        # Pass 1: Extract distinct reference entities using minimal column projection
        print("Populating reference tables (city_zones_ref, restaurants_ref, riders_ref)...")
        zones_df, rest_df, rider_df = extract_reference_tables(pq_path)

        with conn.cursor() as cur:
            with cur.copy(
                "COPY city_zones_ref (city_zone, city, canonical_city_name, zone_sector, centroid_lat, centroid_lon) FROM STDIN"
            ) as copy:
                for row in zones_df.astype(object).where(pd.notna(zones_df), None).itertuples(index=False, name=None):
                    copy.write_row(row)

            with cur.copy(
                "COPY restaurants_ref (restaurant_id, city, city_zone, restaurant_lat, restaurant_lon) FROM STDIN"
            ) as copy:
                for row in rest_df.astype(object).where(pd.notna(rest_df), None).itertuples(index=False, name=None):
                    copy.write_row(row)

            with cur.copy(
                "COPY riders_ref (rider_id, primary_city, vehicle_type) FROM STDIN"
            ) as copy:
                for row in rider_df.astype(object).where(pd.notna(rider_df), None).itertuples(index=False, name=None):
                    copy.write_row(row)
        conn.commit()
        print(
            f"Loaded {len(zones_df):,} zones, {len(rest_df):,} restaurants, {len(rider_df):,} riders."
        )

        # Pass 2: Chunked streaming COPY into partitioned historical_orders
        pf = pq.ParquetFile(pq_path)
        total_loaded = 0
        copy_sql = f"COPY historical_orders ({', '.join(FACT_COLUMNS)}) FROM STDIN"
        for batch in pf.iter_batches(batch_size=chunk_size, columns=FACT_COLUMNS):
            chunk_df = batch.to_pandas()
            with conn.cursor() as cur:
                with cur.copy(copy_sql) as copy:
                    for row in _iter_rows_for_copy(chunk_df):
                        copy.write_row(row)
            conn.commit()
            total_loaded += len(chunk_df)
            print(f"  Streamed {total_loaded:,} rows...", flush=True)

        if apply_indexes:
            print("Applying indexes from sql/indexes.sql...")
            _apply_sql_file(conn, PROJECT_ROOT / "sql" / "indexes.sql")

        with conn.cursor() as cur:
            cur.execute("ANALYZE historical_orders;")
        conn.commit()

    elapsed = round(time.time() - t0, 2)
    print(f"Loaded {total_loaded:,} historical orders into PostgreSQL in {elapsed}s.")
    return total_loaded


def main() -> None:
    parser = argparse.ArgumentParser(description="Load historical orders parquet into PostgreSQL.")
    parser.add_argument("--parquet", type=Path, default=None)
    parser.add_argument("--chunk-size", type=int, default=50000)
    parser.add_argument("--no-truncate", action="store_true")
    parser.add_argument("--apply-indexes", action="store_true")
    parser.add_argument("--database-url", type=str, default=None)
    args = parser.parse_args()
    load_database(
        parquet_path=args.parquet,
        chunk_size=args.chunk_size,
        truncate_first=not args.no_truncate,
        apply_indexes=args.apply_indexes,
        database_url=args.database_url,
    )


if __name__ == "__main__":
    main()
