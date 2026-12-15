"""Run before/after EXPLAIN ANALYZE benchmarks directly from sql/query_benchmarks.sql."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import psycopg

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings


def load_benchmark_queries_from_sql(sql_path: Path, sample_rider: str) -> Dict[str, str]:
    """Parse named benchmark statements directly from sql/query_benchmarks.sql (DB-1 fix)."""
    raw = sql_path.read_text(encoding="utf-8")
    # Split on comment markers "-- Q1:", "-- Q2:", "-- Q3:"
    blocks = re.split(r"(?=--\s*Q\d+:)", raw)
    queries: Dict[str, str] = {}
    name_map = {
        "Q1": "q1_zone_month_aggregation",
        "Q2": "q2_rider_asof_history",
        "Q3": "q3_zone_prev_hour_scan",
    }
    for blk in blocks:
        m = re.match(r"--\s*(Q\d+):", blk.strip())
        if not m:
            continue
        qkey = name_map.get(m.group(1), m.group(1).lower())
        sql_stmt = "\n".join(line for line in blk.splitlines() if not line.strip().startswith("--")).strip()
        sql_stmt = sql_stmt.replace("'SYN-MUM-RDR0001'", f"'{sample_rider}'")
        sql_stmt = sql_stmt.replace("'Mumbai - Metropolitan'", "'Mumbai - Central'")
        sql_stmt = sql_stmt.replace("'Bengaluru - Metropolitan'", "'Bengaluru - Central'")
        queries[qkey] = sql_stmt
    return queries


def _extract_plan_metrics(plan_json: Any) -> Dict[str, Any]:
    root = plan_json[0] if isinstance(plan_json, list) else plan_json
    top_plan = root.get("Plan", {})

    node_types: List[str] = []
    index_names: List[str] = []
    partitions_scanned: List[str] = []

    def _walk(node: Dict[str, Any]) -> None:
        nt = node.get("Node Type")
        if nt:
            node_types.append(nt)
        if node.get("Index Name"):
            index_names.append(node["Index Name"])
        if node.get("Relation Name"):
            partitions_scanned.append(node["Relation Name"])
        for child in node.get("Plans", []):
            _walk(child)

    _walk(top_plan)
    return {
        "execution_time_ms": round(float(root.get("Execution Time", 0.0)), 3),
        "planning_time_ms": round(float(root.get("Planning Time", 0.0)), 3),
        "node_types": sorted(set(node_types)),
        "indexes_used": sorted(set(index_names)),
        "relations_touched": sorted(set(partitions_scanned)),
        "shared_hit_blocks": top_plan.get("Shared Hit Blocks"),
        "shared_read_blocks": top_plan.get("Shared Read Blocks"),
        "raw_plan": root,
    }


def run_benchmarks() -> Dict[str, Any]:
    settings = get_settings()
    bench_dir = PROJECT_ROOT / "benchmarks"
    bench_dir.mkdir(parents=True, exist_ok=True)
    sql_bench_path = PROJECT_ROOT / "sql" / "query_benchmarks.sql"

    index_names = [
        "idx_orders_zone_ts",
        "idx_orders_rider_order_ts",
        "idx_orders_rider_deliv_ts",
        "idx_orders_zone_deliv_ts",
        "idx_orders_order_ts_brin",
    ]

    with psycopg.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*)::BIGINT FROM historical_orders;")
            total_rows = int(cur.fetchone()[0])
            cur.execute("SELECT rider_id FROM historical_orders WHERE is_synthetic LIMIT 1;")
            sample_rider = cur.fetchone()[0]

            queries = load_benchmark_queries_from_sql(sql_bench_path, sample_rider)

            for idx_name in index_names:
                cur.execute(f"DROP INDEX IF EXISTS {idx_name};")
            conn.commit()
            cur.execute("ANALYZE historical_orders;")
            conn.commit()

            before_results = {}
            for qname, qsql in queries.items():
                cur.execute(qsql)
                plan_json = cur.fetchone()[0]
                before_results[qname] = _extract_plan_metrics(plan_json)
                print(f"[BEFORE] {qname}: {before_results[qname]['execution_time_ms']} ms | nodes={before_results[qname]['node_types']}")

            cur.execute((PROJECT_ROOT / "sql" / "indexes.sql").read_text(encoding="utf-8"))
            conn.commit()
            cur.execute("ANALYZE historical_orders;")
            conn.commit()

            after_results = {}
            for qname, qsql in queries.items():
                cur.execute(qsql)
                plan_json = cur.fetchone()[0]
                after_results[qname] = _extract_plan_metrics(plan_json)
                print(f"[AFTER]  {qname}: {after_results[qname]['execution_time_ms']} ms | indexes={after_results[qname]['indexes_used']}")

            cur.execute(
                """
                SELECT
                    c.relname AS partition_name,
                    pg_total_relation_size(c.oid) AS total_bytes,
                    c.reltuples::BIGINT AS approx_rows
                FROM pg_inherits i
                JOIN pg_class c ON c.oid = i.inhrelid
                JOIN pg_class p ON p.oid = i.inhparent
                WHERE p.relname = 'historical_orders'
                ORDER BY c.relname;
                """
            )
            partition_stats = [
                {"partition_name": r[0], "size_mb": round(r[1] / (1024 * 1024), 2), "approx_rows": int(r[2])}
                for r in cur.fetchall()
            ]

    comparisons = []
    for qname in queries:
        b = before_results[qname]
        a = after_results[qname]
        speedup = round(b["execution_time_ms"] / max(a["execution_time_ms"], 0.001), 2)
        comparisons.append(
            {
                "query": qname,
                "before_ms": b["execution_time_ms"],
                "after_ms": a["execution_time_ms"],
                "speedup_x": speedup,
                "before_nodes": b["node_types"],
                "after_nodes": a["node_types"],
                "indexes_selected": a["indexes_used"],
                "partitions_touched_after": a["relations_touched"],
            }
        )

    summary = {
        "benchmarked_at_utc": datetime.now(timezone.utc).isoformat(),
        "sql_source": "sql/query_benchmarks.sql",
        "total_rows": total_rows,
        "sample_rider": sample_rider,
        "comparisons": comparisons,
        "partition_stats": partition_stats,
    }
    (bench_dir / "explain_analyze_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (bench_dir / "explain_analyze_before.json").write_text(json.dumps(before_results, indent=2), encoding="utf-8")
    (bench_dir / "explain_analyze_after.json").write_text(json.dumps(after_results, indent=2), encoding="utf-8")
    print(f"Saved EXPLAIN ANALYZE evidence to {bench_dir}")
    return summary


if __name__ == "__main__":
    run_benchmarks()
