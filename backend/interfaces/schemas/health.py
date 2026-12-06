"""Response schemas for /healthz and /readyz (rule 4: response_model everywhere)."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness payload."""

    status: str


class ReadyResponse(BaseModel):
    """Readiness payload with a per-dependency check map."""

    status: str
    checks: dict[str, bool]
