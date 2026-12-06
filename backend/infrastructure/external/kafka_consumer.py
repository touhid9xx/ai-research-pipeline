"""Kafka event consumer adapter — BACKEND-B3.

Wraps confluent-kafka AIOConsumer: batches are fetched with ``consume``,
payloads deserialized with the producer's JSON codec, poison messages are
skipped (logged, counted by absence), and ``stream_events`` filters by
task_id for the SSE endpoint (wired in B4). Subscription happens lazily on
first fetch so constructing the consumer never touches the network.

The consumer is constructed by composition (SPE) and injected; tests use a
stub with the same async surface (``consume``/``list_topics``/``close``).
"""

import asyncio
from collections.abc import AsyncIterator, Mapping

from confluent_kafka.aio import AIOConsumer

from backend.core.logging import get_logger
from backend.infrastructure.external.kafka_producer import deserialize_event

logger = get_logger("kafka_consumer")

DEFAULT_TOPIC = "rp.agent.events"


class KafkaEventConsumer:
    """Filtered event stream over AIOConsumer."""

    def __init__(self, consumer: AIOConsumer, *, topic: str = DEFAULT_TOPIC) -> None:
        self._consumer = consumer
        self._topic = topic
        self._subscribed = False

    async def ping(self) -> bool:
        try:
            await self._consumer.list_topics(timeout=2.0)
            return True
        except Exception:
            logger.warning("kafka_consumer_ping_failed")
            return False

    async def _ensure_subscribed(self) -> None:
        if not self._subscribed:
            result = self._consumer.subscribe([self._topic])
            if asyncio.iscoroutine(result):
                await result
            self._subscribed = True

    @staticmethod
    def parse_message(message: object) -> dict[str, object] | None:
        """Deserialize one broker message; None for poison/empty payloads.

        Real confluent-kafka messages expose ``value()`` as a *method*;
        test doubles use a plain attribute. Support attribute, callable,
        and mapping shapes.
        """
        if isinstance(message, Mapping):
            raw: object = message.get("value")
        else:
            raw = getattr(message, "value", None)
        if callable(raw):
            raw = raw()
        if raw is None:
            return None
        try:
            return deserialize_event(raw)  # type: ignore[arg-type]
        except (ValueError, UnicodeDecodeError, TypeError):
            logger.warning("kafka_consumer_poison_message_skipped")
            return None

    async def fetch_batch(self, *, timeout_seconds: float = 1.0) -> list[dict[str, object]]:
        """Fetch one batch of deserialized events (poison filtered out)."""
        await self._ensure_subscribed()
        messages = await self._consumer.consume(10, timeout=timeout_seconds)
        events: list[dict[str, object]] = []
        for message in messages:
            event = self.parse_message(message)
            if event is not None:
                events.append(event)
        return events

    async def stream_events(
        self,
        *,
        task_id: str | None = None,
        max_batches: int | None = None,
    ) -> AsyncIterator[dict[str, object]]:
        """Yield events (optionally only ``task_id``'s) batch by batch.

        ``max_batches`` bounds the stream for tests; production SSE (B4)
        leaves it unbounded and stops when the client disconnects.
        """
        batches = 0
        while max_batches is None or batches < max_batches:
            batch = await self.fetch_batch()
            batches += 1
            for event in batch:
                if task_id is None or event.get("task_id") == task_id:
                    yield event

    async def aclose(self) -> None:
        try:
            await asyncio.wait_for(self._consumer.close(), timeout=5.0)
        except Exception:
            logger.warning("kafka_consumer_close_failed_or_timed_out")
