"""Liveness and readiness endpoints (rule 14).

``/healthz`` is a pure liveness probe (no dependencies).
``/readyz`` pings every port on the container with a timeout and returns
503 when any dependency is unreachable. Both live at the root (not under
/api/v1) so Docker/Kubernetes probes and the Prometheus/Grafana stack keep
working across API versions.
"""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.interfaces.deps import (
    get_agent_runtime,
    get_cache,
    get_event_bus,
    get_task_queue,
    get_task_store,
)
from backend.interfaces.schemas.health import HealthResponse, ReadyResponse

router = APIRouter(tags=["health"])

_PING_TIMEOUT_SECONDS = 2.0


async def _ping(port: object) -> bool:
    ping = getattr(port, "ping", None)
    if ping is None:
        return False
    try:
        return bool(await asyncio.wait_for(ping(), timeout=_PING_TIMEOUT_SECONDS))
    except Exception:
        return False


@router.get("/healthz", response_model=HealthResponse)
@router.get("/health", response_model=HealthResponse, include_in_schema=False)
async def healthz() -> HealthResponse:
    """Liveness: the process is up.

    ``/health`` is a hidden alias of ``/healthz`` for generic probes and
    platforms that hardcode that path (canonical route stays /healthz).
    """
    return HealthResponse(status="ok")


@router.get("/readyz", response_model=ReadyResponse)
async def readyz(
    cache: Annotated[CachePort, Depends(get_cache)],
    task_store: Annotated[TaskStorePort, Depends(get_task_store)],
    task_queue: Annotated[TaskQueuePort, Depends(get_task_queue)],
    event_bus: Annotated[EventBusPort, Depends(get_event_bus)],
    agent_runtime: Annotated[AgentRuntimePort, Depends(get_agent_runtime)],
) -> JSONResponse:
    """Readiness: every port reachable, else 503 with a per-check map."""
    checks = {
        "cache": await _ping(cache),
        "task_store": await _ping(task_store),
        "task_queue": await _ping(task_queue),
        "event_bus": await _ping(event_bus),
        "agent_runtime": await _ping(agent_runtime),
    }
    ready = all(checks.values())
    body = ReadyResponse(status="ready" if ready else "not_ready", checks=checks)
    return JSONResponse(status_code=200 if ready else 503, content=body.model_dump())
