"""Centralized typed configuration loaded from environment variables and .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def normalize_database_url(url: str) -> str:
    """Normalize legacy postgres:// schemes to postgresql:// for psycopg3."""
    text = str(url or "").strip()
    if text.startswith("postgres://"):
        return "postgresql://" + text[len("postgres://") :]
    return text


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="DeliverIQ AI", alias="APP_NAME")
    app_version: str = Field(default="1.0.0", alias="APP_VERSION")
    environment: str = Field(default="development", alias="ENVIRONMENT")
    git_commit_sha: str = Field(default="", alias="GIT_COMMIT_SHA")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    cors_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,"
            "https://deliveriq-517801.web.app,https://deliveriq-517801.firebaseapp.com"
        ),
        alias="CORS_ORIGINS",
    )
    cors_origin_regex: str = Field(default="", alias="CORS_ORIGIN_REGEX")

    # Dataset & ML paths
    dataset_scale: str = Field(default="full", alias="DATASET_SCALE")
    random_seed: int = Field(default=42, alias="RANDOM_SEED")
    data_dir: Path = Field(default=PROJECT_ROOT / "data", alias="DATA_DIR")
    artifacts_dir: Path = Field(default=PROJECT_ROOT / "artifacts", alias="ARTIFACTS_DIR")
    submissions_dir: Path = Field(default=PROJECT_ROOT / "submissions", alias="SUBMISSIONS_DIR")
    model_artifact_path: Path = Field(
        default=PROJECT_ROOT / "artifacts" / "model_bundle.joblib",
        alias="MODEL_ARTIFACT_PATH",
    )
    max_cpu_threads: int = Field(default=4, alias="MAX_CPU_THREADS")
    delay_threshold_min: float = Field(default=35.0, alias="DELAY_THRESHOLD_MIN")

    # PostgreSQL
    postgres_host: str = Field(default="localhost", alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5433, alias="POSTGRES_PORT")
    postgres_db: str = Field(default="deliveriq", alias="POSTGRES_DB")
    postgres_user: str = Field(default="deliveriq", alias="POSTGRES_USER")
    postgres_password: str = Field(default="deliveriq_local_dev_password", alias="POSTGRES_PASSWORD")
    database_url: str = Field(
        default="postgresql://deliveriq:deliveriq_local_dev_password@localhost:5433/deliveriq",
        alias="DATABASE_URL",
    )
    db_pool_min: int = Field(default=2, alias="DB_POOL_MIN")
    db_pool_max: int = Field(default=10, alias="DB_POOL_MAX")
    db_connect_timeout_sec: int = Field(default=0, alias="DB_CONNECT_TIMEOUT_SEC")

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        return normalize_database_url(value)

    # External integrations
    open_meteo_enabled: bool = Field(default=True, alias="OPEN_METEO_ENABLED")
    open_meteo_base_url: str = Field(
        default="https://api.open-meteo.com/v1", alias="OPEN_METEO_BASE_URL"
    )
    open_meteo_archive_url: str = Field(
        default="https://archive-api.open-meteo.com/v1", alias="OPEN_METEO_ARCHIVE_URL"
    )
    external_api_timeout_sec: float = Field(default=6.0, alias="EXTERNAL_API_TIMEOUT_SEC")
    external_cache_ttl_sec: int = Field(default=300, alias="EXTERNAL_CACHE_TTL_SEC")

    routing_provider: str = Field(default="auto", alias="ROUTING_PROVIDER")
    openrouteservice_api_key: str = Field(default="", alias="OPENROUTESERVICE_API_KEY")
    openrouteservice_base_url: str = Field(
        default="https://api.openrouteservice.org", alias="OPENROUTESERVICE_BASE_URL"
    )
    osrm_base_url: str = Field(default="https://router.project-osrm.org", alias="OSRM_BASE_URL")

    tomtom_api_key: str = Field(default="", alias="TOMTOM_API_KEY")
    tomtom_base_url: str = Field(default="https://api.tomtom.com", alias="TOMTOM_BASE_URL")

    # Map style & simulation lifecycle limits
    map_style_url: str = Field(
        default="https://tiles.openfreemap.org/styles/positron",
        alias="VITE_MAP_STYLE_URL",
    )
    simulation_ttl_sec: int = Field(default=3600, alias="SIMULATION_TTL_SEC")
    simulation_max_items: int = Field(default=500, alias="SIMULATION_MAX_ITEMS")

    # Configurable Delay Intelligence thresholds
    delay_rec_min_zone_delay_pct: float = Field(default=25.0, alias="DELAY_REC_MIN_ZONE_DELAY_PCT")
    delay_rec_min_traffic_delay_pct: float = Field(default=40.0, alias="DELAY_REC_MIN_TRAFFIC_DELAY_PCT")
    delay_rec_min_workload_gap_min: float = Field(default=4.0, alias="DELAY_REC_MIN_WORKLOAD_GAP_MIN")
    delay_rec_min_peak_gap_min: float = Field(default=3.0, alias="DELAY_REC_MIN_PEAK_GAP_MIN")
    delay_rec_min_prep_time_min: float = Field(default=18.0, alias="DELAY_REC_MIN_PREP_TIME_MIN")

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def resolve_path(self, p: Path) -> Path:
        if p.is_absolute():
            return p
        return (PROJECT_ROOT / p).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
