"""Celery queue adapter (TaskQueuePort) + app factory — BACKEND-B5.

``build_celery_app`` is the single Celery-app construction site used by both
the API container (dispatch) and composition/worker.py (consumption) —
same broker/backend/queue config from the same Settings. Tasks are sent by
name (``research.run_agent``) with a deterministic Celery task id derived
from the research task id, so a repeated enqueue for the same task is
idempotent at the broker-result level. The task body itself lives in
composition/worker.py and wraps the run_agent use case; Celery only
dispatches short-lived steps — LangGraph state stays in the runtime.
"""

from celery import Celery

from backend.core.config import Settings
from backend.core.logging import get_logger

logger = get_logger("celery_queue")

RUN_AGENT_TASK_NAME = "research.run_agent"
DEFAULT_QUEUE_NAME = "rp.research"


def build_celery_app(settings: Settings) -> Celery:
    """Construct the shared Celery app (broker/backend from settings)."""
    app = Celery(
        "ai_research_pipeline",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
    )
    app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_default_queue=settings.celery_queue_name,
        task_time_limit=settings.agent_step_timeout_seconds + 60,
        task_soft_time_limit=settings.agent_step_timeout_seconds + 30,
    )
    return app


class CeleryTaskQueue:
    """TaskQueuePort over Celery send_task (Redis broker in deployment)."""

    def __init__(self, app: Celery, *, queue_name: str = DEFAULT_QUEUE_NAME) -> None:
        self._app = app
        self._queue_name = queue_name

    async def ping(self) -> bool:
        """True when at least one worker answers broadcast ping."""
        try:
            workers = self._app.control.inspect(timeout=1.0).ping()
            return bool(workers)
        except Exception:
            logger.warning("celery_queue_ping_failed")
            return False

    async def enqueue(self, task_id: str, topic_hash: str) -> str:
        """Dispatch research.run_agent; return the Celery task id."""
        result = self._app.send_task(
            RUN_AGENT_TASK_NAME,
            args=[task_id, topic_hash],
            queue=self._queue_name,
            task_id=f"run-agent-{task_id}",
        )
        logger.info(
            "celery_task_enqueued task_id=%s celery_task_id=%s queue=%s",
            task_id,
            result.id,
            self._queue_name,
        )
        return str(result.id)

    async def aclose(self) -> None:
        # Celery app/connection pools are process-lifetime in the API and
        # worker processes; there is no per-adapter handle to close.
        return None
