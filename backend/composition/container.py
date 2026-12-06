"""Composition root — SPE rule 2.

``build_container`` is the ONLY place concrete adapters are instantiated
(Redis client, Kafka producer/consumer, Celery app, LangChain graph arrive
in B2/B3/B5 behind the same ports). BACKEND-B1 wires the in-memory skeleton
adapters so the app runs with zero external services; later stages swap the
implementations inside this function only.
"""

from dataclasses import dataclass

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
from backend.infrastructure.repositories.memory_cache import MemoryCache, MemoryTaskStore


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


def build_container(settings: Settings) -> Container:
    """Build the full object graph. The single wiring point for the app."""
    return Container(
        settings=settings,
        cache=MemoryCache(),
        task_store=MemoryTaskStore(),
        task_queue=MemoryTaskQueue(),
        event_bus=MemoryEventBus(),
        agent_runtime=StubAgentRuntime(),
    )
