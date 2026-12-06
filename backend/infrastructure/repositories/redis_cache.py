"""Redis cache adapter (CachePort) — BACKEND-B2.

Keys are namespaced ``rp:cache:<key>`` (rule 19) and TTL-bound when a TTL
is supplied. The redis client is constructed by composition (SPE) and
injected here, which also lets tests pass a fakeredis client. Timeouts are
set on the client at construction in composition (rule 11).
"""

from typing import cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.core.logging import get_logger

logger = get_logger("redis_cache")

KEY_PREFIX = "rp:cache:"


class RedisCache:
    """CachePort over redis.asyncio with namespaced keys."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    def _key(self, key: str) -> str:
        return key if key.startswith(KEY_PREFIX) else f"{KEY_PREFIX}{key}"

    async def ping(self) -> bool:
        try:
            return bool(await self._client.ping())
        except RedisError:
            logger.warning("redis_cache_ping_failed")
            return False

    async def get(self, key: str) -> str | None:
        value = await self._client.get(self._key(key))
        return cast(str, value) if value is not None else None

    async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        if ttl_seconds is not None:
            await self._client.set(self._key(key), value, ex=ttl_seconds)
        else:
            await self._client.set(self._key(key), value)

    async def delete(self, key: str) -> None:
        await self._client.delete(self._key(key))

    async def aclose(self) -> None:
        await self._client.aclose()
