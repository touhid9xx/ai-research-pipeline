"""In-memory cache + task store adapters.

Originally the BACKEND-B1 skeleton; since B2 they serve as test doubles
behind the same ports as the Redis adapters. Only composition/ (and tests)
may instantiate them.
"""

import time

from backend.domain.entities import ResearchTask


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
        # Closing a handle must not delete data (mirrors Redis semantics);
        # the dict lives until the adapter itself is garbage-collected.
        return None


class MemoryTaskStore:
    """Dict-backed TaskStorePort. Stores deep copies (dict round-trip) so
    callers cannot mutate stored state by reference."""

    def __init__(self) -> None:
        self._tasks: dict[str, ResearchTask] = {}
        self._by_topic_hash: dict[str, str] = {}

    async def ping(self) -> bool:
        return True

    async def save(self, task: ResearchTask) -> None:
        self._tasks[task.id] = ResearchTask.from_dict(task.to_dict())
        self._by_topic_hash[task.topic_hash.value] = task.id

    async def get(self, task_id: str) -> ResearchTask | None:
        task = self._tasks.get(task_id)
        return ResearchTask.from_dict(task.to_dict()) if task is not None else None

    async def get_by_topic_hash(self, topic_hash: str) -> ResearchTask | None:
        task_id = self._by_topic_hash.get(topic_hash)
        return await self.get(task_id) if task_id is not None else None

    async def aclose(self) -> None:
        # See MemoryCache.aclose: close != delete.
        return None
