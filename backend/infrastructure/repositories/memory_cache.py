"""In-memory cache + task store adapters (BACKEND-B1 skeleton).

These keep B1 runnable and testable with zero external services. They are
replaced by Redis adapters in BACKEND-B2 (redis_cache.py / redis_task_store.py)
and remain useful as test doubles. Only composition/ may instantiate them.
"""

import time
from collections.abc import Mapping


class MemoryCache:
    """Dict-backed CachePort with lazy TTL expiry."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float | None]] = {}

    async def ping(self) -> bool:
        return True

    async def get(self, key: str) -> str | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at is not None and expires_at <= time.monotonic():
            del self._store[key]
            return None
        return value

    async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        expires_at = time.monotonic() + ttl_seconds if ttl_seconds is not None else None
        self._store[key] = (value, expires_at)

    async def delete(self, key: str) -> None:
        self._store.pop(key, None)

    async def aclose(self) -> None:
        self._store.clear()


class MemoryTaskStore:
    """Dict-backed TaskStorePort."""

    def __init__(self) -> None:
        self._tasks: dict[str, dict[str, str]] = {}

    async def ping(self) -> bool:
        return True

    async def save(self, task_id: str, payload: Mapping[str, str]) -> None:
        self._tasks[task_id] = dict(payload)

    async def get(self, task_id: str) -> dict[str, str] | None:
        task = self._tasks.get(task_id)
        return dict(task) if task is not None else None

    async def aclose(self) -> None:
        self._tasks.clear()
