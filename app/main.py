"""FastAPI application entrypoint for DeliverIQ AI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import analytics, integrations, predict, simulations, system
from app.core.config import PROJECT_ROOT, get_settings
from app.core.logging import setup_logging
from app.database.connection import get_db_manager
from app.ml.inference import ModelUnavailableError, get_inference_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger = setup_logging(settings.log_level)
    logger.info("Starting %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)

    db = get_db_manager()
    db.open()

    infer = get_inference_service()
    try:
        infer.load()
        logger.info("Loaded ML model bundle: %s", infer.model_version)
    except ModelUnavailableError as exc:
        logger.warning("ML model bundle not loaded at startup: %s", exc)

    yield

    db.close()
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="DeliverIQ AI — Food Delivery Intelligence API",
        description=(
            "Classical ML delivery-time prediction, leakage-safe PostgreSQL operations analytics, "
            "TreeSHAP explainability, external weather/routing enrichment, and interactive route simulation."
        ),
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
    )

    app.include_router(system.router)
    app.include_router(predict.router)
    app.include_router(analytics.router)
    app.include_router(integrations.router)
    app.include_router(simulations.router)

    # Single-origin production serving when frontend/dist has been built
    dist_dir = (PROJECT_ROOT / "frontend" / "dist").resolve()
    if (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/", include_in_schema=False)
        @app.get("/{full_path:path}", include_in_schema=False)
        async def serve_spa(full_path: str = "") -> FileResponse:
            clean = full_path.lstrip("/")
            if clean.startswith(("api/", "docs", "redoc", "openapi.json")) or clean in {"health", "version"}:
                raise HTTPException(status_code=404, detail="Not found")
            if clean:
                candidate = (dist_dir / clean).resolve()
                if candidate.is_file() and dist_dir in candidate.parents:
                    return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
