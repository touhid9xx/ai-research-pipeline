"""Unit tests: Celery queue dispatch (fake app) + worker task execution.

The worker task is invoked directly (``.run``) against in-memory fake-port
containers — no broker, no Redis, no network.
"""

import asyncio
from types import SimpleNamespace

import pytest

from backend.composition.worker import build_worker_container, register_run_agent_task
from backend.domain.entities import ResearchTask
from backend.domain.exceptions import AgentExecutionError, TaskNotFoundError, ValidationError
from backend.domain.value_objects import AgentRole, TaskStatus
from backend.infrastructure.external.celery_queue import (
    RUN_AGENT_TASK_NAME,
    CeleryTaskQueue,
    build_celery_app,
)
from backend.tests.conftest import make_test_container, make_test_settings


class StubCeleryApp:
    """Celery-app double recording send_task calls."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, object]]] = []

    def send_task(self, name: str, **kwargs: object) -> SimpleNamespace:
        self.sent.append((name, kwargs))
        return SimpleNamespace(id=kwargs.get("task_id", "stub-id"))


class FailingRuntime:
    model_version = "failing-1.0"

    async def ping(self) -> bool:
        return True

    async def run_step(
        self, *, task_id: str, agent_role: AgentRole, topic: str
    ) -> dict[str, object]:
        raise RuntimeError("agent unavailable")

    async def aclose(self) -> None:
        return None


async def test_celery_queue_dispatches_run_agent_task() -> None:
    stub = StubCeleryApp()
    queue = CeleryTaskQueue(stub, queue_name="rp.research")  # type: ignore[arg-type]
    job_id = await queue.enqueue("task-1", "a" * 64)
    assert job_id == "run-agent-task-1"
    [(name, kwargs)] = stub.sent
    assert name == RUN_AGENT_TASK_NAME
    assert kwargs["args"] == ["task-1", "a" * 64]
    assert kwargs["queue"] == "rp.research"
    assert kwargs["task_id"] == "run-agent-task-1"


async def test_celery_queue_ping_false_when_control_fails() -> None:
    class BrokenControl:
        def inspect(self, timeout: float | None = None) -> object:
            raise RuntimeError("broker down")

    stub = SimpleNamespace(control=BrokenControl())
    queue = CeleryTaskQueue(stub, queue_name="rp.research")  # type: ignore[arg-type]
    assert await queue.ping() is False


def test_build_celery_app_uses_settings_broker_and_queue() -> None:
    settings = make_test_settings(
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
        celery_queue_name="rp.test",
    )
    app = build_celery_app(settings)
    assert app.conf.broker_url == "memory://"
    assert app.conf.result_backend == "cache+memory://"
    assert app.conf.task_default_queue == "rp.test"
    assert app.conf.task_serializer == "json"
    assert list(app.conf.accept_content) == ["json"]


def test_worker_task_runs_pipeline_to_completed() -> None:
    container = make_test_container()
    task = ResearchTask.create("a topic worth researching", model_version="m-1")
    asyncio.run(container.task_store.save(task))

    settings = make_test_settings(celery_broker_url="memory://")
    app = build_celery_app(settings)
    registered = register_run_agent_task(app, container_factory=lambda: container)
    assert RUN_AGENT_TASK_NAME in app.tasks

    result = registered.run(task.id, task.topic_hash.value)

    assert result == {"task_id": task.id, "status": "completed"}
    stored = asyncio.run(container.task_store.get(task.id))
    assert stored is not None and stored.status is TaskStatus.COMPLETED
    event_types = [e["event_type"] for e in container.event_bus.events]  # type: ignore[attr-defined]
    assert event_types.count("step_completed") == 4
    assert event_types[-1] == "completed"
    roles = [e["agent_role"] for e in container.event_bus.events if e["event_type"] == "started"]  # type: ignore[attr-defined]
    assert roles == ["search", "extract", "validate", "synthesize"]


def test_worker_task_unknown_task_raises_not_found() -> None:
    container = make_test_container()
    app = build_celery_app(make_test_settings(celery_broker_url="memory://"))
    registered = register_run_agent_task(app, container_factory=lambda: container)
    with pytest.raises(TaskNotFoundError):
        registered.run("missing-id", "a" * 64)


def test_worker_task_topic_hash_mismatch_rejected() -> None:
    container = make_test_container()
    task = ResearchTask.create("a topic", model_version="m-1")
    asyncio.run(container.task_store.save(task))
    app = build_celery_app(make_test_settings(celery_broker_url="memory://"))
    registered = register_run_agent_task(app, container_factory=lambda: container)
    with pytest.raises(ValidationError):
        registered.run(task.id, "b" * 64)


def test_worker_task_agent_failure_persists_failed_task() -> None:
    container = make_test_container()
    container.agent_runtime = FailingRuntime()  # type: ignore[assignment]
    task = ResearchTask.create("a topic", model_version="m-1")
    asyncio.run(container.task_store.save(task))
    app = build_celery_app(make_test_settings(celery_broker_url="memory://"))
    registered = register_run_agent_task(app, container_factory=lambda: container)
    with pytest.raises(AgentExecutionError):
        registered.run(task.id, task.topic_hash.value)
    stored = asyncio.run(container.task_store.get(task.id))
    assert stored is not None and stored.status is TaskStatus.FAILED


async def test_build_worker_container_wiring() -> None:
    settings = make_test_settings(
        celery_broker_url="memory://",
        celery_result_backend="cache+memory://",
    )
    container = build_worker_container(settings)
    try:
        assert isinstance(container.task_queue, CeleryTaskQueue)
        assert container.celery_app is not None
        assert container.celery_app.conf.broker_url == "memory://"
    finally:
        await container.aclose()
