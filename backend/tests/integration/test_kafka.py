"""Integration tests: Kafka producer/consumer adapters with stub clients.

No broker needed: serialization round-trips, retry/backoff/DLQ policy, and
consumer task filtering are exercised against in-memory stub clients with
the same async surface as confluent_kafka.aio.
"""

import pytest
from prometheus_client import REGISTRY

from backend.core.logging import reset_request_id, set_request_id
from backend.domain.exceptions import EventStreamError
from backend.infrastructure.external.kafka_consumer import KafkaEventConsumer
from backend.infrastructure.external.kafka_producer import (
    KafkaEventBus,
    deserialize_event,
    serialize_event,
)

EVENT: dict[str, object] = {
    "id": "evt-1",
    "task_id": "task-1",
    "agent_role": "search",
    "event_type": "started",
    "payload": {"model_version": "stub-0.1.0"},
}


class StubProducer:
    """Sync Producer double: records produce calls, fails N times first,
    invokes the delivery callback on success (sync Producer surface)."""

    def __init__(self, *, fail_times: int = 0) -> None:
        self.calls: list[tuple[str, bytes, list[tuple[str, bytes]]]] = []
        self._fail_times = fail_times
        self.flushed = False

    def produce(
        self,
        topic: str,
        value: bytes | None = None,
        headers: list[tuple[str, bytes]] | None = None,
        callback: object = None,
    ) -> None:
        self.calls.append((topic, value or b"", headers or []))
        if self._fail_times > 0:
            self._fail_times -= 1
            raise RuntimeError("broker unavailable")
        if callable(callback):
            callback(None, StubMessage(value or b""))

    def poll(self, timeout: float = 0.0) -> int:
        return 0

    def list_topics(self, timeout: float | None = None) -> object:
        return object()

    def flush(self, timeout: float = -1) -> int:
        self.flushed = True
        return 0


class StubMessage:
    def __init__(self, value: bytes) -> None:
        self.value = value


class StubConsumer:
    """AIOConsumer double: serves queued batches from consume()."""

    def __init__(self, batches: list[list[StubMessage]]) -> None:
        self._batches = list(batches)
        self.subscribed_to: list[str] | None = None
        self.closed = False

    async def subscribe(self, topics: list[str]) -> None:
        self.subscribed_to = topics

    async def consume(self, num_messages: int, timeout: float | None = None) -> list[StubMessage]:
        return self._batches.pop(0) if self._batches else []

    async def list_topics(self, timeout: float | None = None) -> object:
        return object()

    async def close(self) -> None:
        self.closed = True


def _bus(producer: StubProducer, **kwargs: object) -> KafkaEventBus:
    return KafkaEventBus(
        producer,  # type: ignore[arg-type]
        topic="rp.agent.events",
        dlq_topic="rp.agent.events.dlq",
        max_retries=2,
        backoff_base_seconds=0.0,
        **kwargs,  # type: ignore[arg-type]
    )


def test_kafka_producer_serializes_json_schema_roundtrip() -> None:
    payload = serialize_event(EVENT)
    assert deserialize_event(payload) == EVENT
    # Stable bytes regardless of mapping insertion order.
    reordered = dict(reversed(list(EVENT.items())))
    assert serialize_event(reordered) == payload


def test_deserialize_event_rejects_non_objects() -> None:
    with pytest.raises(ValueError):
        deserialize_event(b"[1, 2, 3]")
    with pytest.raises(ValueError):
        deserialize_event(b"not json")


async def test_kafka_publish_success_records_headers_and_metric() -> None:
    producer = StubProducer()
    token = set_request_id("req-kafka-1")
    try:
        before = REGISTRY.get_sample_value("kafka_events_emitted_total", {"event_type": "started"})
        await _bus(producer).publish(EVENT)
    finally:
        reset_request_id(token)
    assert len(producer.calls) == 1
    topic, value, headers = producer.calls[0]
    assert topic == "rp.agent.events"
    assert deserialize_event(value) == EVENT
    header_map = dict(headers)
    assert header_map["event_type"] == b"started"
    assert header_map["task_id"] == b"task-1"
    assert header_map["request_id"] == b"req-kafka-1"
    after = REGISTRY.get_sample_value("kafka_events_emitted_total", {"event_type": "started"})
    assert after == (before or 0.0) + 1.0


async def test_kafka_publish_retries_with_backoff_then_succeeds() -> None:
    producer = StubProducer(fail_times=2)
    await _bus(producer).publish(EVENT)
    assert [c[0] for c in producer.calls] == ["rp.agent.events"] * 3


async def test_kafka_publish_exhausts_retries_to_dlq_then_raises() -> None:
    # Producer that fails main-topic calls but accepts the DLQ call.
    class DlqFriendlyProducer(StubProducer):
        def produce(  # type: ignore[override]
            self,
            topic: str,
            value: bytes | None = None,
            headers: object = None,
            callback: object = None,
        ) -> None:
            self.calls.append((topic, value or b"", headers or []))  # type: ignore[arg-type]
            if topic != "rp.agent.events.dlq":
                raise RuntimeError("broker unavailable")
            if callable(callback):
                callback(None, StubMessage(value or b""))

    dlq_producer = DlqFriendlyProducer()
    with pytest.raises(EventStreamError):
        await _bus(dlq_producer).publish(EVENT)
    topics = [c[0] for c in dlq_producer.calls]
    assert topics == ["rp.agent.events"] * 3 + ["rp.agent.events.dlq"]
    dlq_headers = dict(dlq_producer.calls[-1][2])
    assert dlq_headers["x-dlq-reason"] == b"retries_exhausted"


async def test_kafka_publish_raises_when_dlq_also_fails() -> None:
    producer = StubProducer(fail_times=99)
    with pytest.raises(EventStreamError):
        await _bus(producer).publish(EVENT)
    assert [c[0] for c in producer.calls] == ["rp.agent.events"] * 3 + ["rp.agent.events.dlq"]


async def test_kafka_consumer_parse_and_filter_by_task() -> None:
    other = {**EVENT, "id": "evt-2", "task_id": "task-2"}
    target = {**EVENT, "id": "evt-3", "event_type": "step_completed"}
    consumer_stub = StubConsumer(
        [
            [StubMessage(serialize_event(other)), StubMessage(b"poison")],
            [StubMessage(serialize_event(target))],
        ]
    )
    consumer = KafkaEventConsumer(consumer_stub, topic="rp.agent.events")  # type: ignore[arg-type]
    assert await consumer.ping() is True
    events = [event async for event in consumer.stream_events(task_id="task-1", max_batches=2)]
    assert events == [target]
    assert consumer_stub.subscribed_to == ["rp.agent.events"]


async def test_kafka_consumer_parse_message_poison_returns_none() -> None:
    assert KafkaEventConsumer.parse_message(StubMessage(b"not json")) is None
    assert KafkaEventConsumer.parse_message(object()) is None
    assert KafkaEventConsumer.parse_message(StubMessage(serialize_event(EVENT))) == EVENT


def test_kafka_consumer_parse_message_supports_value_method() -> None:
    # Real confluent-kafka messages expose value() as a method, not bytes.
    class MethodMessage:
        def value(self) -> bytes:
            return serialize_event(EVENT)

    assert KafkaEventConsumer.parse_message(MethodMessage()) == EVENT
    assert KafkaEventConsumer.parse_message({"value": serialize_event(EVENT)}) == EVENT


async def test_kafka_adapters_ping_false_on_errors() -> None:
    class BrokenProducer(StubProducer):
        def list_topics(self, topic: object = None, timeout: float | None = None) -> object:
            raise RuntimeError("broker down")

    assert await _bus(BrokenProducer()).ping() is False

    class BrokenConsumer(StubConsumer):
        async def list_topics(self, timeout: float | None = None) -> object:
            raise RuntimeError("broker down")

    consumer = KafkaEventConsumer(BrokenConsumer([]), topic="rp.agent.events")  # type: ignore[arg-type]
    assert await consumer.ping() is False


async def test_kafka_adapters_aclose() -> None:
    producer = StubProducer()
    await _bus(producer).aclose()
    assert producer.flushed is True
    consumer_stub = StubConsumer([])
    await KafkaEventConsumer(consumer_stub, topic="t").aclose()  # type: ignore[arg-type]
    assert consumer_stub.closed is True
