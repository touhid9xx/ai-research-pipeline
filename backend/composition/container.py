"""Composition root — SPE rule 2.

``build_container`` is the ONLY place concrete adapters (and their clients)
are instantiated. B2 wired Redis cache/task store; B3 wires the Kafka
event bus/consumer and the LangChain agent runtime (stub model by
default; LLM_PROVIDER=ollama selects a local Ollama model). B5 wires
the Celery task queue (dispatch only; execution lives in
composition/worker.py) — inside this function only.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import cast

from celery import Celery
from confluent_kafka import Producer
from confluent_kafka.aio import AIOConsumer
from redis.asyncio import Redis

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    EventStreamPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.core.config import Settings
from backend.core.logging import get_logger
from backend.infrastructure.external.celery_queue import CeleryTaskQueue, build_celery_app
from backend.infrastructure.external.kafka_consumer import KafkaEventConsumer
from backend.infrastructure.external.kafka_producer import KafkaEventBus
from backend.infrastructure.external.langchain_runtime import (
    LangChainAgentRuntime,
    build_model,
)
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.redis_task_store import RedisTaskStore

_REDIS_SOCKET_TIMEOUT_SECONDS = 2.0


@dataclass
class Container:
    """Object graph handed to interfaces via app.state.container."""

    settings: Settings
    cache: CachePort
    task_store: TaskStorePort
    task_queue: TaskQueuePort
    event_bus: EventBusPort
    agent_runtime: AgentRuntimePort
    event_consumer: KafkaEventConsumer | None = None
    event_consumer_factory: Callable[[], EventStreamPort] | None = None
    celery_app: Celery | None = None

    async def aclose(self) -> None:
        """Dispose every adapter that supports it (flush/close on shutdown)."""
        for port in (
            self.cache,
            self.task_store,
            self.task_queue,
            self.event_bus,
            self.agent_runtime,
        ):
            aclose = getattr(port, "aclose", None)
            if aclose is not None:
                await aclose()
        if self.event_consumer is not None:
            await self.event_consumer.aclose()


def _redis_client(redis_url: str) -> Redis:
    """Create a lazy redis.asyncio client (connects on first command)."""
    return cast(
        Redis,
        Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=_REDIS_SOCKET_TIMEOUT_SECONDS,
            socket_timeout=_REDIS_SOCKET_TIMEOUT_SECONDS,
            health_check_interval=15,
        ),
    )


def build_container(settings: Settings) -> Container:
    """Build the full object graph. The single wiring point for the app."""
    # Route librdkafka's own logs through our JSON logger (backend.kafka)
    # instead of raw stderr FAIL spam.
    kafka_logger = get_logger("kafka")
    producer = Producer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "client.id": "rp-event-producer",
            "enable.idempotence": True,
            "message.timeout.ms": 5000,
            "socket.timeout.ms": 5000,
            "logger": kafka_logger,
        }
    )

    def make_event_consumer() -> KafkaEventConsumer:
        """Create a fresh per-connection SSE consumer (unique group).

        A shared singleton consumer wedges after a cancelled stream and
        a shared group loses replay for later clients; a unique group
        per connection replays from earliest, filtered by task_id.
        """
        consumer = AIOConsumer(
            {
                "bootstrap.servers": settings.kafka_bootstrap_servers,
                "client.id": "rp-event-consumer",
                "group.id": f"{settings.kafka_consumer_group_id}-{uuid.uuid4().hex}",
                "auto.offset.reset": "earliest",
                "session.timeout.ms": 10000,
                "socket.timeout.ms": 5000,
                "logger": kafka_logger,
            }
        )
        return KafkaEventConsumer(consumer, topic=settings.kafka_events_topic)

    celery_app = build_celery_app(settings)
    return Container(
        settings=settings,
        cache=RedisCache(_redis_client(settings.redis_url)),
        task_store=RedisTaskStore(_redis_client(settings.redis_url)),
        task_queue=CeleryTaskQueue(celery_app, queue_name=settings.celery_queue_name),
        event_bus=KafkaEventBus(
            producer,
            topic=settings.kafka_events_topic,
            dlq_topic=settings.kafka_events_dlq_topic,
        ),
        agent_runtime=LangChainAgentRuntime(
            build_model(settings),
            model_version=(
                f"ollama:{settings.ollama_model}"
                if settings.llm_provider == "ollama"
                else settings.agent_model_version
            ),
        ),
        event_consumer_factory=make_event_consumer,
        celery_app=celery_app,
    )
