"""Uniform error envelope + exception handlers (rules 6, 8).

Every error response looks like::

    { "error": { "code": "...", "message": "...", "request_id": "..." } }

Stack traces are never leaked. Domain exceptions are mapped here — the only
place that knows both the domain hierarchy and HTTP status codes.
"""

from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.core.logging import get_logger
from backend.domain.exceptions import (
    AgentExecutionError,
    DomainError,
    EventStreamError,
    TaskNotFoundError,
    ValidationError,
)

logger = get_logger("errors")

_HTTP_CODE_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    404: "not_found",
    422: "validation_error",
    429: "rate_limited",
    500: "internal_error",
}


def _request_id(request: Request) -> str:
    request_id: str | None = getattr(request.state, "request_id", None)
    return request_id or request.headers.get("x-request-id") or "unknown"


def _envelope(request: Request, status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "request_id": _request_id(request)}},
    )


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map a domain ValidationError to 422."""
    domain_exc = cast(DomainError, exc)
    return _envelope(request, 422, domain_exc.code, domain_exc.message)


async def task_not_found_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map TaskNotFoundError to 404."""
    domain_exc = cast(TaskNotFoundError, exc)
    return _envelope(request, 404, domain_exc.code, domain_exc.message)


async def agent_execution_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map AgentExecutionError to 502 (upstream agent failure)."""
    domain_exc = cast(AgentExecutionError, exc)
    logger.error("agent_execution_error: %s", domain_exc.message)
    return _envelope(request, 502, domain_exc.code, domain_exc.message)


async def event_stream_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map EventStreamError to 502 (event backbone failure)."""
    domain_exc = cast(EventStreamError, exc)
    logger.error("event_stream_error: %s", domain_exc.message)
    return _envelope(request, 502, domain_exc.code, domain_exc.message)


async def validation_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map FastAPI/Pydantic request validation failures to 422."""
    return _envelope(request, 422, "validation_error", "Request validation failed")


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map framework HTTPException to the envelope with its status."""
    http_exc = cast(StarletteHTTPException, exc)
    code = _HTTP_CODE_BY_STATUS.get(http_exc.status_code, "http_error")
    return _envelope(request, http_exc.status_code, code, str(http_exc.detail))


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Map anything unexpected to a leak-free 500."""
    logger.exception("unhandled_error")
    return _envelope(request, 500, "internal_error", "Internal server error")


def register_exception_handlers(app: FastAPI) -> None:
    """Register all exception handlers on the app (called by the factory)."""
    app.add_exception_handler(ValidationError, domain_error_handler)
    app.add_exception_handler(TaskNotFoundError, task_not_found_handler)
    app.add_exception_handler(AgentExecutionError, agent_execution_handler)
    app.add_exception_handler(EventStreamError, event_stream_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
