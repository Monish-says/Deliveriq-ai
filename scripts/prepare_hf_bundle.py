"""Build a minimal, self-contained Hugging Face Spaces (Docker SDK) upload bundle.

Copies only the ~1.6 MB runtime files required for DeliverIQ AI into
`hf_space_bundle/` so the user can upload or push directly to Hugging Face Spaces
without GitHub, `.venv`, `.pgdata`, `node_modules`, or raw/processed CSV/Parquet files.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Dict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUNDLE_DIR = PROJECT_ROOT / "hf_space_bundle"

HF_README_CONTENT = """---
title: DeliverIQ AI
emoji: 🚚
colorFrom: slate
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# DeliverIQ AI — Food Delivery Prediction & Logistics Operations Platform

Classical ML (`CatBoost` + `TreeSHAP`) food delivery duration prediction, dynamic Open-Meteo & OSRM route integration, interactive route simulation, festival-shift analysis, and PostgreSQL historical analytics (`500,000` canonical orders).

Deployed with `pg_analytics_snapshot.json` for zero-DB startup; set `DATABASE_URL` in Space Secrets to connect a live PostgreSQL instance.
"""

HF_STREAMLIT_CONFIG = """[theme]
primaryColor = "#0284c7"
backgroundColor = "#f8fafc"
secondaryBackgroundColor = "#ffffff"
textColor = "#0f172a"
font = "sans serif"

[server]
headless = true
enableCORS = false
enableXsrfProtection = false
address = "0.0.0.0"
port = 7860

[browser]
gatherUsageStats = false
"""

HF_DOCKERFILE = """FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    PIP_NO_CACHE_DIR=1 \\
    ENVIRONMENT=production \\
    HOME=/home/user

WORKDIR /home/user/app

# Install CatBoost OpenMP runtime (libgomp1) and curl healthcheck tool, then create HF non-root UID 1000 user
RUN apt-get update && apt-get install -y --no-install-recommends \\
    libgomp1 \\
    curl \\
    && rm -rf /var/lib/apt/lists/* \\
    && useradd -m -u 1000 user

COPY requirements.txt .
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user . .

# Ensure Streamlit config is present in both HOME and workdir even if hidden dotfiles were omitted on upload
RUN mkdir -p /home/user/app/.streamlit /home/user/.streamlit && \\
    cp /home/user/app/hf_streamlit_config.toml /home/user/app/.streamlit/config.toml && \\
    cp /home/user/app/hf_streamlit_config.toml /home/user/.streamlit/config.toml && \\
    chown -R user:user /home/user

USER user

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \\
    CMD curl -f http://localhost:7860/_stcore/health || exit 1

CMD ["streamlit", "run", "streamlit_app.py", "--server.port=7860", "--server.address=0.0.0.0", "--server.headless=true", "--server.enableCORS=false", "--server.enableXsrfProtection=false", "--browser.gatherUsageStats=false"]
"""


def _ignore_pycache(_directory: str, names: list[str]) -> set[str]:
    return {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo"))}


def build_hf_bundle(bundle_dir: Path = BUNDLE_DIR) -> Dict[str, object]:
    """Build or refresh `hf_space_bundle/` deterministically and return bundle metrics."""
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    # 1. Core runtime source & Streamlit entrypoint
    shutil.copytree(PROJECT_ROOT / "app", bundle_dir / "app", ignore=_ignore_pycache)
    shutil.copytree(PROJECT_ROOT / "scripts", bundle_dir / "scripts", ignore=_ignore_pycache)
    shutil.copy2(PROJECT_ROOT / "streamlit_app.py", bundle_dir / "streamlit_app.py")
    shutil.copy2(PROJECT_ROOT / "requirements.txt", bundle_dir / "requirements.txt")
    shutil.copy2(PROJECT_ROOT / "packages.txt", bundle_dir / "packages.txt")

    # 2. Artifacts (tracked CatBoost bundle + evaluation JSONs)
    art_dst = bundle_dir / "artifacts"
    art_dst.mkdir(parents=True, exist_ok=True)
    for fname in (
        "model_bundle.joblib",
        "model_comparison.json",
        "explainability.json",
        "festival_shift_report.json",
    ):
        src = PROJECT_ROOT / "artifacts" / fname
        if src.exists():
            shutil.copy2(src, art_dst / fname)

    # 3. Verified 500k PostgreSQL fallback snapshot + metadata manifests
    meta_dst = bundle_dir / "data" / "metadata"
    meta_dst.mkdir(parents=True, exist_ok=True)
    for src in (PROJECT_ROOT / "data" / "metadata").glob("*.json"):
        shutil.copy2(src, meta_dst / src.name)

    # 4. PostgreSQL EXPLAIN ANALYZE benchmark summaries
    bench_dst = bundle_dir / "benchmarks"
    bench_dst.mkdir(parents=True, exist_ok=True)
    for src in (PROJECT_ROOT / "benchmarks").glob("*.json"):
        shutil.copy2(src, bench_dst / src.name)

    # 5. Hugging Face Docker SDK entrypoint files
    (bundle_dir / "README.md").write_text(HF_README_CONTENT, encoding="utf-8")
    (bundle_dir / "Dockerfile").write_text(HF_DOCKERFILE, encoding="utf-8")
    (bundle_dir / "hf_streamlit_config.toml").write_text(HF_STREAMLIT_CONFIG, encoding="utf-8")
    st_dir = bundle_dir / ".streamlit"
    st_dir.mkdir(parents=True, exist_ok=True)
    (st_dir / "config.toml").write_text(HF_STREAMLIT_CONFIG, encoding="utf-8")

    files = [p for p in bundle_dir.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in files)
    return {
        "bundle_dir": str(bundle_dir),
        "file_count": len(files),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
    }


if __name__ == "__main__":
    summary = build_hf_bundle()
    print(f"Prepared Hugging Face Space bundle at: {summary['bundle_dir']}")
    print(f"Files: {summary['file_count']} | Size: {summary['total_mb']:.3f} MB ({summary['total_bytes']:,} bytes)")
