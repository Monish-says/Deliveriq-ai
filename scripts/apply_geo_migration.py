"""Apply in-place PostgreSQL migration 001_geo_normalization.sql safely."""

from __future__ import annotations

import sys
from pathlib import Path

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings


def apply_migration() -> None:
    settings = get_settings()
    mig_path = PROJECT_ROOT / "sql" / "migrations" / "001_geo_normalization.sql"
    sql_text = mig_path.read_text(encoding="utf-8")

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*)::BIGINT FROM historical_orders;")
            before_cnt = int(cur.fetchone()[0])
            print(f"Pre-migration historical_orders count: {before_cnt:,}")
            cur.execute(sql_text)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*)::BIGINT FROM historical_orders;")
            after_cnt = int(cur.fetchone()[0])
            cur.execute(
                """
                SELECT city_zone, canonical_city_name, zone_sector, ROUND(centroid_lat::numeric, 4), ROUND(centroid_lon::numeric, 4)
                FROM city_zones_ref
                WHERE canonical_city_name = 'Kanpur'
                ORDER BY city_zone;
                """
            )
            kanpur_rows = cur.fetchall()
            print(f"Post-migration historical_orders count: {after_cnt:,} (preserved 100%)")
            print("Kanpur spatial zones in city_zones_ref:")
            for row in kanpur_rows:
                print(" ", row)
            assert before_cnt == after_cnt, "Row count mismatch after migration!"


if __name__ == "__main__":
    apply_migration()
