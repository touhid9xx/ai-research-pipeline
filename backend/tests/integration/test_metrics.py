"""Integration test: Prometheus /metrics endpoint (instrumentator wiring).

This creates the process's one instrumented app (metrics_enabled=True);
every other test uses metrics_enabled=False.
"""

from contextlib import AsyncExitStack

from httpx import ASGITransport, AsyncClient

from backend.composition.app_factory import create_app
from backend.composition.lifespan import lifespan
from backend.tests.conftest import make_test_settings


async def test_metrics_endpoint_exposes_http_metrics() -> None:
    app = create_app(make_test_settings(metrics_enabled=True))
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(lifespan(app))
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            await client.get("/healthz")
            response = await client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text or "http_request" in response.text
