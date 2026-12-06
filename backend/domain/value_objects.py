"""Domain value objects (BACKEND-B2) — pure Python, no I/O.

TopicHash     SHA-256 of a research topic (raw topics are never persisted
              or logged; only this hash + a short snippet are).
AgentRole     search | extract | validate | synthesize
TaskStatus    pending | running | completed | failed
EventType     started | progress | tool_call | step_completed | completed | failed
ReportSchema  versioned structured-report shape (section names)
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import cast

from backend.domain.exceptions import ValidationError

MAX_TOPIC_LENGTH = 2000
TOPIC_SNIPPET_LENGTH = 140


def _parse_enum[T: StrEnum](cls: type[T], value: object, label: str) -> T:
    if not isinstance(value, str):
        raise ValidationError(f"{label} must be a string")
    try:
        return cls(value)
    except ValueError:
        allowed = ", ".join(member.value for member in cls)
        raise ValidationError(f"unknown {label}: {value!r} (expected one of: {allowed})") from None


@dataclass(frozen=True)
class TopicHash:
    """SHA-256 hex digest (64 chars) of a normalized topic string."""

    value: str

    def __post_init__(self) -> None:
        if len(self.value) != 64 or any(c not in "0123456789abcdef" for c in self.value):
            raise ValidationError("topic hash must be a 64-character SHA-256 hex digest")

    @classmethod
    def create(cls, topic: str) -> "TopicHash":
        """Hash a raw topic. Rejects empty/oversized topics (domain invariant)."""
        if not topic.strip():
            raise ValidationError("topic must not be empty")
        if len(topic) > MAX_TOPIC_LENGTH:
            raise ValidationError(f"topic must be at most {MAX_TOPIC_LENGTH} characters")
        digest = hashlib.sha256(topic.encode("utf-8")).hexdigest()
        return cls(digest)

    def short(self) -> str:
        """Short prefix safe for logs (never the raw topic)."""
        return self.value[:16]

    def __str__(self) -> str:
        return self.value


def make_topic_snippet(topic: str) -> str:
    """Whitespace-normalized, length-capped topic preview for display/logs."""
    snippet = " ".join(topic.split())
    if len(snippet) > TOPIC_SNIPPET_LENGTH:
        snippet = snippet[: TOPIC_SNIPPET_LENGTH - 1].rstrip() + "…"
    return snippet


class AgentRole(StrEnum):
    SEARCH = "search"
    EXTRACT = "extract"
    VALIDATE = "validate"
    SYNTHESIZE = "synthesize"

    @classmethod
    def from_str(cls, value: object) -> "AgentRole":
        return _parse_enum(cls, value, "agent role")


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

    @classmethod
    def from_str(cls, value: object) -> "TaskStatus":
        return _parse_enum(cls, value, "task status")


class EventType(StrEnum):
    STARTED = "started"
    PROGRESS = "progress"
    TOOL_CALL = "tool_call"
    STEP_COMPLETED = "step_completed"
    COMPLETED = "completed"
    FAILED = "failed"

    @classmethod
    def from_str(cls, value: object) -> "EventType":
        return _parse_enum(cls, value, "event type")


DEFAULT_REPORT_SECTIONS: tuple[str, ...] = ("summary", "findings", "citations", "conclusion")


@dataclass(frozen=True)
class ReportSchema:
    """Versioned shape of a structured research report (rule 29)."""

    version: str = "1.0"
    sections: tuple[str, ...] = field(default=DEFAULT_REPORT_SECTIONS)

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValidationError("report schema version must not be empty")
        if not self.sections:
            raise ValidationError("report schema must declare at least one section")
        if len(set(self.sections)) != len(self.sections):
            raise ValidationError("report schema sections must be unique")

    def to_dict(self) -> dict[str, object]:
        return {"version": self.version, "sections": list(self.sections)}

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "ReportSchema":
        version = data.get("version")
        sections = data.get("sections")
        if not isinstance(version, str):
            raise ValidationError("report schema version must be a string")
        if not isinstance(sections, list) or not all(isinstance(s, str) for s in sections):
            raise ValidationError("report schema sections must be a list of strings")
        return cls(version=version, sections=tuple(cast(list[str], sections)))
