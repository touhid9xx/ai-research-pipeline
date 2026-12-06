"""Research routes (BACKEND-B4) under /api/v1/research:

    POST /research                202 {task_id}   (submit_research use case)
    GET  /research/{task_id}      200 task        (task-store poll)
    GET  /research/{task_id}/events  SSE stream   (Kafka consumer → frames)

Errors use the uniform envelope (interfaces/errors.py); request_id is
propagated by middleware into logs, responses, and the error envelope.
SSE frames are ``event: <type>\\nid: <id>\\ndata: <json>\\n\\n`` with
``: heartbeat`` comments every SSE_HEARTBEAT_SECONDS of silence; a pump
task owns the upstream stream so heartbeat timeouts never cancel it, and
client disconnect cancels the pump cleanly.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from backend.application.ports import TaskStorePort
from backend.application.use_cases.stream_events import StreamEventsUseCase
from backend.application.use_cases.submit_research import SubmitResearchUseCase
from backend.core.logging import get_logger
from backend.domain.entities import AgentEvent, ResearchTask
from backend.domain.exceptions import TaskNotFoundError
from backend.interfaces.deps import (
    get_stream_events_use_case,
    get_submit_research_use_case,
    get_task_store,
)
from backend.interfaces.schemas.research import (
    ResearchTaskResponse,
    SubmitResearchRequest,
    SubmitResearchResponse,
)

logger = get_logger("routes_research")

router = APIRouter(prefix="/api/v1/research", tags=["research"])

SSE_HEARTBEAT_SECONDS = 15.0


def _task_not_found(task_id: str) -> TaskNotFoundError:
    return TaskNotFoundError(f"research task {task_id} does not exist")


def _format_sse(event: AgentEvent) -> str:
    payload = json.dumps(event.to_dict(), default=str)
    return f"event: {event.event_type.value}\nid: {event.id}\ndata: {payload}\n\n"


async def _pump_events(
    use_case: StreamEventsUseCase, task_id: str, queue: asyncio.Queue[Any]
) -> None:
    try:
        async for event in use_case.stream(task_id):
            await queue.put(event)
    except Exception as exc:  # surfaced to the generator, which ends the stream
        logger.warning("sse_stream_failed task_id=%s error_type=%s", task_id, type(exc).__name__)
        await queue.put(exc)
    finally:
        await queue.put(None)


async def _sse_generator(use_case: StreamEventsUseCase, task_id: str) -> AsyncIterator[str]:
    queue: asyncio.Queue[Any] = asyncio.Queue()
    pump_task = asyncio.create_task(_pump_events(use_case, task_id, queue))
    try:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=SSE_HEARTBEAT_SECONDS)
            except TimeoutError:
                yield ": heartbeat\n\n"
                continue
            if item is None:
                break
            if isinstance(item, BaseException):
                break
            yield _format_sse(item)
    finally:
        pump_task.cancel()
        with suppress(asyncio.CancelledError):
            await pump_task


@router.post(
    "",
    response_model=SubmitResearchResponse,
    status_code=202,
    responses={
        202: {"description": "Accepted — task queued (idempotent by topic hash)."},
        422: {"description": "Validation failed (uniform error envelope)."},
        500: {"description": "Internal error (uniform error envelope)."},
    },
)
async def submit_research(
    payload: SubmitResearchRequest,
    use_case: Annotated[SubmitResearchUseCase, Depends(get_submit_research_use_case)],
) -> SubmitResearchResponse:
    """Submit a research topic -> 202 {task_id} (idempotent per topic hash)."""
    task = await use_case.execute(payload.topic)
    return SubmitResearchResponse(task_id=task.id)  # type: ignore[arg-type]


@router.get(
    "/{task_id}",
    response_model=ResearchTaskResponse,
    responses={404: {"description": "Task not found (uniform error envelope)."}},
)
async def get_research_task(
    task_id: str,
    task_store: Annotated[TaskStorePort, Depends(get_task_store)],
) -> ResearchTaskResponse:
    """Poll one task's stored state (404 via envelope when unknown)."""
    task: ResearchTask | None = await task_store.get(task_id)
    if task is None:
        raise _task_not_found(task_id)
    return ResearchTaskResponse(**task.to_dict())  # type: ignore[arg-type]


@router.get(
    "/{task_id}/events",
    responses={
        200: {"description": "Server-Sent Events stream of agent lifecycle events."},
        404: {"description": "Task not found (uniform error envelope)."},
    },
)
async def stream_research_events(
    task_id: str,
    task_store: Annotated[TaskStorePort, Depends(get_task_store)],
    use_case: Annotated[StreamEventsUseCase, Depends(get_stream_events_use_case)],
) -> StreamingResponse:
    """SSE stream of agent events for one task (404 when unknown)."""
    task: ResearchTask | None = await task_store.get(task_id)
    if task is None:
        raise _task_not_found(task_id)
    return StreamingResponse(
        _sse_generator(use_case, task_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
