"""Structured JSON logging (rule 12-13).

Every record carries: timestamp, level, service, request_id, task_id.
The request_id/task_id values travel via contextvars so any logger in the
call stack picks them up without manual plumbing.

Privacy: raw research topics are NEVER logged. Use ``fingerprint_topic``
(hash + length only) wherever a topic must be referenced in a log line.
"""

import hashlib
import logging
import sys
from contextvars import ContextVar, Token
from typing import Any

from pythonjsonlogger.json import JsonFormatter

from backend.core.config import Settings

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
_task_id_ctx: ContextVar[str | None] = ContextVar("task_id", default=None)

_LOG_FORMAT = "%(timestamp)s %(level)s %(service)s %(request_id)s %(task_id)s %(message)s"


class ContextJsonFormatter(JsonFormatter):
    """JSON formatter that injects service/request_id/task_id context."""

    def add_fields(
        self,
        log_record: dict[str, Any],
        record: logging.LogRecord,
        message_dict: dict[str, Any],
    ) -> None:
        super().add_fields(log_record, record, message_dict)
        log_record["timestamp"] = self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%S%z")
        log_record["level"] = record.levelname
        log_record["service"] = "ai-research-pipeline"
        log_record["request_id"] = _request_id_ctx.get()
        log_record["task_id"] = _task_id_ctx.get()
        if message_dict:
            log_record.update(message_dict)


def configure_logging(settings: Settings) -> None:
    """Configure the root ``backend`` logger with JSON-to-stdout output."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(ContextJsonFormatter(_LOG_FORMAT))
    root = logging.getLogger("backend")
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(settings.log_level)
    root.propagate = False


def get_logger(name: str) -> logging.Logger:
    """Return a namespaced child of the ``backend`` logger."""
    return logging.getLogger(f"backend.{name}")


def set_request_id(request_id: str | None) -> Token[str | None]:
    """Bind a request_id to the current context; reset with the token."""
    return _request_id_ctx.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request_id context value."""
    _request_id_ctx.reset(token)


def current_request_id() -> str | None:
    """Return the request_id bound to the current context, if any."""
    return _request_id_ctx.get()


def current_task_id() -> str | None:
    """Return the task_id bound to the current context, if any."""
    return _task_id_ctx.get()


def set_task_id(task_id: str | None) -> Token[str | None]:
    """Bind a task_id to the current context; reset with the token."""
    return _task_id_ctx.set(task_id)


def reset_task_id(token: Token[str | None]) -> None:
    """Restore the previous task_id context value."""
    _task_id_ctx.reset(token)


def fingerprint_topic(topic: str) -> tuple[str, int]:
    """Return (short SHA-256 hash, length) for a topic — safe to log."""
    return hashlib.sha256(topic.encode("utf-8")).hexdigest()[:16], len(topic)
