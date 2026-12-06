"""Unit tests: run_agent use case with fake runtime + fake event bus."""

import asyncio

import pytest

from backend.application.use_cases.run_agent import RunAgentUseCase
from backend.domain.entities import ResearchTask
from backend.domain.exceptions import AgentExecutionError, ValidationError
from backend.domain.value_objects import AgentRole, EventType, TaskStatus
from backend.infrastructure.external.memory_adapters import MemoryEventBus
from backend.infrastructure.repositories.memory_cache import MemoryTaskStore


class FakeAgentRuntime:
    """AgentRuntimePort fake: records calls, optionally fails or hangs."""

    model_version = "fake-runtime-1.0"

    def __init__(self, *, fail: bool = False, hang: bool = False) -> None:
        self.calls: list[tuple[str, AgentRole, str]] = []
        self._fail = fail
        self._hang = hang

    async def ping(self) -> bool:
        return True

    async def run_step(
        self, *, task_id: str, agent_role: AgentRole, topic: str
    ) -> dict[str, object]:
        self.calls.append((task_id, agent_role, topic))
        if self._hang:
            await asyncio.Event().wait()
        if self._fail:
            raise RuntimeError("stub model unavailable")
        return {"summary": "fake step output"}

    async def aclose(self) -> None:
        return None


def _setup(
    runtime: FakeAgentRuntime, *, timeout: float = 120.0
) -> tuple[RunAgentUseCase, MemoryTaskStore, MemoryEventBus]:
    store = MemoryTaskStore()
    bus = MemoryEventBus()
    use_case = RunAgentUseCase(runtime, bus, store, step_timeout_seconds=timeout)
    return use_case, store, bus


def _event_types(bus: MemoryEventBus) -> list[str]:
    return [str(e["event_type"]) for e in bus.events]


async def test_run_agent_emits_events_on_step_complete() -> None:
    runtime = FakeAgentRuntime()
    use_case, store, bus = _setup(runtime)
    task = ResearchTask.create("quantum error correction", model_version="m-1")
    await store.save(task)

    result = await use_case.execute(task, AgentRole.SEARCH)

    assert result.status is TaskStatus.RUNNING
    assert runtime.calls == [(task.id, AgentRole.SEARCH, task.topic_snippet)]
    assert _event_types(bus) == [EventType.STARTED.value, EventType.STEP_COMPLETED.value]
    assert bus.events[0]["agent_role"] == "search"
    assert bus.events[0]["task_id"] == task.id
    assert bus.events[1]["payload"]["output_keys"] == ["summary"]  # type: ignore[index]
    stored = await store.get(task.id)
    assert stored is not None and stored.status is TaskStatus.RUNNING


async def test_run_agent_synthesize_completes_task() -> None:
    runtime = FakeAgentRuntime()
    use_case, store, bus = _setup(runtime)
    task = ResearchTask.create("a topic", model_version="m-1")
    task.mark_running()
    await store.save(task)

    result = await use_case.execute(task, AgentRole.SYNTHESIZE)

    assert result.status is TaskStatus.COMPLETED
    assert result.report_schema is not None
    assert _event_types(bus) == [
        EventType.STARTED.value,
        EventType.STEP_COMPLETED.value,
        EventType.COMPLETED.value,
    ]
    stored = await store.get(task.id)
    assert stored is not None and stored.status is TaskStatus.COMPLETED


async def test_run_agent_failure_marks_failed_and_emits_failed_event() -> None:
    runtime = FakeAgentRuntime(fail=True)
    use_case, store, bus = _setup(runtime)
    task = ResearchTask.create("a topic", model_version="m-1")
    await store.save(task)

    with pytest.raises(AgentExecutionError):
        await use_case.execute(task, AgentRole.VALIDATE)

    assert task.status is TaskStatus.FAILED
    assert _event_types(bus) == [EventType.STARTED.value, EventType.FAILED.value]
    assert bus.events[1]["payload"]["error_type"] == "RuntimeError"  # type: ignore[index]
    stored = await store.get(task.id)
    assert stored is not None and stored.status is TaskStatus.FAILED


async def test_run_agent_timeout_fails_the_step() -> None:
    runtime = FakeAgentRuntime(hang=True)
    use_case, _store, bus = _setup(runtime, timeout=0.01)
    task = ResearchTask.create("a topic", model_version="m-1")

    with pytest.raises(AgentExecutionError):
        await use_case.execute(task, AgentRole.EXTRACT)

    assert task.status is TaskStatus.FAILED
    assert _event_types(bus)[-1] == EventType.FAILED.value


async def test_run_agent_rejects_completed_tasks() -> None:
    runtime = FakeAgentRuntime()
    use_case, _store, _bus = _setup(runtime)
    task = ResearchTask.create("a topic", model_version="m-1")
    task.mark_running()
    from backend.domain.value_objects import ReportSchema

    task.mark_completed(ReportSchema())

    with pytest.raises(ValidationError):
        await use_case.execute(task, AgentRole.SEARCH)
    assert runtime.calls == []
