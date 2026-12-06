"""Use case: stream_events — task-filtered AgentEvent stream for SSE.

Pulls raw event mappings from the EventStreamPort (Kafka consumer),
validates each into a domain AgentEvent, and silently skips malformed
payloads (poison on the bus must never break a client's stream). The
interfaces layer formats entities as SSE frames and owns heartbeats /
disconnect handling.
"""

import logging
from collections.abc import AsyncIterator

from backend.application.ports import EventStreamPort
from backend.domain.entities import AgentEvent
from backend.domain.exceptions import ValidationError

logger = logging.getLogger(__name__)


class StreamEventsUseCase:
    """Validate the Kafka event stream into domain AgentEvents."""

    def __init__(self, event_stream: EventStreamPort) -> None:
        self._event_stream = event_stream

    async def stream(self, task_id: str) -> AsyncIterator[AgentEvent]:
        """Yield validated AgentEvents for ``task_id`` in arrival order.

        The underlying per-connection consumer is closed in a finally
        block (stream end, generator close, or client disconnect), so
        consumers never leak across SSE connections.
        """
        try:
            async for raw_event in self._event_stream.stream_events(task_id=task_id):
                try:
                    yield AgentEvent.from_dict(raw_event)
                except (ValidationError, TypeError, ValueError) as exc:
                    logger.warning(
                        "stream_events_skipped_malformed task_id=%s error_type=%s",
                        task_id,
                        type(exc).__name__,
                    )
                    continue
        finally:
            await self._event_stream.aclose()
