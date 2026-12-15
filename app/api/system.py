"""System health and version endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter

from app.core.config import get_settings
from app.core.version import get_git_commit_sha
from app.database.connection import get_db_manager
from app.ml.inference import ModelUnavailableError, get_inference_service

router = APIRouter(tags=["System"])


@router.get("/health")
def health_check() -> dict:
    """Report real health across FastAPI, ML model artifact, and PostgreSQL."""
    db_ok, db_msg = get_db_manager().health_check()
    infer = get_inference_service()
    model_ok = infer.is_loaded
    model_msg = f"Loaded ({infer.model_version})"
    if not model_ok:
        try:
            infer.load()
            model_ok = True
            model_msg = f"Loaded ({infer.model_version})"
        except ModelUnavailableError as exc:
            model_msg = str(exc)

    overall = "healthy" if (db_ok and model_ok) else "degraded"
    return {
        "status": overall,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "components": {
            "api": {"status": "Connected", "detail": "FastAPI serving"},
            "database": {"status": "Connected" if db_ok else "Disconnected", "detail": db_msg},
            "ml_model": {"status": "Connected" if model_ok else "Unavailable", "detail": model_msg},
        },
    }


@router.get("/version")
def version_info() -> dict:
    """Return application version, git commit SHA (if available), and active model version."""
    settings = get_settings()
    infer = get_inference_service()
    if not infer.is_loaded:
        try:
            infer.load()
        except ModelUnavailableError:
            pass
    return {
        "app_name": settings.app_name,
        "app_version": settings.app_version,
        "environment": settings.environment,
        "git_commit_sha": get_git_commit_sha(),
        "model_version": infer.model_version,
    }
