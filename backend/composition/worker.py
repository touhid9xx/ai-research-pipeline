"""Celery worker entry point (SPE for the worker) — BACKEND-B5.

Run (Windows: the solo pool is required):

    celery -A backend.composition.worker:celery_app worker --loglevel=info --pool=solo -Q rp.research
    # equivalent:
    python -m backend.composition.worker

The worker builds its Container from the SAME factory as the API
(``build_container``) — but lazily, fresh per task execution: redis-py
async clients bind to the event loop of their first use, and each task
runs its own ``asyncio.run`` loop, so a long-lived container would fail
with loop-attachment errors on the second task. Fresh-per-task is the
correctness-first trade-off at this scale; the container is always
closed in a finally block.

The task wraps the run_agent use case across all four roles in order
(search → extract → validate → synthesize) and returns the terminal
status. Celery autoretry covers only transient errors (broker/stream
failures); agent failures are terminal — run_agent has already persisted
the task as failed by then.
"""

import asyncio
import sys
from collections.abc import Callable
from typing import Any

from celery import Celery

from backend.application.use_cases.run_agent import RunAgentUseCase
from backend.composition.container import Container, build_container
from backend.core.config import Settings, get_settings
from backend.core.logging import (
    configure_logging,
    get_logger,
    reset_task_id,
    set_task_id,
)
from backend.domain.entities import ResearchTask
from backend.domain.exceptions import EventStreamError, TaskNotFoundError, ValidationError
from backend.domain.value_objects import AgentRole
from backend.infrastructure.external.celery_queue import RUN_AGENT_TASK_NAME, build_celery_app

logger = get_logger("worker")

PIPELINE_ROLES: tuple[AgentRole, ...] = (
    AgentRole.SEARCH,
    AgentRole.EXTRACT,
    AgentRole.VALIDATE,
    AgentRole.SYNTHESIZE,
)


def build_worker_container(settings: Settings | None = None) -> Container:
    """Build the worker's container from the shared SPE factory."""
    return build_container(settings or get_settings())


async def _execute_pipeline(container: Container, task_id: str, topic_hash: str) -> ResearchTask:
    """Load the task and run all four agent roles in order."""
    task = await container.task_store.get(task_id)
    if task is None:
        raise TaskNotFoundError(f"research task {task_id} does not exist")
    if topic_hash and task.topic_hash.value != topic_hash:
        raise ValidationError(f"topic_hash mismatch for task {task_id}")

    use_case = RunAgentUseCase(
        container.agent_runtime,
        container.event_bus,
        container.task_store,
        step_timeout_seconds=container.settings.agent_step_timeout_seconds,
    )
    for role in PIPELINE_ROLES:
        task = await use_case.execute(task, role)
    return task


async def _run_with_fresh_container(
    container_factory: Callable[[], Container], task_id: str, topic_hash: str
) -> ResearchTask:
    container = container_factory()
    try:
        return await _execute_pipeline(container, task_id, topic_hash)
    finally:
        await container.aclose()


def register_run_agent_task(
    app: Celery,
    container_factory: Callable[[], Container] | None = None,
) -> Any:
    """Register research.run_agent on ``app`` using ``container_factory``."""
    factory: Callable[[], Container] = container_factory or build_worker_container
    # Celery's task registry is process-global by name: re-registering (tests
    # build fresh apps) must replace the previous callable, not be ignored.
    app.tasks.pop(RUN_AGENT_TASK_NAME, None)

    @app.task(  # type: ignore[untyped-decorator]  # celery is untyped (see pyproject)
        name=RUN_AGENT_TASK_NAME,
        bind=True,
        autoretry_for=(EventStreamError, ConnectionError),
        retry_backoff=True,
        retry_backoff_max=60,
        retry_jitter=True,
        max_retries=3,
    )
    def run_agent_task(self: Any, task_id: str, topic_hash: str) -> dict[str, str]:
        configure_logging(get_settings())
        token = set_task_id(task_id)
        try:
            task = asyncio.run(_run_with_fresh_container(factory, task_id, topic_hash))
        finally:
            reset_task_id(token)
        logger.info("celery_task_completed task_id=%s status=%s", task.id, task.status.value)
        return {"task_id": task.id, "status": task.status.value}

    return run_agent_task


# Celery CLI entry: celery -A backend.composition.worker:celery_app worker ...
celery_app = build_celery_app(get_settings())
register_run_agent_task(celery_app)

if __name__ == "__main__":
    celery_app.worker_main(sys.argv[1:] or ["worker", "--loglevel=info"])
