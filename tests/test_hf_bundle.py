"""End-to-end verification tests for the no-GitHub Hugging Face Spaces bundle."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from scripts.prepare_hf_bundle import PROJECT_ROOT, build_hf_bundle


def test_hf_space_bundle_builds_cleanly_and_excludes_secrets_or_bloat():
    summary = build_hf_bundle()
    bundle_dir = Path(summary["bundle_dir"])
    assert bundle_dir.exists()
    assert summary["total_mb"] < 5.0

    readme = (bundle_dir / "README.md").read_text(encoding="utf-8")
    assert "sdk: docker" in readme
    assert "app_port: 7860" in readme

    dockerfile = (bundle_dir / "Dockerfile").read_text(encoding="utf-8")
    assert "libgomp1" in dockerfile
    assert "useradd -m -u 1000 user" in dockerfile
    assert "7860" in dockerfile
    assert "--server.enableXsrfProtection=false" in dockerfile

    hf_cfg = (bundle_dir / "hf_streamlit_config.toml").read_text(encoding="utf-8")
    assert "enableCORS = false" in hf_cfg
    assert "enableXsrfProtection = false" in hf_cfg

    required_files = [
        "streamlit_app.py",
        "scripts/generate_data.py",
        "requirements.txt",
        "packages.txt",
        "artifacts/model_bundle.joblib",
        "artifacts/model_comparison.json",
        "artifacts/explainability.json",
        "artifacts/festival_shift_report.json",
        "data/metadata/pg_analytics_snapshot.json",
        "data/metadata/data_quality_report.json",
        "benchmarks/explain_analyze_summary.json",
        ".streamlit/config.toml",
    ]
    for rel in required_files:
        assert (bundle_dir / rel).is_file(), f"Missing required bundle file: {rel}"

    forbidden = [p for p in bundle_dir.rglob("*") if p.name == ".env" or p.suffix in {".csv", ".parquet"}]
    assert not forbidden, f"Forbidden files found in bundle: {forbidden}"


def test_hf_space_bundle_runs_standalone_without_db_or_dotenv():
    bundle_dir = PROJECT_ROOT / "hf_space_bundle"
    if not bundle_dir.exists():
        build_hf_bundle(bundle_dir)

    env = os.environ.copy()
    env["PYTHONPATH"] = str(bundle_dir)
    env["DATABASE_URL"] = "postgresql://invalid:invalid@127.0.0.1:5999/none"
    env["ENVIRONMENT"] = "production"

    probe = (
        "import streamlit_app as sa; "
        "from app.schemas.prediction import PredictionRequest; "
        "sa.check_db_live.clear(); "
        "ok, _ = sa.check_db_live(); "
        "assert ok is False; "
        "infer = sa.load_inference_service(); "
        "res = infer.predict(PredictionRequest(city='Mumbai', urbanization_category='Metropolitan', city_zone='Mumbai - Central', distance_km=6.2, estimated_prep_time_min=14.0, order_hour=19, order_day=4, weather_condition='Sunny', temperature_c=29.0, rainfall_mm=0.0, traffic_level='High', active_rider_orders=2, vehicle_type='motorcycle', order_type='Meal')); "
        "assert res.predicted_delivery_time_min > 0; "
        "assert sa.load_overview_data(False)['total_orders'] == 500000; "
        "assert len(sa.load_delays_data(False, city='Mumbai')[0]['recommendations']) >= 1; "
        "assert len(sa.load_zones_data(False)['zones']) == 110; "
        "assert len(sa.load_riders_data(False)['by_active_orders']) >= 1; "
        "assert len(sa.load_festivals_data(False)['normal_vs_festival']) >= 1; "
        "assert sa.load_data_intel(False)['total_orders'] == 500000; "
        "assert sa.load_json_file('benchmarks/explain_analyze_summary.json').get('total_rows') == 500000; "
        "print('HF_BUNDLE_STANDALONE_OK', round(res.predicted_delivery_time_min, 2))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(bundle_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    assert "HF_BUNDLE_STANDALONE_OK" in proc.stdout
