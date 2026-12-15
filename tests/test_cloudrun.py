"""Validation checks for Google Cloud Run configuration files."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cloudrun_files_and_ignore_rules_are_valid():
    dockerfile = (PROJECT_ROOT / "Dockerfile.cloudrun").read_text(encoding="utf-8")
    cloudbuild = (PROJECT_ROOT / "cloudbuild.yaml").read_text(encoding="utf-8")
    gcloudignore = (PROJECT_ROOT / ".gcloudignore").read_text(encoding="utf-8")

    assert "libgomp1" in dockerfile
    assert "EXPOSE 8080" in dockerfile
    assert "ENVIRONMENT=production" in dockerfile
    assert "streamlit run streamlit_app.py" in dockerfile
    assert "${PORT:-8080}" in dockerfile

    assert "Dockerfile.cloudrun" in cloudbuild
    assert "${_IMAGE_URI}" in cloudbuild

    for excluded in (".env", ".venv/", ".pgdata/", "data/raw/*.parquet", "data/processed/*.parquet", "frontend/"):
        assert excluded in gcloudignore
