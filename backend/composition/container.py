"""Composition root — SPE rule 2.

``build_container`` is the ONLY place concrete adapters (and their clients)
are instantiated. BACKEND-B2 wires the Redis cache + task store; the queue,
event bus and agent runtime remain in-memory stubs until B3 (Kafka/
LangChain) and B5 (Celery) swap them behind the same ports — inside this
function only.
"""

from dataclasses import dataclass
from typing import cast

from redis.asyncio import Redis

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.core.config import Settings
from backend.infrastructure.external.memory_adapters import (
    MemoryEventBus,
    MemoryTaskQueue,
    StubAgentRuntime,
)
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.redis_task_store import RedisTaskStore

_REDIS_SOCKET_TIMEOUT_SECONDS = 2.0


@dataclass
class Container:
    """Object graph handed to interfaces via app.state.container."""

    settings: Settings
    cache: CachePort
    task_store: TaskStorePort
    task_queue: TaskQueuePort
    event_bus: EventBusPort
    agent_runtime: AgentRuntimePort

    async def aclose(self) -> None:
        """Dispose every adapter that supports it (flush/close on shutdown)."""
        for port in (
            self.cache,
            self.task_store,
            self.task_queue,
            self.event_bus,
            self.agent_runtime,
        ):
            aclose = getattr(port, "aclose", None)
            if aclose is not None:
                await aclose()


def _redis_client(redis_url: str) -> Redis:
    """Create a lazy redis.asyncio client (connects on first command)."""
    return cast(
        Redis,
        Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=_REDIS_SOCKET_TIMEOUT_SECONDS,
            socket_timeout=_REDIS_SOCKET_TIMEOUT_SECONDS,
            health_check_interval=15,
        ),
    )


def build_container(settings: Settings) -> Container:
    """Build the full object graph. The single wiring point for the app."""
    return Container(
        settings=settings,
        cache=RedisCache(_redis_client(settings.redis_url)),
        task_store=RedisTaskStore(_redis_client(settings.redis_url)),
        task_queue=MemoryTaskQueue(),
        event_bus=MemoryEventBus(),
        agent_runtime=StubAgentRuntime(),
    )
