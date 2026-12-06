"""Research request/response schemas (BACKEND-B4, Pydantic v2).

Field names mirror ResearchTask.to_dict() so route conversion is a direct
model dump; the frontend zod schemas in lib/api/schemas.ts mirror these.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.domain.value_objects import MAX_TOPIC_LENGTH


class SubmitResearchRequest(BaseModel):
    """POST /api/v1/research body. Topic is stripped; whitespace-only and
    oversized topics fail validation here (422 envelope), mirroring the
    domain TopicHash invariant (rule 17)."""

    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=1, max_length=MAX_TOPIC_LENGTH)

    @field_validator("topic", mode="before")
    @classmethod
    def _strip_topic(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class SubmitResearchResponse(BaseModel):
    """202 response: the created (or deduplicated) task's id."""

    task_id: UUID


class ResearchTaskResponse(BaseModel):
    """GET /api/v1/research/{task_id} response (task store projection)."""

    id: str
    topic_hash: str
    topic_snippet: str
    status: str
    report_schema: dict[str, Any] | None
    model_version: str
    created_at: datetime
