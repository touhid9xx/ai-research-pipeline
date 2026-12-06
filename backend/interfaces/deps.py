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
    EventStreamPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.application.use_cases.stream_events import StreamEventsUseCase
from backend.application.use_cases.submit_research import SubmitResearchUseCase
from backend.core.config import Settings
from backend.domain.exceptions import EventStreamError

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


def get_event_stream(request: Request) -> EventStreamPort:
    """Return the inbound event-stream port (Kafka consumer) or 502."""
    consumer = get_container(request).event_consumer
    if consumer is None:
        raise EventStreamError("event consumer is not configured")
    return consumer


def get_submit_research_use_case(request: Request) -> SubmitResearchUseCase:
    """Assemble the submit use case from container ports + settings."""
    container = get_container(request)
    return SubmitResearchUseCase(
        container.task_store,
        container.task_queue,
        model_version=container.settings.agent_model_version,
    )


async def get_stream_events_use_case(request: Request) -> StreamEventsUseCase:
    """Assemble the SSE stream use case with a PER-CONNECTION consumer.

    A fresh consumer (unique group, replay from earliest) per SSE
    connection — a long-lived singleton consumer wedges after a
    cancelled stream and shared groups lose replay for later clients.
    Falls back to the container's fixed consumer (tests) when no
    factory is wired. Async because AIOConsumer construction binds
    the running event loop (sync deps run in a threadpool → RuntimeError).
    """
    container = get_container(request)
    factory = container.event_consumer_factory
    if factory is not None:
        return StreamEventsUseCase(factory())
    return StreamEventsUseCase(get_event_stream(request))
