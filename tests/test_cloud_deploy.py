"""Tests for free-tier multi-service cloud configuration, URL normalization, and CORS."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings, normalize_database_url
from app.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_normalize_database_url_converts_legacy_postgres_scheme():
    from app.database.connection import DatabaseManager

    assert normalize_database_url("postgres://u:p@ep-host.neon.tech/db?sslmode=require") == (
        "postgresql://u:p@ep-host.neon.tech/db?sslmode=require"
    )
    assert normalize_database_url("postgresql://u:p@localhost:5433/deliveriq") == (
        "postgresql://u:p@localhost:5433/deliveriq"
    )
    pooler_mgr = DatabaseManager("postgresql://u:p@ep-test-pooler.aws.neon.tech/db?sslmode=require")
    assert pooler_mgr.is_pooler is True
    assert pooler_mgr.connect_timeout == 10
    local_mgr = DatabaseManager("postgresql://u:p@localhost:5433/deliveriq")
    assert local_mgr.is_pooler is False
    assert local_mgr.connect_timeout == 2


def test_firebase_vercel_and_render_configs_are_valid():
    firebase_cfg = json.loads((PROJECT_ROOT / "firebase.json").read_text(encoding="utf-8"))
    assert firebase_cfg["hosting"]["public"] == "frontend/dist"
    assert firebase_cfg["hosting"]["rewrites"] == [{"source": "**", "destination": "/index.html"}]

    firebaserc = json.loads((PROJECT_ROOT / ".firebaserc").read_text(encoding="utf-8"))
    assert firebaserc["projects"]["default"] == "deliveriq-517801"

    vercel_cfg = json.loads((PROJECT_ROOT / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert vercel_cfg["outputDirectory"] == "dist"
    assert vercel_cfg["rewrites"] == [{"source": "/(.*)", "destination": "/index.html"}]

    render_yaml = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "plan: free" in render_yaml
    assert "runtime: docker" in render_yaml
    assert "healthCheckPath: /health" in render_yaml
    assert "autoDeployTrigger: commit" in render_yaml
    assert "https://deliveriq-517801.web.app" in render_yaml

    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY benchmarks ./benchmarks" in dockerfile
    assert "RENDER_GIT_COMMIT" in dockerfile
    assert "--workers 1" in dockerfile
    assert "${PORT:-8000}" in dockerfile

    dockerignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")
    for excluded in (".env", ".venv/", ".pgdata/", "data/raw/*.parquet", "data/processed/*.parquet"):
        assert excluded in dockerignore


def test_cors_allows_firebase_and_regex_vercel_while_blocking_unknown_origins(monkeypatch):
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5173,https://deliveriq-517801.web.app,https://deliveriq-517801.firebaseapp.com",
    )
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"^https://.*\.vercel\.app$")
    get_settings.cache_clear()
    try:
        app = create_app()
        client = TestClient(app)

        ok_fb = client.options(
            "/health",
            headers={
                "Origin": "https://deliveriq-517801.web.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert ok_fb.headers.get("access-control-allow-origin") == "https://deliveriq-517801.web.app"

        ok_vercel = client.options(
            "/health",
            headers={
                "Origin": "https://deliveriq-demo-123.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert ok_vercel.headers.get("access-control-allow-origin") == "https://deliveriq-demo-123.vercel.app"

        blocked = client.options(
            "/health",
            headers={
                "Origin": "https://unauthorized-domain.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in blocked.headers
    finally:
        get_settings.cache_clear()
