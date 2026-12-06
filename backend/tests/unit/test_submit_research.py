"""Unit tests: submit_research use case with fake ports (no Redis/Celery)."""

import pytest

from backend.application.use_cases.submit_research import SubmitResearchUseCase
from backend.domain.exceptions import ValidationError
from backend.domain.value_objects import TaskStatus, TopicHash
from backend.infrastructure.external.memory_adapters import MemoryTaskQueue
from backend.infrastructure.repositories.memory_cache import MemoryTaskStore

MODEL_VERSION = "test-model-1.0"


def _use_case() -> tuple[SubmitResearchUseCase, MemoryTaskStore, MemoryTaskQueue]:
    store = MemoryTaskStore()
    queue = MemoryTaskQueue()
    return SubmitResearchUseCase(store, queue, model_version=MODEL_VERSION), store, queue


async def test_submit_research_returns_task_id() -> None:
    use_case, store, queue = _use_case()
    task = await use_case.execute("quantum error correction advances")
    assert task.id
    assert task.status is TaskStatus.PENDING
    assert task.model_version == MODEL_VERSION
    assert task.topic_hash == TopicHash.create("quantum error correction advances")
    assert queue.enqueued == [(task.id, task.topic_hash.value)]
    stored = await store.get(task.id)
    assert stored is not None and stored.id == task.id


async def test_submit_research_is_idempotent_per_topic_hash() -> None:
    use_case, _store, queue = _use_case()
    first = await use_case.execute("same topic submitted twice")
    second = await use_case.execute("same topic submitted twice")
    assert second.id == first.id
    assert len(queue.enqueued) == 1


async def test_submit_research_distinct_topics_get_distinct_tasks() -> None:
    use_case, _store, queue = _use_case()
    one = await use_case.execute("topic one")
    two = await use_case.execute("topic two")
    assert one.id != two.id
    assert len(queue.enqueued) == 2


@pytest.mark.parametrize("topic", ["", "   ", "\n"])
async def test_submit_research_rejects_empty_topics(topic: str) -> None:
    use_case, store, queue = _use_case()
    with pytest.raises(ValidationError):
        await use_case.execute(topic)
    assert queue.enqueued == []
    assert await store.get_by_topic_hash(TopicHash.create("x").value) is None


async def test_submit_research_rejects_oversized_topics() -> None:
    use_case, _store, queue = _use_case()
    with pytest.raises(ValidationError):
        await use_case.execute("x" * 2001)
    assert queue.enqueued == []


async def test_submit_research_never_enqueues_raw_topic() -> None:
    use_case, _store, queue = _use_case()
    task = await use_case.execute("a very secret research topic")
    enqueued_task_id, enqueued_hash = queue.enqueued[0]
    assert enqueued_task_id == task.id
    assert enqueued_hash == task.topic_hash.value
    assert "secret" not in enqueued_hash
