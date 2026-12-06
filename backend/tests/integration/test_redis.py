"""Integration tests: Redis cache + task-store adapters via fakeredis."""

import pytest
from fakeredis import aioredis as fake_aioredis
from redis.exceptions import RedisError

from backend.domain.entities import ResearchTask
from backend.domain.value_objects import ReportSchema, TaskStatus
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.redis_task_store import RedisTaskStore


def _fake_client() -> fake_aioredis.FakeRedis:
    return fake_aioredis.FakeRedis(decode_responses=True)


class BrokenRedis:
    """Client double whose ping raises RedisError (adapter must swallow to False)."""

    async def ping(self) -> bool:
        raise RedisError("connection refused")


async def test_redis_cache_set_get_delete_roundtrip() -> None:
    client = _fake_client()
    cache = RedisCache(client)  # type: ignore[arg-type]
    assert await cache.ping() is True
    assert await cache.get("missing") is None
    await cache.set("greeting", "hello")
    assert await cache.get("greeting") == "hello"
    assert await cache.get("rp:cache:greeting") == "hello"  # already-namespaced key
    # Namespacing rule 19: raw storage key is rp:cache:<key>
    assert await client.get("rp:cache:greeting") == "hello"
    await cache.delete("greeting")
    assert await cache.get("greeting") is None
    await cache.aclose()


async def test_redis_cache_ttl_is_applied() -> None:
    client = _fake_client()
    cache = RedisCache(client)  # type: ignore[arg-type]
    await cache.set("session", "value", ttl_seconds=60)
    assert await cache.get("session") == "value"
    ttl = await client.ttl("rp:cache:session")
    assert 0 < ttl <= 60
    await cache.aclose()


async def test_redis_cache_ping_returns_false_on_error() -> None:
    cache = RedisCache(BrokenRedis())  # type: ignore[arg-type]
    assert await cache.ping() is False


async def test_redis_task_store_save_get_roundtrip() -> None:
    client = _fake_client()
    store = RedisTaskStore(client)  # type: ignore[arg-type]
    assert await store.ping() is True
    assert await store.get("missing") is None
    assert await store.get_by_topic_hash("0" * 64) is None

    task = ResearchTask.create("solid-state batteries", model_version="m-2", task_id="task-1")
    await store.save(task)

    stored = await store.get("task-1")
    assert stored == task
    by_hash = await store.get_by_topic_hash(task.topic_hash.value)
    assert by_hash is not None and by_hash.id == "task-1"
    # Raw storage is JSON under the namespaced key + hash index key.
    assert await client.get("rp:task:task-1") is not None
    assert await client.get(f"rp:task:by-hash:{task.topic_hash.value}") == "task-1"
    await store.aclose()


async def test_redis_task_store_overwrite_updates_state() -> None:
    store = RedisTaskStore(_fake_client())  # type: ignore[arg-type]
    task = ResearchTask.create("transformer inference costs", model_version="m-2", task_id="t-2")
    await store.save(task)
    task.mark_running()
    task.mark_completed(ReportSchema())
    await store.save(task)
    stored = await store.get("t-2")
    assert stored is not None
    assert stored.status is TaskStatus.COMPLETED
    assert stored.report_schema == ReportSchema()
    await store.aclose()


async def test_redis_task_store_ping_returns_false_on_error() -> None:
    store = RedisTaskStore(BrokenRedis())  # type: ignore[arg-type]
    assert await store.ping() is False


@pytest.mark.parametrize(
    "adapter_factory",
    [RedisCache, RedisTaskStore],
)
async def test_redis_adapters_aclose_is_safe(adapter_factory: object) -> None:
    adapter = adapter_factory(_fake_client())  # type: ignore[operator,arg-type]
    await adapter.aclose()
