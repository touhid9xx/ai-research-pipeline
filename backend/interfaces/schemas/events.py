"""Agent event schemas (BACKEND-B4).

SSE frames are formatted from AgentEvent.to_dict() in the route; this
response model documents the event payload shape in OpenAPI and is the
contract the frontend zod event schema mirrors (F5).
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AgentEventResponse(BaseModel):
    """One agent lifecycle event (mirrors domain AgentEvent.to_dict())."""

    id: str
    task_id: str
    agent_role: str
    event_type: str
    payload: dict[str, Any]
    emitted_at: datetime
