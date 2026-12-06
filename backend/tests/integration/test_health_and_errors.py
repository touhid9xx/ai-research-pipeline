"""Integration tests via httpx + create_app: health, readiness, error envelope."""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack

import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.composition.app_factory import create_app
from backend.composition.lifespan import lifespan
from backend.domain.exceptions import (
    AgentExecutionError,
    EventStreamError,
    TaskNotFoundError,
    ValidationError,
)
from backend.tests.conftest import make_test_container, make_test_settings


class BrokenCache:
    """CachePort double whose ping raises — drives /readyz to 503."""

    async def ping(self) -> bool:
        raise RuntimeError("redis is down")

    async def get(self, key: str) -> str | None:
        return None

    async def set(self, key: str, value: str, ttl_seconds: int | None = None) -> None:
        return None

    async def delete(self, key: str) -> None:
        return None


@pytest_asyncio.fixture
async def error_client() -> AsyncIterator[AsyncClient]:
    """App with probe routes that raise each domain error type."""
    app: FastAPI = create_app(make_test_settings())

    @app.get("/_probe/validation-error")
    async def _validation_error() -> None:
        raise ValidationError("topic is empty")

    @app.get("/_probe/task-not-found")
    async def _task_not_found() -> None:
        raise TaskNotFoundError("task 123 does not exist")

    @app.get("/_probe/agent-error")
    async def _agent_error() -> None:
        raise AgentExecutionError("agent timed out")

    @app.get("/_probe/event-stream-error")
    async def _event_stream_error() -> None:
        raise EventStreamError("kafka consumer stalled")

    @app.get("/_probe/unhandled")
    async def _unhandled() -> None:
        raise RuntimeError("boom with secret internals")

    @app.get("/_probe/items/{item_id}")
    async def _item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    async with AsyncExitStack() as stack:
        await stack.enter_async_context(lifespan(app))
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def test_healthz_returns_ok(async_client: AsyncClient) -> None:
    response = await async_client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    # Hidden /health alias for generic probes (not in OpenAPI schema).
    alias = await async_client.get("/health")
    assert alias.status_code == 200
    assert alias.json() == {"status": "ok"}


async def test_request_id_is_echoed_and_generated(async_client: AsyncClient) -> None:
    supplied = await async_client.get("/healthz", headers={"X-Request-Id": "req-test-1"})
    assert supplied.headers["x-request-id"] == "req-test-1"
    generated = await async_client.get("/healthz")
    assert generated.headers["x-request-id"]
    assert generated.headers["x-request-id"] != "req-test-1"


async def test_readyz_reports_all_ports_ready(async_client: AsyncClient) -> None:
    response = await async_client.get("/readyz")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"] == {
        "cache": True,
        "task_store": True,
        "task_queue": True,
        "event_bus": True,
        "agent_runtime": True,
    }


async def test_readyz_returns_503_when_a_port_is_down() -> None:
    container = make_test_container()
    container.cache = BrokenCache()  # type: ignore[assignment]
    app = create_app(container.settings, container=container)
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(lifespan(app))
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/readyz")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["cache"] is False
    assert body["checks"]["event_bus"] is True


async def test_openapi_exposes_health_routes(async_client: AsyncClient) -> None:
    response = await async_client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/healthz" in paths
    assert "/readyz" in paths


# ---------------------------------------------------------------------------
# Error envelope (rule 6)
# ---------------------------------------------------------------------------


async def test_validation_error_maps_to_422_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get(
        "/_probe/validation-error", headers={"X-Request-Id": "req-err-1"}
    )
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "topic is empty",
            "request_id": "req-err-1",
        }
    }


async def test_task_not_found_maps_to_404_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get("/_probe/task-not-found")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "task_not_found"
    assert error["request_id"]


async def test_agent_execution_maps_to_502_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get("/_probe/agent-error")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "agent_execution_error"


async def test_event_stream_error_maps_to_502_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get("/_probe/event-stream-error")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "event_stream_error"


def test_unhandled_error_maps_to_leak_free_500() -> None:
    # Starlette's outermost Exception handler sends the 500 envelope and then
    # re-raises (uvicorn absorbs that in production). TestClient with
    # raise_server_exceptions=False returns the sent response; httpx's
    # ASGITransport would propagate the re-raised exception instead.
    from fastapi.testclient import TestClient

    app: FastAPI = create_app(make_test_settings())

    @app.get("/_probe/unhandled")
    async def _unhandled() -> None:
        raise RuntimeError("boom with secret internals")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/_probe/unhandled")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "boom" not in response.text
    assert "Traceback" not in response.text


async def test_request_validation_failure_maps_to_422(error_client: AsyncClient) -> None:
    response = await error_client.get("/_probe/items/not-an-int")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_unknown_route_maps_to_404_envelope(error_client: AsyncClient) -> None:
    response = await error_client.get("/no-such-route")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "exc_type,code",
    [
        (ValidationError, "validation_error"),
        (AgentExecutionError, "agent_execution_error"),
        (TaskNotFoundError, "task_not_found"),
        (EventStreamError, "event_stream_error"),
    ],
)
def test_domain_exception_codes_are_stable(exc_type: type[Exception], code: str) -> None:
    exc = exc_type("message")  # type: ignore[call-arg]
    assert exc.code == code  # type: ignore[attr-defined]
    assert str(exc) == "message"
