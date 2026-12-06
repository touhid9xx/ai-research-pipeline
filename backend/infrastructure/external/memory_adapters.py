"""In-memory queue/event-bus/agent-runtime adapters (BACKEND-B1 skeleton).

Replaced by Celery (B5), Kafka (B3) and LangChain (B3) adapters behind the
same ports. Only composition/ may instantiate them.
"""

from collections.abc import Mapping

from backend.domain.value_objects import AgentRole


class MemoryTaskQueue:
    """List-backed TaskQueuePort. The job id is the task id (idempotency)."""

    def __init__(self) -> None:
        self.enqueued: list[tuple[str, str]] = []

    async def ping(self) -> bool:
        return True

    async def enqueue(self, task_id: str, topic_hash: str) -> str:
        self.enqueued.append((task_id, topic_hash))
        return task_id

    async def aclose(self) -> None:
        return None  # close != clear (mirrors real adapter semantics)


class MemoryEventBus:
    """List-backed EventBusPort collecting published events."""

    def __init__(self) -> None:
        self.events: list[dict[str, object]] = []

    async def ping(self) -> bool:
        return True

    async def publish(self, event: Mapping[str, object]) -> None:
        self.events.append(dict(event))

    async def aclose(self) -> None:
        return None  # close != clear (mirrors real adapter semantics)


class StubAgentRuntime:
    """AgentRuntimePort stub for tests/health checks (real runtime: B3)."""

    model_version = "stub-0.1.0"

    async def ping(self) -> bool:
        return True

    async def run_step(
        self, *, task_id: str, agent_role: AgentRole, topic: str
    ) -> dict[str, object]:
        return {
            "agent_role": agent_role.value,
            "model_version": self.model_version,
            "summary": f"Stub {agent_role.value} step for task {task_id}",
        }

    async def aclose(self) -> None:
        return None
