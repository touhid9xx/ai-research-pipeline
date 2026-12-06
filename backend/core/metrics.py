"""Custom Prometheus metrics (rule 15).

HTTP metrics are provided by prometheus-fastapi-instrumentator in the app
factory; these are the domain/agent counters:

- ``agent_step_total``                 — counter by agent_role/status
- ``agent_step_duration_seconds``      — histogram by agent_role
- ``kafka_events_emitted_total``       — counter by event_type
"""

from prometheus_client import Counter, Histogram

agent_step_total = Counter(
    "agent_step_total",
    "Total number of agent steps executed",
    labelnames=("agent_role", "status"),
)
agent_step_duration_seconds = Histogram(
    "agent_step_duration_seconds",
    "Duration of agent steps in seconds",
    labelnames=("agent_role",),
)
kafka_events_emitted_total = Counter(
    "kafka_events_emitted_total",
    "Total number of events emitted to Kafka",
    labelnames=("event_type",),
)


def record_agent_step(agent_role: str, status: str, duration_seconds: float) -> None:
    """Record one finished agent step (counter + duration observation)."""
    agent_step_total.labels(agent_role=agent_role, status=status).inc()
    agent_step_duration_seconds.labels(agent_role=agent_role).observe(duration_seconds)


def record_kafka_event(event_type: str) -> None:
    """Record one event emitted to the Kafka event bus."""
    kafka_events_emitted_total.labels(event_type=event_type).inc()
