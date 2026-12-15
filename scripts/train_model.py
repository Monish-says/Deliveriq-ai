"""CLI entrypoint to train, compare, and persist DeliverIQ AI regression models."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ml.train import train_and_evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description="Train DeliverIQ AI models on chronological splits.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for training.")
    parser.add_argument(
        "--from-parquet",
        action="store_true",
        help="Explicitly override canonical PostgreSQL extraction and read local Parquet splits.",
    )
    args = parser.parse_args()
    train_and_evaluate(seed=args.seed, use_postgres=not args.from_parquet)


if __name__ == "__main__":
    main()
