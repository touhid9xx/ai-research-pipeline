"""App factory — SPE rule 1.

This is the ONLY module in the codebase that constructs ``FastAPI()``
(enforced by tests/unit/test_architecture.py). It wires middleware, CORS,
exception handlers, health routes and Prometheus instrumentation; the
lifespan owns the container lifecycle.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from backend.composition.container import Container
from backend.composition.lifespan import lifespan
from backend.core.config import Settings
from backend.core.logging import configure_logging
from backend.interfaces.api.v1.routes_health import router as health_router
from backend.interfaces.api.v1.routes_research import router as research_router
from backend.interfaces.errors import register_exception_handlers
from backend.interfaces.middleware.request_id import RequestIdMiddleware

_instrumented = False


def create_app(
    settings: Settings | None = None,
    container: Container | None = None,
) -> FastAPI:
    """Create and fully wire the FastAPI application.

    ``container`` is a test-only override: production code relies on the
    lifespan calling ``build_container``. Tests pass fake-port containers so
    integration tests never touch real Redis/Kafka/Celery.
    """
    global _instrumented
    resolved = settings or Settings()
    configure_logging(resolved)

    app = FastAPI(
        title=resolved.app_name,
        version="0.1.0",
        description="Multi-agent autonomous research platform",
        lifespan=lifespan,
        openapi_tags=[
            {
                "name": "health",
                "description": "Liveness (/healthz) and readiness (/readyz) probes.",
            },
            {
                "name": "research",
                "description": (
                    "Submit research tasks (202), poll status, and stream "
                    "agent lifecycle events over SSE."
                ),
            },
        ],
    )
    app.state.settings = resolved
    app.state.container_override = container

    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(research_router)

    if resolved.metrics_enabled and not _instrumented:
        # Instrumentator registers collectors in the default registry, so it
        # may only instrument one app per process (tests flip this off except
        # for the dedicated /metrics smoke test).
        Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
        _instrumented = True

    return app
