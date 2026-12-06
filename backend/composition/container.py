"""Composition root — SPE rule 2.

``build_container`` is the ONLY place concrete adapters (and their clients)
are instantiated. B2 wired Redis cache/task store; B3 wires the Kafka
event bus/consumer and the LangChain agent runtime (deterministic stub
model — swap for a provider model here when credentials exist). The task
queue remains an in-memory stub until B5 (Celery) — inside this function
only.
"""

from dataclasses import dataclass
from typing import cast

from confluent_kafka.aio import AIOConsumer, AIOProducer
from redis.asyncio import Redis

from backend.application.ports import (
    AgentRuntimePort,
    CachePort,
    EventBusPort,
    TaskQueuePort,
    TaskStorePort,
)
from backend.core.config import Settings
from backend.infrastructure.external.kafka_consumer import KafkaEventConsumer
from backend.infrastructure.external.kafka_producer import KafkaEventBus
from backend.infrastructure.external.langchain_runtime import (
    LangChainAgentRuntime,
    build_stub_model,
)
from backend.infrastructure.external.memory_adapters import MemoryTaskQueue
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
    producer = AIOProducer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "client.id": "rp-event-producer",
            "enable.idempotence": True,
            "message.timeout.ms": 5000,
            "socket.timeout.ms": 5000,
        }
    )
    consumer = AIOConsumer(
        {
            "bootstrap.servers": settings.kafka_bootstrap_servers,
            "client.id": "rp-event-consumer",
            "group.id": settings.kafka_consumer_group_id,
            "auto.offset.reset": "earliest",
            "session.timeout.ms": 10000,
            "socket.timeout.ms": 5000,
        }
    )
    return Container(
        settings=settings,
        cache=RedisCache(_redis_client(settings.redis_url)),
        task_store=RedisTaskStore(_redis_client(settings.redis_url)),
        task_queue=MemoryTaskQueue(),
        event_bus=KafkaEventBus(
            producer,
            topic=settings.kafka_events_topic,
            dlq_topic=settings.kafka_events_dlq_topic,
        ),
        agent_runtime=LangChainAgentRuntime(
            build_stub_model(), model_version=settings.agent_model_version
        ),
        event_consumer=KafkaEventConsumer(consumer, topic=settings.kafka_events_topic),
    )
