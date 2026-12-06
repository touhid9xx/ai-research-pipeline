"""Outbound ports (typing.Protocol) implemented by infrastructure adapters.

Created in B1 with the minimal health/cache contract so the SPE container and
deps type-check; BACKEND-B2/B3/B5 expand these protocols as the Redis, Kafka,
Celery and LangChain adapters land. Application code depends only on these
interfaces — never on a concrete client.

Payloads are plain ``Mapping``/``str`` in B1 so the layer stays free of any
persistence or agent-framework types.
"""

from collections.abc import Mapping
from typing import Protocol, runtime_checkable


@runtime_checkable
class CachePort(Protocol):
    """Key/value cache with TTL (Redis in B2)."""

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


@runtime_checkable
class TaskStorePort(Protocol):
    """Persistence-shaped store for research task state (Redis in B2)."""

    async def ping(self) -> bool:
        """Return True when the backing store answers."""
        ...

    async def save(self, task_id: str, payload: Mapping[str, str]) -> None:
        """Persist the task payload under ``task_id``."""
        ...

    async def get(self, task_id: str) -> dict[str, str] | None:
        """Return the stored payload for ``task_id`` or None."""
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


@runtime_checkable
class EventBusPort(Protocol):
    """Agent lifecycle event publication (Kafka in B3)."""

    async def ping(self) -> bool:
        """Return True when the event backbone answers."""
        ...

    async def publish(self, event: Mapping[str, object]) -> None:
        """Publish one lifecycle event."""
        ...


@runtime_checkable
class AgentRuntimePort(Protocol):
    """Agent execution boundary (LangChain create_agent in B3)."""

    model_version: str

    async def ping(self) -> bool:
        """Return True when the agent runtime is available."""
        ...
