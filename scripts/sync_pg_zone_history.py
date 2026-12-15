"""Synchronize spatial zone_prev_hour_* features in PostgreSQL after geographic normalization.

Preserves all 500,000 historical orders, IDs, timestamps, splits, and target durations.
Recomputes strictly causal (prior.delivered_at < current.prediction_timestamp) 1-hour
rolling zone features for the spatial city_zone sectors and updates PostgreSQL in-place,
then refreshes processed Parquet snapshots so local caches stay in parity with PostgreSQL.
"""

from __future__ import annotations

import heapq
import io
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, List, Tuple

import numpy as np
import pandas as pd
import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.database.repository import PG_TRAINING_FEATURE_COLUMNS
from app.ml.features import TARGET_COLUMN
from scripts.prepare_data import build_festival_eval_slice


def recompute_zone_history(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal 1-hour zone history on sorted records."""
    ordered = df.sort_values(["prediction_timestamp", "order_id"]).reset_index(drop=True)
    n = len(ordered)

    pred_ns = pd.to_datetime(ordered["prediction_timestamp"], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
    deliv_ns = pd.to_datetime(ordered["delivered_at"], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
    zones = ordered["city_zone"].to_numpy()
    targets = ordered["actual_delivery_time_min"].to_numpy(dtype=np.float64)

    one_hour_ns = np.int64(3600 * 1_000_000_000)
    zone_prev_avg = np.full(n, np.nan, dtype=np.float64)
    zone_prev_cnt = np.zeros(n, dtype=np.int32)

    zone_windows: Dict[str, Deque[Tuple[int, float]]] = defaultdict(deque)
    zone_sums: Dict[str, float] = defaultdict(float)
    in_flight: List[Tuple[int, int]] = []

    for i in range(n):
        t_pred = int(pred_ns[i])
        while in_flight and in_flight[0][0] < t_pred:
            d_ns, j = heapq.heappop(in_flight)
            val = float(targets[j])
            z_id = zones[j]
            zone_windows[z_id].append((d_ns, val))
            zone_sums[z_id] += val

        z_cur = zones[i]
        zw = zone_windows.get(z_cur)
        if zw:
            cutoff = t_pred - one_hour_ns
            while zw and zw[0][0] < cutoff:
                _, old_val = zw.popleft()
                zone_sums[z_cur] -= old_val
            if zw:
                zone_prev_avg[i] = round(zone_sums[z_cur] / len(zw), 2)
                zone_prev_cnt[i] = len(zw)

        heapq.heappush(in_flight, (int(deliv_ns[i]), i))

    ordered["zone_prev_hour_avg_delivery"] = zone_prev_avg
    ordered["zone_prev_hour_order_count"] = zone_prev_cnt
    return ordered


def sync_all() -> None:
    settings = get_settings()
    proc_dir = settings.resolve_path(settings.data_dir) / "processed"
    proc_dir.mkdir(parents=True, exist_ok=True)

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*)::BIGINT, ROUND(SUM(actual_delivery_time_min)::NUMERIC, 2) FROM historical_orders;")
            before_cnt, before_sum = cur.fetchone()
            print(f"Loaded DB pre-check: count={before_cnt:,}, target_sum={before_sum}", flush=True)

            cur.execute(
                """
                SELECT order_id, order_timestamp, prediction_timestamp, delivered_at, city_zone, actual_delivery_time_min
                FROM historical_orders
                ORDER BY prediction_timestamp ASC, order_id ASC;
                """
            )
            rows = cur.fetchall()
            cols = [d.name for d in cur.description]

        df_hist = pd.DataFrame(rows, columns=cols)
        print(f"Recomputing causal 1h spatial zone history for {len(df_hist):,} rows...", flush=True)
        updated = recompute_zone_history(df_hist)

        # Stream into temporary staging table via PostgreSQL COPY and join-update in place
        buf = io.StringIO()
        stage_df = updated[
            ["order_id", "order_timestamp", "zone_prev_hour_avg_delivery", "zone_prev_hour_order_count"]
        ].copy()
        stage_df["order_timestamp"] = pd.to_datetime(stage_df["order_timestamp"], utc=True).dt.strftime(
            "%Y-%m-%dT%H:%M:%S.%f+00:00"
        )
        stage_df.to_csv(buf, index=False, header=False, na_rep="\\N")
        buf.seek(0)

        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TEMP TABLE tmp_zone_hist (
                    order_id VARCHAR(64) NOT NULL,
                    order_timestamp TIMESTAMPTZ NOT NULL,
                    zone_prev_hour_avg_delivery DOUBLE PRECISION,
                    zone_prev_hour_order_count INTEGER NOT NULL
                ) ON COMMIT DROP;
                """
            )
            with cur.copy(
                "COPY tmp_zone_hist (order_id, order_timestamp, zone_prev_hour_avg_delivery, zone_prev_hour_order_count) "
                "FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
            ) as copy:
                copy.write(buf.read())

            cur.execute(
                """
                UPDATE historical_orders AS h
                SET
                    zone_prev_hour_avg_delivery = t.zone_prev_hour_avg_delivery,
                    zone_prev_hour_order_count  = t.zone_prev_hour_order_count
                FROM tmp_zone_hist AS t
                WHERE h.order_id = t.order_id
                  AND h.order_timestamp = t.order_timestamp;
                """
            )
            assert cur.rowcount == int(before_cnt), f"Expected {before_cnt} updated rows, got {cur.rowcount}"
            print(f"Updated {cur.rowcount:,} rows in historical_orders.", flush=True)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("ANALYZE historical_orders;")
            conn.commit()
            cur.execute("SELECT COUNT(*)::BIGINT, ROUND(SUM(actual_delivery_time_min)::NUMERIC, 2) FROM historical_orders;")
            after_cnt, after_sum = cur.fetchone()
            assert int(before_cnt) == int(after_cnt), "Row count changed!"
            assert before_sum == after_sum, "Target sum changed!"
            print(f"Verified DB integrity: count={after_cnt:,}, target_sum={after_sum} (unchanged).", flush=True)

            # Refresh Parquet snapshots from PostgreSQL so local files mirror canonical DB
            all_cols = list(dict.fromkeys(PG_TRAINING_FEATURE_COLUMNS + ["raw_city_name", "location_precision", "festival_name", "split"]))
            cur.execute(
                f"""
                SELECT {", ".join(all_cols)}
                FROM historical_orders
                ORDER BY prediction_timestamp ASC, order_id ASC;
                """
            )
            full_rows = cur.fetchall()
            full_cols = [d.name for d in cur.description]

    full_df = pd.DataFrame(full_rows, columns=full_cols)
    train_df = full_df[full_df["split"] == "train"].copy()
    val_df = full_df[full_df["split"] == "val"].copy()
    test_df = full_df[full_df["split"] == "sealed_test"].copy()

    safe_test_cols = [c for c in PG_TRAINING_FEATURE_COLUMNS if c != TARGET_COLUMN]
    test_features_df = test_df[safe_test_cols].copy()
    fest_eval_df = build_festival_eval_slice(val_df, seed=settings.random_seed)

    full_df.to_parquet(proc_dir / "historical_orders.parquet", index=False)
    train_df.to_parquet(proc_dir / "train.parquet", index=False)
    val_df.to_parquet(proc_dir / "val.parquet", index=False)
    test_features_df.to_parquet(proc_dir / "sealed_test_features.parquet", index=False)
    fest_eval_df.to_parquet(proc_dir / "festival_shift_eval.parquet", index=False)
    print(
        f"Synchronized Parquet caches from PostgreSQL: full={len(full_df):,}, "
        f"train={len(train_df):,}, val={len(val_df):,}, sealed_test_features={len(test_features_df):,}",
        flush=True,
    )


if __name__ == "__main__":
    sync_all()
