"""Shared TTL cache and resilient HTTP client helpers for external API adapters."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional, Tuple


class TTLCache:
    """Thread-safe in-memory TTL cache for external API responses."""

    def __init__(self, ttl_sec: int = 300, max_items: int = 512) -> None:
        self.ttl_sec = max(1, ttl_sec)
        self.max_items = max_items
        self._store: dict[str, Tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        now = time.monotonic()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expires_at, val = item
            if now > expires_at:
                self._store.pop(key, None)
                return None
            return val

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self.max_items:
                # Evict oldest entry
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (now + self.ttl_sec, value)


def retry_request(fn: Callable[[], Any], retries: int = 2, base_delay_sec: float = 0.25) -> Any:
    """Execute an HTTP operation with bounded retries on transient errors."""
    last_exc: Optional[Exception] = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(base_delay_sec * (attempt + 1))
    assert last_exc is not None
    raise last_exc
