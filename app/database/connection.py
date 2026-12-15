"""PostgreSQL connection management using psycopg3 connection pool."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Iterator, Optional

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import get_settings, normalize_database_url

logger = logging.getLogger("deliveriq.database")


class DatabaseUnavailableError(RuntimeError):
    """Raised when PostgreSQL cannot be reached or is not initialized."""


class DatabaseManager:
    """Thread-safe psycopg connection pool wrapper with graceful degradation."""

    def __init__(self, database_url: Optional[str] = None) -> None:
        settings = get_settings()
        raw_url = normalize_database_url(database_url or settings.database_url)
        self.database_url = raw_url
        self.min_size = settings.db_pool_min
        self.max_size = settings.db_pool_max
        is_local = any(h in raw_url for h in ("@localhost", "@127.0.0.1", "localhost:", "127.0.0.1:"))
        configured = settings.db_connect_timeout_sec
        self.connect_timeout = configured if configured > 0 else (2 if is_local else 10)
        self.pool_timeout = float(self.connect_timeout) + 2.0
        self.is_pooler = "-pooler" in raw_url or "pgbouncer" in raw_url.lower()
        self._pool: Optional[ConnectionPool] = None

    def open(self) -> None:
        if self._pool is not None:
            return
        try:
            conn_kwargs: dict = {"row_factory": dict_row, "connect_timeout": self.connect_timeout}
            if self.is_pooler:
                conn_kwargs["prepare_threshold"] = None
            self._pool = ConnectionPool(
                conninfo=self.database_url,
                min_size=min(1, self.max_size),
                max_size=self.max_size,
                open=True,
                timeout=self.pool_timeout,
                max_idle=300.0,
                check=ConnectionPool.check_connection,
                kwargs=conn_kwargs,
            )
            logger.info("PostgreSQL connection pool initialized")
        except Exception as exc:
            self._pool = None
            logger.warning("PostgreSQL pool could not initialize immediately: %s", exc)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    @contextmanager
    def connection(self) -> Iterator:
        if self._pool is None:
            self.open()
        if self._pool is None:
            raise DatabaseUnavailableError("PostgreSQL connection pool is unavailable.")
        try:
            with self._pool.connection(timeout=self.pool_timeout) as conn:
                yield conn
        except Exception as exc:
            raise DatabaseUnavailableError(f"PostgreSQL query/connection error: {exc}") from exc

    def health_check(self) -> tuple[bool, str]:
        try:
            connect_kwargs: dict = {
                "connect_timeout": self.connect_timeout,
                "row_factory": dict_row,
            }
            if self.is_pooler:
                connect_kwargs["prepare_threshold"] = None
            conn_cm = (
                psycopg.connect(self.database_url, **connect_kwargs)
                if self._pool is None
                else self.connection()
            )
            with conn_cm as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*)::BIGINT AS cnt FROM historical_orders;")
                    row = cur.fetchone()
                    cnt = int(row["cnt"]) if row else 0
            return True, f"Connected ({cnt:,} historical orders)"
        except Exception as exc:
            return False, str(exc)


_db_manager: Optional[DatabaseManager] = None


def get_db_manager() -> DatabaseManager:
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager
