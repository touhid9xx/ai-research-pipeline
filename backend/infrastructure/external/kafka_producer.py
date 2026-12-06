"""Kafka event producer adapter (EventBusPort) — BACKEND-B3, fixed in B5.

Serialization is plain JSON with sorted keys (stable bytes for a given
event; ``default=str`` keeps odd payload values encodable). Publication
retries with exponential backoff; after retries are exhausted the payload
goes to the DLQ topic with an ``x-dlq-reason`` header, then
EventStreamError is raised (rule 9). Every successful publish increments
``kafka_events_emitted_total`` and carries event_type/task_id/request_id
headers (request_id from the logging context, rule 13).

Why the synchronous Producer? confluent-kafka's AIOProducer batches
messages and explicitly rejects headers in batch mode
(``NotImplementedError: Headers are not supported in AIOProducer batch
mode`` — found live in B5). Headers are required here (rule 13), so this
adapter uses sync ``Producer.produce`` with a delivery callback,
offloaded with ``asyncio.to_thread`` to keep the async port non-blocking.
The consumer side keeps async AIOConsumer (no such limitation).

The producer is constructed by composition (SPE) and injected; tests
inject a stub with the same sync surface.
"""

import asyncio
import json
import threading
import time
from collections.abc import Mapping
from typing import Any, cast

from confluent_kafka import Producer

from backend.core.logging import current_request_id, get_logger
from backend.core.metrics import record_kafka_event
from backend.domain.exceptions import EventStreamError

logger = get_logger("kafka_producer")

DEFAULT_TOPIC = "rp.agent.events"
DEFAULT_DLQ_TOPIC = "rp.agent.events.dlq"

_DELIVERY_TIMEOUT_SECONDS = 5.0


def serialize_event(event: Mapping[str, object]) -> bytes:
    """Serialize an event mapping to stable JSON bytes."""
    return json.dumps(dict(event), sort_keys=True, default=str).encode("utf-8")


def deserialize_event(payload: bytes | str) -> dict[str, object]:
    """Parse JSON bytes back into an event dict. Raises ValueError if the
    payload is not a JSON object (callers decide how to handle poison)."""
    text = payload.decode("utf-8") if isinstance(payload, bytes) else payload
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("kafka event payload must be a JSON object")
    return {str(k): v for k, v in data.items()}


class KafkaEventBus:
    """EventBusPort over confluent-kafka Producer (sync, via to_thread)."""

    def __init__(
        self,
        producer: Producer,
        *,
        topic: str = DEFAULT_TOPIC,
        dlq_topic: str = DEFAULT_DLQ_TOPIC,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.5,
    ) -> None:
        self._producer = producer
        self._topic = topic
        self._dlq_topic = dlq_topic
        self._max_retries = max_retries
        self._backoff_base_seconds = backoff_base_seconds

    def _produce_sync(self, topic: str, payload: bytes, headers: list[tuple[str, bytes]]) -> None:
        """Produce one message and wait for its delivery callback."""
        delivered = threading.Event()
        holder: dict[str, Any] = {}

        def on_delivery(err: Any, msg: Any) -> None:
            holder["error"] = err
            delivered.set()

        self._producer.produce(
            topic,
            value=payload,
            headers=cast("list[tuple[str, str | bytes | None]]", headers),
            callback=on_delivery,
        )
        deadline = time.monotonic() + _DELIVERY_TIMEOUT_SECONDS
        while not delivered.is_set():
            if time.monotonic() > deadline:
                raise TimeoutError(f"kafka delivery timed out for topic {topic}")
            self._producer.poll(0.1)
        error = holder.get("error")
        if error is not None:
            raise RuntimeError(str(error))

    async def ping(self) -> bool:
        try:
            await asyncio.to_thread(self._producer.list_topics, timeout=2.0)
            return True
        except Exception:
            logger.warning("kafka_producer_ping_failed")
            return False

    async def publish(self, event: Mapping[str, object]) -> None:
        event_type = str(event.get("event_type", "unknown"))
        payload = serialize_event(event)
        headers: list[tuple[str, bytes]] = [
            ("event_type", event_type.encode("utf-8")),
            ("task_id", str(event.get("task_id", "")).encode("utf-8")),
        ]
        request_id = current_request_id()
        if request_id:
            headers.append(("request_id", request_id.encode("utf-8")))

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                await asyncio.to_thread(self._produce_sync, self._topic, payload, headers)
                record_kafka_event(event_type)
                return
            except Exception as exc:  # librdkafka errors surface as KafkaException etc.
                last_error = exc
                if attempt < self._max_retries:
                    delay = self._backoff_base_seconds * (2**attempt)
                    logger.warning(
                        "kafka_publish_retry topic=%s event_type=%s attempt=%d delay=%.2f",
                        self._topic,
                        event_type,
                        attempt + 1,
                        delay,
                    )
                    await asyncio.sleep(delay)

        # Terminal failure: park the payload on the DLQ, then signal upward.
        try:
            await asyncio.to_thread(
                self._produce_sync,
                self._dlq_topic,
                payload,
                [*headers, ("x-dlq-reason", b"retries_exhausted")],
            )
            logger.error(
                "kafka_publish_dlq topic=%s dlq=%s event_type=%s",
                self._topic,
                self._dlq_topic,
                event_type,
            )
        except Exception:
            logger.error("kafka_publish_dlq_failed topic=%s event_type=%s", self._topic, event_type)

        raise EventStreamError(
            f"failed to publish event to {self._topic} after {self._max_retries + 1} attempts"
        ) from last_error

    async def aclose(self) -> None:
        try:
            await asyncio.wait_for(asyncio.to_thread(self._producer.flush, 5.0), timeout=6.0)
        except Exception:
            logger.warning("kafka_producer_flush_failed_or_timed_out")
