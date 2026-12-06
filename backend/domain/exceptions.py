"""Domain exception hierarchy (rule 8).

Created in B1 (ahead of the B2 schedule) because interfaces/errors.py must
map these to HTTP from the first stage. Mapped to HTTP in interfaces/errors.py;
the domain itself knows nothing about HTTP status codes.
"""


class DomainError(Exception):
    """Base class for all domain errors. Carries a stable machine code."""

    code: str = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ValidationError(DomainError):
    """Raised when caller-supplied input violates a domain rule."""

    code = "validation_error"


class AgentExecutionError(DomainError):
    """Raised when an agent step fails terminally."""

    code = "agent_execution_error"


class TaskNotFoundError(DomainError):
    """Raised when a research task id does not exist."""

    code = "task_not_found"


class EventStreamError(DomainError):
    """Raised when the agent event stream cannot be produced."""

    code = "event_stream_error"
