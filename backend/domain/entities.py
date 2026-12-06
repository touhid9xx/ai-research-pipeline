"""Domain entities (BACKEND-B2) — pure Python dataclasses, zero I/O.

ResearchTask   one submitted research topic and its lifecycle state
AgentEvent     one lifecycle event emitted by an agent for a task
ReportSection  one structured section of a synthesized report

Serialization (to_dict/from_dict) is plain dicts so infrastructure adapters
can persist entities as JSON without the domain knowing about JSON/Redis.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

from backend.domain.exceptions import ValidationError
from backend.domain.value_objects import (
    AgentRole,
    EventType,
    ReportSchema,
    TaskStatus,
    TopicHash,
    make_topic_snippet,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _require_str(data: Mapping[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"field {key!r} must be a non-empty string")
    return value


def _require_datetime(data: Mapping[str, object], key: str) -> datetime:
    raw = _require_str(data, key)
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        raise ValidationError(f"field {key!r} must be an ISO-8601 datetime") from None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


@dataclass
class ResearchTask:
    """A research topic under execution (domain model, final)."""

    id: str
    topic_hash: TopicHash
    topic_snippet: str
    status: TaskStatus
    report_schema: ReportSchema | None
    model_version: str
    created_at: datetime

    @classmethod
    def create(
        cls,
        topic: str,
        model_version: str,
        *,
        task_id: str | None = None,
        created_at: datetime | None = None,
    ) -> "ResearchTask":
        """Create a pending task from a raw topic (hashed + snippet only)."""
        if not model_version.strip():
            raise ValidationError("model_version must not be empty")
        return cls(
            id=task_id or str(uuid.uuid4()),
            topic_hash=TopicHash.create(topic),
            topic_snippet=make_topic_snippet(topic),
            status=TaskStatus.PENDING,
            report_schema=None,
            model_version=model_version,
            created_at=created_at or _utcnow(),
        )

    def mark_running(self) -> None:
        """pending -> running. Any other source state is a domain error."""
        if self.status is not TaskStatus.PENDING:
            raise ValidationError(f"cannot start a task in status {self.status.value!r}")
        self.status = TaskStatus.RUNNING

    def mark_completed(self, report_schema: ReportSchema) -> None:
        """running -> completed, attaching the report schema produced."""
        if self.status is not TaskStatus.RUNNING:
            raise ValidationError(f"cannot complete a task in status {self.status.value!r}")
        self.report_schema = report_schema
        self.status = TaskStatus.COMPLETED

    def mark_failed(self) -> None:
        """pending|running -> failed. Completed tasks are final."""
        if self.status is TaskStatus.COMPLETED:
            raise ValidationError("cannot fail a completed task")
        self.status = TaskStatus.FAILED

    @property
    def is_terminal(self) -> bool:
        return self.status in (TaskStatus.COMPLETED, TaskStatus.FAILED)

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "topic_hash": self.topic_hash.value,
            "topic_snippet": self.topic_snippet,
            "status": self.status.value,
            "report_schema": self.report_schema.to_dict() if self.report_schema else None,
            "model_version": self.model_version,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "ResearchTask":
        raw_schema = data.get("report_schema")
        report_schema: ReportSchema | None = None
        if raw_schema is not None:
            if not isinstance(raw_schema, Mapping):
                raise ValidationError("field 'report_schema' must be an object or null")
            report_schema = ReportSchema.from_dict(cast(Mapping[str, object], raw_schema))
        return cls(
            id=_require_str(data, "id"),
            topic_hash=TopicHash(_require_str(data, "topic_hash")),
            topic_snippet=_require_str(data, "topic_snippet"),
            status=TaskStatus.from_str(data.get("status")),
            report_schema=report_schema,
            model_version=_require_str(data, "model_version"),
            created_at=_require_datetime(data, "created_at"),
        )


@dataclass
class AgentEvent:
    """One agent lifecycle event for a task (streamed via Kafka/SSE)."""

    id: str
    task_id: str
    agent_role: AgentRole
    event_type: EventType
    payload: dict[str, object] = field(default_factory=dict)
    emitted_at: datetime = field(default_factory=_utcnow)

    def __post_init__(self) -> None:
        # Defensive copy: callers must not mutate our payload afterwards.
        self.payload = dict(self.payload)

    @classmethod
    def create(
        cls,
        task_id: str,
        agent_role: AgentRole,
        event_type: EventType,
        payload: Mapping[str, object] | None = None,
        *,
        event_id: str | None = None,
        emitted_at: datetime | None = None,
    ) -> "AgentEvent":
        if not task_id.strip():
            raise ValidationError("task_id must not be empty")
        return cls(
            id=event_id or str(uuid.uuid4()),
            task_id=task_id,
            agent_role=agent_role,
            event_type=event_type,
            payload=dict(payload) if payload else {},
            emitted_at=emitted_at or _utcnow(),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "task_id": self.task_id,
            "agent_role": self.agent_role.value,
            "event_type": self.event_type.value,
            "payload": dict(self.payload),
            "emitted_at": self.emitted_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "AgentEvent":
        raw_payload = data.get("payload")
        if raw_payload is None:
            payload: dict[str, object] = {}
        elif isinstance(raw_payload, Mapping):
            payload = dict(cast(Mapping[str, object], raw_payload))
        else:
            raise ValidationError("field 'payload' must be an object")
        return cls(
            id=_require_str(data, "id"),
            task_id=_require_str(data, "task_id"),
            agent_role=AgentRole.from_str(data.get("agent_role")),
            event_type=EventType.from_str(data.get("event_type")),
            payload=payload,
            emitted_at=_require_datetime(data, "emitted_at"),
        )


@dataclass(frozen=True)
class ReportSection:
    """One structured report section (no unstructured text to the UI)."""

    heading: str
    body: str
    citations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.heading.strip():
            raise ValidationError("report section heading must not be empty")

    def to_dict(self) -> dict[str, object]:
        return {"heading": self.heading, "body": self.body, "citations": list(self.citations)}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "ReportSection":
        citations = data.get("citations")
        if citations is None:
            citation_tuple: tuple[str, ...] = ()
        elif isinstance(citations, list) and all(isinstance(c, str) for c in citations):
            citation_tuple = tuple(cast(list[str], citations))
        else:
            raise ValidationError("field 'citations' must be a list of strings")
        return cls(
            heading=_require_str(data, "heading"),
            body=_require_str(data, "body"),
            citations=citation_tuple,
        )
