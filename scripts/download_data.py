"""Download and profile the public Zomato delivery dataset from HuggingFace.

Source: https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA (MIT License)
Original Kaggle Attribution: saurabhbadole/zomato-delivery-operations-analytics-dataset
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings

HF_ZOMATO_URL = (
    "https://huggingface.co/datasets/allenborochin/zomato_delivery_EDA/resolve/main/zomato_cleaned.csv"
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def profile_public_csv(csv_path: Path) -> dict:
    df = pd.read_csv(csv_path)
    null_counts = {col: int(cnt) for col, cnt in df.isna().sum().items() if int(cnt) > 0}

    time_orderd_str = df["Time_Orderd"].dropna().astype(str)
    excel_fraction_count = int(
        (~time_orderd_str.str.match(r"^\d{1,2}:\d{2}(:\d{2})?$")).sum()
    )
    midnight_wrap_picked = int(
        df["Time_Order_picked"].dropna().astype(str).str.startswith("24:").sum()
    )

    return {
        "dataset_id": "allenborochin/zomato_delivery_EDA",
        "source_url": HF_ZOMATO_URL,
        "original_kaggle_source": "saurabhbadole/zomato-delivery-operations-analytics-dataset",
        "license": "MIT",
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "file_path": str(csv_path.relative_to(PROJECT_ROOT)),
        "sha256": sha256_file(csv_path),
        "row_count": int(len(df)),
        "column_count": int(df.shape[1]),
        "columns": list(df.columns),
        "target_column": "Time_taken (min)",
        "target_stats": {
            "min": float(df["Time_taken (min)"].min()),
            "median": float(df["Time_taken (min)"].median()),
            "mean": round(float(df["Time_taken (min)"].mean()), 4),
            "max": float(df["Time_taken (min)"].max()),
        },
        "null_counts": null_counts,
        "detected_quirks": {
            "excel_serial_fraction_time_orderd_rows": excel_fraction_count,
            "midnight_24_hour_rollover_picked_rows": midnight_wrap_picked,
            "city_typo_metropolitian_rows": int((df["City"] == "Metropolitian").sum()),
            "missing_time_orderd_rows": int(df["Time_Orderd"].isna().sum()),
        },
    }


def download_public_data(force: bool = False) -> Path:
    settings = get_settings()
    data_dir = settings.resolve_path(settings.data_dir)
    raw_dir = data_dir / "raw"
    meta_dir = data_dir / "metadata"
    raw_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)

    dest = raw_dir / "zomato_cleaned.csv"
    if not dest.exists() or force:
        print(f"Downloading public dataset from {HF_ZOMATO_URL}...")
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            resp = client.get(HF_ZOMATO_URL)
            resp.raise_for_status()
            dest.write_bytes(resp.content)
        print(f"Saved {dest} ({dest.stat().st_size:,} bytes)")
    else:
        print(f"Using cached public dataset at {dest}")

    profile = profile_public_csv(dest)
    profile_path = meta_dir / "public_source_profile.json"
    profile_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    print(f"Wrote source profile to {profile_path} ({profile['row_count']:,} rows)")
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description="Download public Zomato delivery dataset.")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached.")
    args = parser.parse_args()
    download_public_data(force=args.force)


if __name__ == "__main__":
    main()
