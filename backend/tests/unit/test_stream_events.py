"""Unit tests: stream_events use case with a fake event-stream port."""

from collections.abc import AsyncIterator, Mapping

from backend.application.use_cases.stream_events import StreamEventsUseCase
from backend.domain.entities import AgentEvent
from backend.domain.value_objects import AgentRole, EventType


class FakeEventStream:
    """EventStreamPort fake: yields a preset sequence, records the filter."""

    def __init__(self, events: list[Mapping[str, object]]) -> None:
        self.events = events
        self.requested_task_id: str | None = None
        self.closed = False

    async def stream_events(
        self, *, task_id: str | None = None
    ) -> AsyncIterator[Mapping[str, object]]:
        self.requested_task_id = task_id
        for event in self.events:
            yield event

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self.closed = True


def _event(task_id: str, event_type: EventType) -> dict[str, object]:
    return AgentEvent.create(task_id, AgentRole.SEARCH, event_type).to_dict()


async def test_stream_events_yields_validated_agent_events() -> None:
    raw = [_event("t-1", EventType.STARTED), _event("t-1", EventType.STEP_COMPLETED)]
    port = FakeEventStream(raw)
    use_case = StreamEventsUseCase(port)  # type: ignore[arg-type]

    events = [event async for event in use_case.stream("t-1")]

    assert [e.event_type for e in events] == [EventType.STARTED, EventType.STEP_COMPLETED]
    assert all(isinstance(e, AgentEvent) for e in events)
    assert port.requested_task_id == "t-1"
    # Per-connection consumer is closed when the stream ends.
    assert port.closed is True


async def test_stream_events_skips_malformed_payloads() -> None:
    raw: list[Mapping[str, object]] = [
        _event("t-1", EventType.STARTED),
        {"not": "an agent event"},
        {"id": 42},
        _event("t-1", EventType.COMPLETED),
    ]
    use_case = StreamEventsUseCase(FakeEventStream(raw))  # type: ignore[arg-type]

    events = [event async for event in use_case.stream("t-1")]

    assert [e.event_type for e in events] == [EventType.STARTED, EventType.COMPLETED]
