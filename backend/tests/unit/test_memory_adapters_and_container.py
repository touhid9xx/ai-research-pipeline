"""Unit tests: B1 in-memory adapters, port conformance, SPE container, deps."""

from types import SimpleNamespace

import pytest

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.composition.container import build_container
from backend.core.config import Settings
from backend.infrastructure.external.memory_adapters import (
    MemoryEventBus,
    MemoryTaskQueue,
    StubAgentRuntime,
)
from backend.infrastructure.repositories.memory_cache import MemoryCache, MemoryTaskStore
from backend.interfaces.deps import (
    get_agent_runtime,
    get_cache,
    get_container,
    get_event_bus,
    get_settings,
    get_task_queue,
    get_task_store,
)
from backend.tests.conftest import make_test_container


async def test_memory_cache_set_get_delete_roundtrip(fake_cache: MemoryCache) -> None:
    assert await fake_cache.get("missing") is None
    await fake_cache.set("rp:cache:abc", "value")
    assert await fake_cache.get("rp:cache:abc") == "value"
    await fake_cache.delete("rp:cache:abc")
    assert await fake_cache.get("rp:cache:abc") is None
    await fake_cache.delete("rp:cache:abc")  # deleting twice is fine


async def test_memory_cache_expires_entries(fake_cache: MemoryCache) -> None:
    await fake_cache.set("rp:cache:ttl", "value", ttl_seconds=0)
    assert await fake_cache.get("rp:cache:ttl") is None


async def test_memory_task_store_save_get_and_copy_isolation(
    fake_task_store: MemoryTaskStore,
) -> None:
    assert await fake_task_store.get("nope") is None
    payload = {"status": "pending", "topic_hash": "abc"}
    await fake_task_store.save("t-1", payload)
    payload["status"] = "mutated"
    stored = await fake_task_store.get("t-1")
    assert stored == {"status": "pending", "topic_hash": "abc"}
    stored["status"] = "mutated-again"
    assert (await fake_task_store.get("t-1"))["status"] == "pending"


async def test_memory_task_queue_enqueue_returns_task_id(fake_task_queue: MemoryTaskQueue) -> None:
    job_id = await fake_task_queue.enqueue("t-1", "hash-1")
    assert job_id == "t-1"
    assert fake_task_queue.enqueued == [("t-1", "hash-1")]


async def test_memory_event_bus_publishes_copies(fake_event_bus: MemoryEventBus) -> None:
    event: dict[str, object] = {"event_type": "started"}
    await fake_event_bus.publish(event)
    event["event_type"] = "mutated"
    assert fake_event_bus.events == [{"event_type": "started"}]


async def test_adapters_satisfy_ports_and_ping() -> None:
    assert isinstance(MemoryCache(), CachePort)
    assert isinstance(MemoryTaskStore(), TaskStorePort)
    assert isinstance(MemoryTaskQueue(), TaskQueuePort)
    assert isinstance(MemoryEventBus(), EventBusPort)
    runtime = StubAgentRuntime()
    assert isinstance(runtime, AgentRuntimePort)
    assert runtime.model_version == "stub-0.1.0"
    for adapter in (MemoryCache(), MemoryTaskStore(), MemoryTaskQueue(), MemoryEventBus(), runtime):
        assert await adapter.ping() is True


async def test_build_container_wires_all_ports() -> None:
    settings = Settings(_env_file=None, environment="test")
    container = build_container(settings)
    assert container.settings is settings
    assert isinstance(container.cache, MemoryCache)
    assert isinstance(container.agent_runtime, StubAgentRuntime)
    await container.aclose()  # must not raise


def test_deps_read_from_container() -> None:
    container = make_test_container()
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(container=container, settings=container.settings))
    )
    assert get_container(request) is container
    assert get_settings(request) is container.settings
    assert get_cache(request) is container.cache
    assert get_task_store(request) is container.task_store
    assert get_task_queue(request) is container.task_queue
    assert get_event_bus(request) is container.event_bus
    assert get_agent_runtime(request) is container.agent_runtime


async def test_container_aclose_tolerates_ports_without_aclose() -> None:
    class BareCache:
        async def ping(self) -> bool:
            return True

        async def get(self, key: str) -> str | None:
            return None

        async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
            return None

        async def delete(self, key: str) -> None:
            return None

    container = make_test_container()
    container.cache = BareCache()  # type: ignore[assignment]
    await container.aclose()  # ports lacking aclose are skipped


@pytest.mark.parametrize(
    "adapter",
    [MemoryCache(), MemoryTaskStore(), MemoryTaskQueue(), MemoryEventBus(), StubAgentRuntime()],
)
async def test_memory_adapters_aclose_is_safe(adapter: object) -> None:
    await adapter.aclose()  # type: ignore[attr-defined]
