"""Integration tests: research routes via httpx (B4).

Covers POST /202 + task_id, GET status poll, SSE event stream, the uniform
error envelope with request_id propagation, and the same flow backed by
fakeredis adapters. No real Kafka/Redis/Celery anywhere.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

import pytest
from fakeredis import aioredis as fake_aioredis
from httpx import ASGITransport, AsyncClient

from backend.composition.app_factory import create_app
from backend.composition.container import Container
from backend.composition.lifespan import lifespan
from backend.domain.entities import AgentEvent
from backend.domain.value_objects import AgentRole, EventType
from backend.infrastructure.repositories.redis_cache import RedisCache
from backend.infrastructure.repositories.redis_task_store import RedisTaskStore
from backend.interfaces.api.v1 import routes_research
from backend.tests.conftest import make_test_container


class FakeEventStream:
    """EventStreamPort fake consumer for SSE route tests."""

    def __init__(
        self,
        events: list[Mapping[str, object]] | None = None,
        *,
        delay_seconds: float = 0.0,
        fail: bool = False,
    ) -> None:
        self._events = events or []
        self._delay = delay_seconds
        self._fail = fail

    async def stream_events(
        self, *, task_id: str | None = None
    ) -> AsyncIterator[Mapping[str, object]]:
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._fail:
            raise RuntimeError("consumer died")
        for event in self._events:
            if task_id is None or event.get("task_id") == task_id:
                yield event

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def make_client(container: Container) -> AsyncIterator[AsyncClient]:
    app = create_app(container.settings, container=container)
    async with lifespan(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def _submit(client: AsyncClient, topic: str) -> str:
    response = await client.post("/api/v1/research", json={"topic": topic})
    assert response.status_code == 202
    return response.json()["task_id"]


def _sse_events(task_id: str) -> list[dict[str, object]]:
    return [
        AgentEvent.create(task_id, AgentRole.SEARCH, EventType.STARTED).to_dict(),
        AgentEvent.create(
            task_id, AgentRole.SEARCH, EventType.STEP_COMPLETED, {"output_keys": ["summary"]}
        ).to_dict(),
    ]


async def test_submit_research_returns_202_with_task_id() -> None:
    container = make_test_container()
    async with make_client(container) as client:
        response = await client.post(
            "/api/v1/research", json={"topic": "quantum error correction advances"}
        )
        # Captured inside the lifespan: aclose() clears the memory queue.
        enqueued_task_id = container.task_queue.enqueued[0][0]  # type: ignore[attr-defined]
    assert response.status_code == 202
    task_id = uuid.UUID(response.json()["task_id"])  # parses as a real UUID
    assert str(task_id) == response.json()["task_id"]
    assert enqueued_task_id == response.json()["task_id"]


async def test_submit_research_is_idempotent_per_topic() -> None:
    async with make_client(make_test_container()) as client:
        first = await _submit(client, "same topic twice")
        second = await _submit(client, "same topic twice")
    assert first == second


async def test_get_research_task_status_pending() -> None:
    async with make_client(make_test_container()) as client:
        task_id = await _submit(client, "solid-state battery recycling")
        response = await client.get(f"/api/v1/research/{task_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == task_id
    assert body["status"] == "pending"
    assert len(body["topic_hash"]) == 64
    assert "solid-state" in body["topic_snippet"]
    assert body["model_version"] == "stub-0.1.0"
    assert body["report_schema"] is None


@pytest.mark.parametrize(
    "payload",
    [{}, {"topic": ""}, {"topic": "   "}, {"topic": "x" * 2001}, {"wrong_field": "x"}],
)
async def test_submit_research_validation_errors_are_422_envelope(
    payload: dict[str, object],
) -> None:
    async with make_client(make_test_container()) as client:
        response = await client.post(
            "/api/v1/research",
            json=payload,
            headers={"X-Request-Id": "req-val-1"},
        )
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "Request validation failed",
            "request_id": "req-val-1",
        }
    }
    assert response.headers["x-request-id"] == "req-val-1"


async def test_get_unknown_task_is_404_envelope_with_request_id() -> None:
    async with make_client(make_test_container()) as client:
        response = await client.get(
            "/api/v1/research/does-not-exist", headers={"X-Request-Id": "req-404-1"}
        )
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "task_not_found"
    assert error["request_id"] == "req-404-1"
    assert response.headers["x-request-id"] == "req-404-1"


async def test_sse_events_stream_agent_events() -> None:
    container = make_test_container()
    async with make_client(container) as client:
        task_id = await _submit(client, "transformer inference costs")
        container.event_consumer = FakeEventStream(_sse_events(task_id))  # type: ignore[assignment]
        async with client.stream("GET", f"/api/v1/research/{task_id}/events") as response:
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/event-stream")
            lines = [line async for line in response.aiter_lines()]
    assert "event: started" in lines
    assert "event: step_completed" in lines
    data_lines = [line for line in lines if line.startswith("data:")]
    assert len(data_lines) == 2
    assert task_id in data_lines[0]


async def test_sse_events_unknown_task_is_404() -> None:
    container = make_test_container()
    container.event_consumer = FakeEventStream([])  # type: ignore[assignment]
    async with make_client(container) as client:
        response = await client.get("/api/v1/research/nope/events")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "task_not_found"


async def test_sse_events_emit_heartbeat_during_silence(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes_research, "SSE_HEARTBEAT_SECONDS", 0.02)
    container = make_test_container()
    async with make_client(container) as client:
        task_id = await _submit(client, "a slow topic")
        container.event_consumer = FakeEventStream(  # type: ignore[assignment]
            _sse_events(task_id), delay_seconds=0.09
        )
        async with client.stream("GET", f"/api/v1/research/{task_id}/events") as response:
            lines = [line async for line in response.aiter_lines()]
    assert any(line.startswith(": heartbeat") for line in lines)
    assert "event: started" in lines


async def test_sse_events_end_cleanly_when_consumer_fails() -> None:
    container = make_test_container()
    async with make_client(container) as client:
        task_id = await _submit(client, "a failing stream topic")
        container.event_consumer = FakeEventStream(fail=True)  # type: ignore[assignment]
        async with client.stream("GET", f"/api/v1/research/{task_id}/events") as response:
            assert response.status_code == 200
            lines = [line async for line in response.aiter_lines()]
    assert lines == []


async def test_research_routes_backed_by_fakeredis() -> None:
    fake_redis = fake_aioredis.FakeRedis(decode_responses=True)
    container = make_test_container()
    container.cache = RedisCache(fake_redis)  # type: ignore[arg-type]
    container.task_store = RedisTaskStore(fake_redis)  # type: ignore[arg-type]
    async with make_client(container) as client:
        task_id = await _submit(client, "redis-backed research topic")
        response = await client.get(f"/api/v1/research/{task_id}")
    assert response.status_code == 200
    assert response.json()["id"] == task_id
    assert response.json()["status"] == "pending"
    # Persisted under the namespaced task key.
    assert await fake_redis.get(f"rp:task:{task_id}") is not None
    await fake_redis.aclose()


async def test_openapi_includes_research_routes() -> None:
    async with make_client(make_test_container()) as client:
        response = await client.get("/openapi.json")
    paths = response.json()["paths"]
    assert "/api/v1/research" in paths
    assert "/api/v1/research/{task_id}" in paths
    assert "/api/v1/research/{task_id}/events" in paths
