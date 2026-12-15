"""Seed a managed cloud PostgreSQL database (Neon / Aiven free tier) cleanly from local PostgreSQL or Parquet.

Uses direct `psycopg` COPY when port 5432 is reachable, and automatically falls back to
Neon's official HTTPS `/sql` endpoint when running behind firewalls blocking TCP 5432.
"""

from __future__ import annotations

import argparse
import getpass
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.rows import dict_row

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings, normalize_database_url
from scripts.load_database import FACT_COLUMNS, load_database

FACT_RECORDSET_TYPES = """
    order_id varchar(64),
    order_timestamp timestamptz,
    prediction_timestamp timestamptz,
    city varchar(64),
    raw_city_name varchar(96),
    canonical_city_name varchar(64),
    urbanization_category varchar(32),
    city_zone varchar(96),
    restaurant_id varchar(64),
    rider_id varchar(64),
    latitude double precision,
    longitude double precision,
    location_precision varchar(48),
    restaurant_lat double precision,
    restaurant_lon double precision,
    customer_lat double precision,
    customer_lon double precision,
    distance_km double precision,
    estimated_prep_time_min double precision,
    actual_prep_time_min double precision,
    pickup_timestamp timestamptz,
    delivered_at timestamptz,
    weather_condition varchar(32),
    temperature_c double precision,
    rainfall_mm double precision,
    traffic_level varchar(16),
    rider_rating double precision,
    rider_age double precision,
    active_rider_orders integer,
    vehicle_type varchar(32),
    vehicle_condition integer,
    order_type varchar(32),
    order_hour smallint,
    order_day smallint,
    is_weekend boolean,
    is_peak_hour boolean,
    is_festival boolean,
    festival_name varchar(96),
    rider_hist_avg_20 double precision,
    rider_hist_order_count integer,
    zone_prev_hour_avg_delivery double precision,
    zone_prev_hour_order_count integer,
    actual_delivery_time_min double precision,
    data_source varchar(64),
    is_synthetic boolean,
    split varchar(16)
"""


def _split_sql_statements(sql_path: Path) -> List[str]:
    raw_sql = sql_path.read_text(encoding="utf-8")
    no_comments = "\n".join(line for line in raw_sql.splitlines() if not line.strip().startswith("--"))
    return [stmt.strip() for stmt in no_comments.split(";") if stmt.strip()]


def _json_safe_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in row.items():
        if isinstance(v, datetime):
            out[k] = v.isoformat()
        elif isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out[k] = None
        else:
            out[k] = v
    return out


def _rows_to_json_str(rows: List[Dict[str, Any]]) -> str:
    return json.dumps([_json_safe_row(r) for r in rows], allow_nan=False)


def _neon_http_post(
    client: httpx.Client,
    sql_url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    retries: int = 4,
) -> Dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            resp = client.post(sql_url, headers=headers, json=payload, timeout=90.0)
            if resp.status_code >= 400:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:350]}")
            return resp.json()
        except Exception as exc:
            last_exc = exc
            if "HTTP 400:" in str(exc) or "quota" in str(exc).lower() or "storage" in str(exc).lower():
                raise
            if attempt < retries - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Neon HTTPS SQL request failed after {retries} attempts: {last_exc}") from last_exc


def seed_neon_from_local_pg_via_http(
    cloud_url: str,
    local_url: str,
    batch_size: int = 2000,
    apply_indexes: bool = True,
    workers: int = 4,
) -> tuple[int, str]:
    """Stream all tables from local PostgreSQL into Neon via HTTPS `/sql` endpoint."""
    parsed = urlparse(cloud_url)
    host = (parsed.hostname or "").replace("-pooler.", ".")
    if not host.endswith(".neon.tech"):
        raise RuntimeError(f"HTTPS fallback only supports *.neon.tech hosts (got {host}).")
    sql_url = f"https://{host}/sql"
    headers = {"Neon-Connection-String": cloud_url, "Content-Type": "application/json"}

    t0 = time.time()
    print(f"Streaming local PostgreSQL -> Neon HTTPS /sql ({host}) in batches of {batch_size:,} rows...", flush=True)

    with httpx.Client(limits=httpx.Limits(max_connections=max(8, workers * 2))) as client:
        schema_stmts = _split_sql_statements(PROJECT_ROOT / "sql" / "schema.sql")
        _neon_http_post(client, sql_url, headers, {"queries": [{"query": s} for s in schema_stmts]})

        with psycopg.connect(local_url, connect_timeout=5, row_factory=dict_row) as local_conn:
            with local_conn.cursor() as lcur:
                lcur.execute(
                    "SELECT city_zone, city, canonical_city_name, zone_sector, centroid_lat, centroid_lon FROM city_zones_ref"
                )
                zones_rows = lcur.fetchall()
                lcur.execute(
                    "SELECT restaurant_id, city, city_zone, restaurant_lat, restaurant_lon FROM restaurants_ref"
                )
                rest_rows = lcur.fetchall()
                lcur.execute("SELECT rider_id, primary_city, vehicle_type FROM riders_ref")
                rider_rows = lcur.fetchall()

            _neon_http_post(
                client,
                sql_url,
                headers,
                {
                    "query": (
                        "INSERT INTO city_zones_ref (city_zone, city, canonical_city_name, zone_sector, centroid_lat, centroid_lon) "
                        "SELECT * FROM json_to_recordset($1::json) AS t("
                        "city_zone varchar(96), city varchar(64), canonical_city_name varchar(64), "
                        "zone_sector varchar(32), centroid_lat double precision, centroid_lon double precision) "
                        "ON CONFLICT (city_zone) DO NOTHING"
                    ),
                    "params": [_rows_to_json_str(zones_rows)],
                },
            )
            for i in range(0, len(rest_rows), batch_size):
                _neon_http_post(
                    client,
                    sql_url,
                    headers,
                    {
                        "query": (
                            "INSERT INTO restaurants_ref (restaurant_id, city, city_zone, restaurant_lat, restaurant_lon) "
                            "SELECT * FROM json_to_recordset($1::json) AS t("
                            "restaurant_id varchar(64), city varchar(64), city_zone varchar(96), "
                            "restaurant_lat double precision, restaurant_lon double precision) "
                            "ON CONFLICT (restaurant_id) DO NOTHING"
                        ),
                        "params": [_rows_to_json_str(rest_rows[i : i + batch_size])],
                    },
                )
            for i in range(0, len(rider_rows), batch_size):
                _neon_http_post(
                    client,
                    sql_url,
                    headers,
                    {
                        "query": (
                            "INSERT INTO riders_ref (rider_id, primary_city, vehicle_type) "
                            "SELECT * FROM json_to_recordset($1::json) AS t("
                            "rider_id varchar(64), primary_city varchar(64), vehicle_type varchar(32)) "
                            "ON CONFLICT (rider_id) DO NOTHING"
                        ),
                        "params": [_rows_to_json_str(rider_rows[i : i + batch_size])],
                    },
                )
            print(
                f"Synced reference tables to Neon ({len(zones_rows):,} zones, {len(rest_rows):,} restaurants, {len(rider_rows):,} riders).",
                flush=True,
            )

            insert_sql = (
                f"INSERT INTO historical_orders ({', '.join(FACT_COLUMNS)}) "
                f"SELECT * FROM json_to_recordset($1::json) AS t({FACT_RECORDSET_TYPES}) "
                f"ON CONFLICT (order_id, order_timestamp) DO NOTHING"
            )

            def _upload_batch(rows: List[Dict[str, Any]]) -> int:
                _neon_http_post(client, sql_url, headers, {"query": insert_sql, "params": [_rows_to_json_str(rows)]})
                return len(rows)

            total_sent = 0
            pending = []
            select_sql = f"SELECT {', '.join(FACT_COLUMNS)} FROM historical_orders ORDER BY order_timestamp, order_id"
            with local_conn.cursor(name="stream_orders_cursor") as stream_cur:
                stream_cur.itersize = batch_size
                stream_cur.execute(select_sql)
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    while True:
                        rows = stream_cur.fetchmany(batch_size)
                        if not rows:
                            break
                        pending.append(pool.submit(_upload_batch, rows))
                        if len(pending) >= workers * 2:
                            done_fut = pending.pop(0)
                            total_sent += done_fut.result()
                            if total_sent % (batch_size * 10) == 0:
                                print(
                                    f"  Uploaded {total_sent:,} rows to Neon ({round(time.time() - t0, 1)}s)...",
                                    flush=True,
                                )
                    for fut in as_completed(pending):
                        total_sent += fut.result()

        if apply_indexes:
            print("Applying analytical indexes from sql/indexes.sql...", flush=True)
            for idx_stmt in _split_sql_statements(PROJECT_ROOT / "sql" / "indexes.sql"):
                _neon_http_post(client, sql_url, headers, {"query": idx_stmt})

        _neon_http_post(client, sql_url, headers, {"query": "ANALYZE historical_orders"})
        ver_res = _neon_http_post(
            client,
            sql_url,
            headers,
            {
                "query": (
                    "SELECT COUNT(*)::BIGINT AS cnt, "
                    "pg_size_pretty(pg_database_size(current_database())) AS db_size "
                    "FROM historical_orders"
                )
            },
        )
        row = ver_res["rows"][0]
        return int(row["cnt"]), str(row["db_size"])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed Neon / Aiven free-tier PostgreSQL with DeliverIQ historical orders + indexes."
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Cloud PostgreSQL URI with SSL (or set CLOUD_DATABASE_URL / DATABASE_URL env var).",
    )
    parser.add_argument("--chunk-size", type=int, default=15000)
    parser.add_argument("--http-batch-size", type=int, default=2000)
    parser.add_argument("--parquet", type=Path, default=None)
    parser.add_argument("--skip-indexes", action="store_true")
    args = parser.parse_args()

    raw_url = (
        args.database_url
        or os.getenv("CLOUD_DATABASE_URL")
        or os.getenv("DATABASE_URL")
        or getpass.getpass("Paste cloud PostgreSQL DATABASE_URL (e.g. Neon/Aiven sslmode=require URI): ")
    )
    db_url = normalize_database_url(raw_url)
    if not db_url or "localhost" in db_url or "127.0.0.1" in db_url:
        print("Error: expected a remote cloud PostgreSQL URI (not localhost).")
        return 1

    settings = get_settings()
    pq_path = args.parquet or (settings.resolve_path(settings.data_dir) / "processed" / "historical_orders.parquet")

    try:
        loaded = load_database(
            parquet_path=pq_path,
            chunk_size=args.chunk_size,
            truncate_first=True,
            apply_indexes=not args.skip_indexes,
            database_url=db_url,
        )
        with psycopg.connect(db_url, connect_timeout=15) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*)::BIGINT, pg_size_pretty(pg_database_size(current_database())) FROM historical_orders;"
                )
                cnt, size_str = cur.fetchone()
    except psycopg.OperationalError as exc:
        if ".neon.tech" not in db_url:
            raise
        print(f"Direct TCP 5432 unavailable ({exc}); switching to Neon HTTPS /sql loader...")
        cnt, size_str = seed_neon_from_local_pg_via_http(
            cloud_url=db_url,
            local_url=settings.database_url,
            batch_size=args.http_batch_size,
            apply_indexes=not args.skip_indexes,
        )
        loaded = cnt

    print(f"Cloud PostgreSQL verified: {cnt:,} historical orders ({size_str} total DB size, loaded={loaded:,}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
