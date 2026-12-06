"""Use case: submit_research — validate a topic, persist the task, enqueue it.

Flow (architecture rule 1, backend half):
    topic -> domain validation (TopicHash) -> idempotent lookup by hash ->
    ResearchTask.create -> TaskStorePort.save -> TaskQueuePort.enqueue

The raw topic is never stored or enqueued as-is beyond the domain snippet:
the store keeps hash + snippet, the queue receives (task_id, topic_hash).
Submitting the same topic twice returns the existing task without
enqueueing duplicate work (idempotency).
"""

import logging

from backend.application.ports import TaskQueuePort, TaskStorePort
from backend.domain.entities import ResearchTask
from backend.domain.value_objects import TopicHash

logger = logging.getLogger(__name__)


class SubmitResearchUseCase:
    """Validate -> dedupe -> persist -> enqueue a research task."""

    def __init__(
        self,
        task_store: TaskStorePort,
        task_queue: TaskQueuePort,
        *,
        model_version: str,
    ) -> None:
        self._task_store = task_store
        self._task_queue = task_queue
        self._model_version = model_version

    async def execute(self, topic: str) -> ResearchTask:
        """Submit ``topic`` and return its ResearchTask (202-handler input).

        Raises domain ValidationError for empty/oversized topics.
        """
        topic_hash = TopicHash.create(topic)  # domain validation lives here

        existing = await self._task_store.get_by_topic_hash(topic_hash.value)
        if existing is not None:
            logger.info(
                "research_submit_deduped task_id=%s topic_hash=%s",
                existing.id,
                topic_hash.short(),
            )
            return existing

        task = ResearchTask.create(topic, model_version=self._model_version)

        await self._task_store.save(task)
        job_id = await self._task_queue.enqueue(task.id, topic_hash.value)
        logger.info(
            "research_submitted task_id=%s topic_hash=%s topic_len=%d job_id=%s",
            task.id,
            topic_hash.short(),
            len(topic),
            job_id,
        )
        return task
