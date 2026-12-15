"""Export verified read-only analytics snapshot from live PostgreSQL 17 for cloud UI fallbacks.

Allows Streamlit Community Cloud deployments without an external managed PostgreSQL
connection string (DATABASE_URL) to display genuine metrics derived from all 500,000
historical_orders records while keeping the snapshot explicitly labeled as a static snapshot.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.database.repository import AnalyticsRepository


def _serialize_delay_dict(d: dict) -> dict:
    out = dict(d)
    out["recommendations"] = [
        r.model_dump(mode="json") if hasattr(r, "model_dump") else dict(r)
        for r in out.get("recommendations", [])
    ]
    return out


def export_snapshot() -> Path:
    settings = get_settings()
    repo = AnalyticsRepository()

    options = repo.get_dynamic_options()
    overview = repo.get_overview()
    delays_all = _serialize_delay_dict(repo.get_delays())
    cities = sorted({row["city"] for row in options.get("zone_rows", [])})
    delays_by_city = {}
    for city in cities:
        delays_by_city[city] = _serialize_delay_dict(repo.get_delays(city=city))

    zones_all = repo.get_zones()
    riders_all = repo.get_riders()
    festivals = repo.get_festival_db_stats()
    data_intel = repo.get_data_intelligence()

    payload = {
        "snapshot_generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_database": "PostgreSQL 17 (historical_orders)",
        "total_orders": int(overview.get("total_orders", 0)),
        "options": options,
        "overview": overview,
        "delays_all": delays_all,
        "delays_by_city": delays_by_city,
        "zones_all": zones_all,
        "riders_all": riders_all,
        "festivals": festivals,
        "data_intel": data_intel,
    }

    dest = settings.resolve_path(settings.data_dir) / "metadata" / "pg_analytics_snapshot.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    size_kb = round(dest.stat().st_size / 1024.0, 1)
    print(f"Exported PostgreSQL 500k analytics snapshot -> {dest} ({size_kb} KB)")
    return dest


if __name__ == "__main__":
    export_snapshot()
