"""FastAPI DI providers (SPE rule 4).

These READ from ``app.state.container`` — they never construct adapters.
The Container type is imported only under TYPE_CHECKING: interfaces must not
import composition (or infrastructure) at runtime. Composition imports this
module; the dependency arrow stays one-way.
"""

from typing import TYPE_CHECKING

from fastapi import Request

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.core.config import Settings

if TYPE_CHECKING:
    from backend.composition.container import Container


def get_container(request: Request) -> "Container":
    """Return the container attached to the app by the lifespan."""
    container: Container = request.app.state.container
    return container


def get_settings(request: Request) -> Settings:
    """Return the settings attached to the app by the factory/lifespan."""
    settings: Settings = request.app.state.settings
    return settings


def get_cache(request: Request) -> CachePort:
    """Return the cache port from the container."""
    return get_container(request).cache


def get_task_store(request: Request) -> TaskStorePort:
    """Return the task-store port from the container."""
    return get_container(request).task_store


def get_task_queue(request: Request) -> TaskQueuePort:
    """Return the task-queue port from the container."""
    return get_container(request).task_queue


def get_event_bus(request: Request) -> EventBusPort:
    """Return the event-bus port from the container."""
    return get_container(request).event_bus


def get_agent_runtime(request: Request) -> AgentRuntimePort:
    """Return the agent-runtime port from the container."""
    return get_container(request).agent_runtime
