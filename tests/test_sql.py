"""PostgreSQL SQL feature engineering and leakage-prevention tests."""

from __future__ import annotations

from pathlib import Path

import psycopg
import pytest

from app.core.config import PROJECT_ROOT, get_settings


def _can_connect_postgres() -> bool:
    settings = get_settings()
    try:
        with psycopg.connect(settings.database_url, connect_timeout=2):
            return True
    except Exception:
        return False


def test_sql_features_file_contains_required_preceding_window_and_asof_guard():
    sql_text = (PROJECT_ROOT / "sql" / "features.sql").read_text(encoding="utf-8")
    assert "ROWS BETWEEN 20 PRECEDING AND 1 PRECEDING" in sql_text
    assert "delivered_at < o.prediction_timestamp" in sql_text
    assert "INTERVAL '1 hour'" in sql_text


@pytest.mark.db
def test_sql_window_features_leakage_safety_and_cold_start_on_postgres():
    if not _can_connect_postgres():
        pytest.skip("PostgreSQL instance not available")

    settings = get_settings()
    sql_template = (PROJECT_ROOT / "sql" / "features.sql").read_text(encoding="utf-8")

    # Run inside an isolated temporary schema/table test transaction that rolls back cleanly
    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TEMP TABLE historical_orders (
                    order_id VARCHAR(64),
                    order_timestamp TIMESTAMPTZ,
                    prediction_timestamp TIMESTAMPTZ,
                    city_zone VARCHAR(96),
                    rider_id VARCHAR(64),
                    actual_prep_time_min DOUBLE PRECISION,
                    delivered_at TIMESTAMPTZ,
                    actual_delivery_time_min DOUBLE PRECISION
                ) ON COMMIT DROP;
                """
            )
            # Rider R_LEAK:
            # - L1: placed 18:00, delivered 18:45 (45 min) -> IN FLIGHT at 18:35!
            # - L2: placed 18:10, delivered 18:30 (20 min) -> COMPLETED before 18:35!
            # - L3: placed 18:35 -> must see ONLY L2 (avg=20.0, cnt=1), NEVER L1 or L3!
            # Rider R_NEW:
            # - N1: 0 prior completed orders -> must return NULL avg and 0 count without crashing!
            cur.execute(
                """
                INSERT INTO historical_orders VALUES
                ('L1', '2022-06-01 18:00:00+05:30', '2022-06-01 18:00:30+05:30', 'Zone-A', 'R_LEAK', 10.0, '2022-06-01 18:45:00+05:30', 45.0),
                ('L2', '2022-06-01 18:10:00+05:30', '2022-06-01 18:10:30+05:30', 'Zone-A', 'R_LEAK', 8.0,  '2022-06-01 18:30:00+05:30', 20.0),
                ('L3', '2022-06-01 18:35:00+05:30', '2022-06-01 18:35:30+05:30', 'Zone-A', 'R_LEAK', 12.0, '2022-06-01 19:05:00+05:30', 30.0),
                ('N1', '2022-06-01 18:40:00+05:30', '2022-06-01 18:40:30+05:30', 'Zone-B', 'R_NEW',  9.0,  '2022-06-01 19:00:00+05:30', 20.0);
                """
            )

            # Strip comment headers and execute exact sql/features.sql query against TEMP TABLE
            # (PostgreSQL resolves unqualified `historical_orders` to pg_temp first!)
            cur.execute(sql_template)
            rows = {r[0]: r for r in cur.fetchall()}

            # L3 at 18:35:30 sees ONLY L2 (delivered 18:30 < 18:35:30)
            assert float(rows["L3"][4]) == 20.0
            assert int(rows["L3"][5]) == 1
            # Zone-A prev hour at 18:35:30 sees L2 (20.0 min, 8.0 prep, count=1), excludes L1!
            assert float(rows["L3"][6]) == 20.0
            assert float(rows["L3"][7]) == 8.0
            assert int(rows["L3"][8]) == 1

            # N1 cold-start rider with <20 (0) completed orders does not crash
            assert rows["N1"][4] is None
            assert int(rows["N1"][5]) == 0
            assert rows["N1"][6] is None
            assert int(rows["N1"][8]) == 0
        conn.rollback()
