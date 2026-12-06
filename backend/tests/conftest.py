"""Shared fixtures: fake ports + an httpx client built via create_app (SPE).

The test container is assembled from the in-memory B1 adapters behind the
application ports — no Redis/Kafka/Celery/LangChain anywhere near unit and
integration tests (rule 24-26).
"""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.composition.app_factory import create_app
from backend.composition.container import Container
from backend.composition.lifespan import lifespan
from backend.core.config import Settings
from backend.infrastructure.external.memory_adapters import (
    MemoryEventBus,
    MemoryTaskQueue,
    StubAgentRuntime,
)
from backend.infrastructure.repositories.memory_cache import MemoryCache, MemoryTaskStore


def make_test_settings(**overrides: object) -> Settings:
    """Settings for tests: env file ignored, metrics off (instrumentator
    registers globally and may only instrument one app per process)."""
    kwargs: dict[str, object] = {"environment": "test", "metrics_enabled": False}
    kwargs.update(overrides)
    return Settings(_env_file=None, **kwargs)


def make_test_container(settings: Settings | None = None) -> Container:
    """Container wired with fake (in-memory) ports."""
    resolved = settings or make_test_settings()
    return Container(
        settings=resolved,
        cache=MemoryCache(),
        task_store=MemoryTaskStore(),
        task_queue=MemoryTaskQueue(),
        event_bus=MemoryEventBus(),
        agent_runtime=StubAgentRuntime(),
    )


@pytest.fixture
def test_settings() -> Settings:
    return make_test_settings()


@pytest.fixture
def fake_cache() -> MemoryCache:
    return MemoryCache()


@pytest.fixture
def fake_task_store() -> MemoryTaskStore:
    return MemoryTaskStore()


@pytest.fixture
def fake_task_queue() -> MemoryTaskQueue:
    return MemoryTaskQueue()


@pytest.fixture
def fake_event_bus() -> MemoryEventBus:
    return MemoryEventBus()


@pytest.fixture
def fake_agent_runtime() -> StubAgentRuntime:
    return StubAgentRuntime()


@pytest.fixture
def test_container(test_settings: Settings) -> Container:
    return make_test_container(test_settings)


@pytest_asyncio.fixture
async def async_client(test_container: Container) -> AsyncIterator[AsyncClient]:
    """httpx client against a create_app() app with the test container.

    Enters the real lifespan so app.state.container wiring is exercised.
    """
    app = create_app(test_container.settings, container=test_container)
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(lifespan(app))
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
