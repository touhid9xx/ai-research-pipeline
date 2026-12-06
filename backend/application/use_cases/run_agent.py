"""Use case: run_agent — orchestrate ONE agent step for a stored task.

Flow (architecture rule 4, backend half):
    TaskStorePort -> pending task marked running -> EventBusPort (started)
    -> AgentRuntimePort.run_step (timeout-bounded)
    -> EventBusPort (step_completed | completed | failed)
    -> TaskStorePort.save(final state)

The Synthesize role is the pipeline's final step: completing it marks the
task completed with the default ReportSchema. A runtime failure (or step
timeout) marks the task failed, emits a failed event, and raises
AgentExecutionError. Celery (B5) will call this use case per step; the
LangGraph agent state lives inside the runtime adapter, not here.
"""

import asyncio
import logging
from collections.abc import Mapping

from backend.application.ports import AgentRuntimePort, EventBusPort, TaskStorePort
from backend.domain.entities import AgentEvent, ResearchTask
from backend.domain.exceptions import AgentExecutionError, ValidationError
from backend.domain.value_objects import AgentRole, EventType, ReportSchema, TaskStatus

logger = logging.getLogger(__name__)


class RunAgentUseCase:
    """Run a single agent role step and emit lifecycle events."""

    def __init__(
        self,
        agent_runtime: AgentRuntimePort,
        event_bus: EventBusPort,
        task_store: TaskStorePort,
        *,
        step_timeout_seconds: float = 120.0,
    ) -> None:
        self._agent_runtime = agent_runtime
        self._event_bus = event_bus
        self._task_store = task_store
        self._step_timeout_seconds = step_timeout_seconds

    async def _emit(
        self,
        task: ResearchTask,
        agent_role: AgentRole,
        event_type: EventType,
        payload: Mapping[str, object],
    ) -> None:
        event = AgentEvent.create(task.id, agent_role, event_type, payload)
        await self._event_bus.publish(event.to_dict())

    async def _emit_failed_quietly(
        self, task: ResearchTask, agent_role: AgentRole, exc: Exception
    ) -> None:
        """Best-effort failed-event emission: never mask the root failure."""
        try:
            await self._emit(
                task,
                agent_role,
                EventType.FAILED,
                {"error_type": type(exc).__name__, "error": str(exc)[:300]},
            )
        except Exception:
            logger.warning("failed_event_publish_failed task_id=%s", task.id)

    async def execute(self, task: ResearchTask, agent_role: AgentRole) -> ResearchTask:
        """Run ``agent_role`` for ``task`` (one step) and return the task."""
        if task.status is TaskStatus.COMPLETED:
            raise ValidationError(f"cannot run agent step for completed task {task.id}")

        if task.status is TaskStatus.PENDING:
            task.mark_running()
            await self._task_store.save(task)

        await self._emit(
            task,
            agent_role,
            EventType.STARTED,
            {"model_version": self._agent_runtime.model_version},
        )

        try:
            output = await asyncio.wait_for(
                self._agent_runtime.run_step(
                    task_id=task.id,
                    agent_role=agent_role,
                    topic=task.topic_snippet,
                ),
                timeout=self._step_timeout_seconds,
            )
        except Exception as exc:
            await self._emit_failed_quietly(task, agent_role, exc)
            task.mark_failed()
            await self._task_store.save(task)
            raise AgentExecutionError(
                f"{agent_role.value} agent step failed for task {task.id}"
            ) from exc

        await self._emit(
            task,
            agent_role,
            EventType.STEP_COMPLETED,
            {
                "model_version": self._agent_runtime.model_version,
                "output_keys": sorted(output.keys()),
            },
        )

        if agent_role is AgentRole.SYNTHESIZE:
            task.mark_completed(ReportSchema())
            await self._task_store.save(task)
            await self._emit(
                task,
                agent_role,
                EventType.COMPLETED,
                {"model_version": self._agent_runtime.model_version},
            )
        else:
            await self._task_store.save(task)

        logger.info(
            "agent_step_completed task_id=%s agent_role=%s",
            task.id,
            agent_role.value,
        )
        return task
