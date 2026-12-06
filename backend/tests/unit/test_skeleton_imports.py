"""Smoke test: every B1 module (including placeholders for later stages)
imports cleanly, so coverage and the architecture scan see the full map."""

import importlib

MODULES = [
    "backend",
    "backend.core",
    "backend.core.config",
    "backend.core.logging",
    "backend.core.metrics",
    "backend.domain",
    "backend.domain.entities",
    "backend.domain.exceptions",
    "backend.domain.value_objects",
    "backend.application",
    "backend.application.ports",
    "backend.application.use_cases",
    "backend.application.use_cases.run_agent",
    "backend.application.use_cases.submit_research",
    "backend.infrastructure",
    "backend.infrastructure.external",
    "backend.infrastructure.external.celery_queue",
    "backend.infrastructure.external.kafka_consumer",
    "backend.infrastructure.external.kafka_producer",
    "backend.infrastructure.external.langchain_runtime",
    "backend.infrastructure.external.memory_adapters",
    "backend.infrastructure.repositories",
    "backend.infrastructure.repositories.memory_cache",
    "backend.infrastructure.repositories.redis_cache",
    "backend.infrastructure.repositories.redis_task_store",
    "backend.interfaces",
    "backend.interfaces.api",
    "backend.interfaces.api.v1",
    "backend.interfaces.api.v1.routes_health",
    "backend.interfaces.api.v1.routes_research",
    "backend.interfaces.deps",
    "backend.interfaces.errors",
    "backend.interfaces.middleware",
    "backend.interfaces.middleware.request_id",
    "backend.interfaces.schemas",
    "backend.interfaces.schemas.events",
    "backend.interfaces.schemas.health",
    "backend.interfaces.schemas.research",
    "backend.composition",
    "backend.composition.app_factory",
    "backend.composition.container",
    "backend.composition.lifespan",
    "backend.composition.worker",
    "backend.main",
]


def test_all_b1_modules_import_cleanly() -> None:
    for name in MODULES:
        assert importlib.import_module(name) is not None, name
