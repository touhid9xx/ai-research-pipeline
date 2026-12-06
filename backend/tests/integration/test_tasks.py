"""Integration tests: Celery eager dispatch runs the full pipeline.

Uses Celery's in-process eager mode against fake-port containers — the
real Redis-broker worker path is exercised by the manual live check.
"""

import asyncio

from celery import Celery

from backend.composition.worker import build_worker_container, register_run_agent_task
from backend.domain.entities import ResearchTask
from backend.domain.value_objects import TaskStatus
from backend.infrastructure.external.celery_queue import RUN_AGENT_TASK_NAME, build_celery_app
from backend.tests.conftest import make_test_container, make_test_settings


def test_eager_task_dispatch_runs_pipeline_to_completed() -> None:
    container = make_test_container()
    task = ResearchTask.create("eager dispatch topic", model_version="m-1")
    asyncio.run(container.task_store.save(task))

    app = build_celery_app(
        make_test_settings(
            celery_broker_url="memory://",
            celery_result_backend="cache+memory://",
        )
    )
    app.conf.task_always_eager = True
    registered = register_run_agent_task(app, container_factory=lambda: container)
    assert RUN_AGENT_TASK_NAME in app.tasks

    # NOTE: app.send_task() ignores task_always_eager (it publishes to the
    # broker); apply_async on the registered task honours eager mode.
    result = registered.apply_async(
        args=[task.id, task.topic_hash.value],
        task_id=f"run-agent-{task.id}",
        queue="rp.research",
    )
    assert result.id == f"run-agent-{task.id}"
    assert result.get(timeout=10) == {"task_id": task.id, "status": "completed"}

    stored = asyncio.run(container.task_store.get(task.id))
    assert stored is not None and stored.status is TaskStatus.COMPLETED
    assert len(container.event_bus.events) == 9  # type: ignore[attr-defined]


async def test_worker_container_uses_shared_celery_factory() -> None:
    # build_container constructs AIOProducer/AIOConsumer, which bind the
    # running event loop — so (like the lifespan and the worker task) it
    # must be called from async context.
    settings = make_test_settings(
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        celery_queue_name="rp.research",
    )
    container = build_worker_container(settings)
    assert isinstance(container.celery_app, Celery)
    assert container.celery_app.conf.broker_url == "memory://"
    assert container.celery_app.conf.task_default_queue == "rp.research"
    await container.aclose()
