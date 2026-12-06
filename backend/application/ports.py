"""Outbound ports (typing.Protocol) implemented by infrastructure adapters.

Expanded in BACKEND-B2: TaskStorePort now speaks in domain entities
(ResearchTask) instead of B1's placeholder payload dicts. CachePort keeps a
generic string contract (CachePort is for cache-shaped data, TaskStorePort
for task-shaped persistence). BACKEND-B3/B5 expand EventBusPort and
TaskQueuePort as the Kafka/Celery adapters land. Application code depends
only on these interfaces — never on a concrete client.
"""

from collections.abc import AsyncIterator, Mapping
from typing import Protocol, runtime_checkable

from backend.domain.entities import ResearchTask
from backend.domain.value_objects import AgentRole


@runtime_checkable
class CachePort(Protocol):
    """Key/value cache with TTL (Redis adapter in B2). Keys are namespaced
    by the adapter (``rp:cache:<key>``) and TTL-bound when a TTL is given."""

    async def ping(self) -> bool:
        """Return True when the backing store answers."""
        ...

    async def get(self, key: str) -> str | None:
        """Return the cached value for ``key`` or None."""
        ...

    async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        """Store ``value`` under ``key`` with an optional TTL in seconds."""
        ...

    async def delete(self, key: str) -> None:
        """Remove ``key`` if present."""
        ...

    async def aclose(self) -> None:
        """Release underlying connections."""
        ...


@runtime_checkable
class TaskStorePort(Protocol):
    """Persistence-shaped store for ResearchTask entities (Redis in B2).

    ``topic_hash`` is unique (domain model): saving an existing hash upserts
    by task id and keeps the hash index pointing at that task.
    """

    async def ping(self) -> bool:
        """Return True when the backing store answers."""
        ...

    async def save(self, task: ResearchTask) -> None:
        """Persist ``task`` (insert or overwrite by id)."""
        ...

    async def get(self, task_id: str) -> ResearchTask | None:
        """Return the task for ``task_id`` or None."""
        ...

    async def get_by_topic_hash(self, topic_hash: str) -> ResearchTask | None:
        """Return the task for a topic hash (idempotent submit) or None."""
        ...

    async def aclose(self) -> None:
        """Release underlying connections."""
        ...


@runtime_checkable
class TaskQueuePort(Protocol):
    """Dispatch port for background agent work (Celery in B5)."""

    async def ping(self) -> bool:
        """Return True when the broker answers."""
        ...

    async def enqueue(self, task_id: str, topic_hash: str) -> str:
        """Enqueue work for ``task_id``; return the broker job id."""
        ...

    async def aclose(self) -> None:
        """Release underlying connections / producer handles."""
        ...


@runtime_checkable
class EventBusPort(Protocol):
    """Agent lifecycle event publication (Kafka in B3)."""

    async def ping(self) -> bool:
        """Return True when the event backbone answers."""
        ...

    async def publish(self, event: Mapping[str, object]) -> None:
        """Publish one lifecycle event."""
        ...

    async def aclose(self) -> None:
        """Flush and release the producer."""
        ...


@runtime_checkable
class EventStreamPort(Protocol):
    """Inbound event stream for one task (Kafka consumer in B3/B4).

    Yields raw event mappings (deserialized Kafka payloads); the
    stream_events use case validates them into AgentEvent entities.
    """

    def stream_events(self, *, task_id: str | None = None) -> AsyncIterator[Mapping[str, object]]:
        """Yield event mappings, optionally filtered to one task."""
        ...

    async def ping(self) -> bool:
        """Return True when the broker is reachable."""
        ...

    async def aclose(self) -> None:
        """Close the underlying consumer."""
        ...


@runtime_checkable
class AgentRuntimePort(Protocol):
    """Agent execution boundary (LangChain create_agent in B3).

    ``run_step`` executes ONE agent role for a task and returns its
    structured output as a plain mapping (domain/application never see
    LangChain types). ``topic`` is the task's stored snippet — the
    agent-visible topic text (raw topics are hashed at submit time).
    """

    model_version: str

    async def ping(self) -> bool:
        """Return True when the agent runtime is available."""
        ...

    async def run_step(
        self, *, task_id: str, agent_role: AgentRole, topic: str
    ) -> Mapping[str, object]:
        """Run one agent step; return structured output mapping."""
        ...

    async def aclose(self) -> None:
        """Release runtime resources."""
        ...
