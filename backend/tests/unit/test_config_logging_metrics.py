"""Unit tests: Settings, structured logging helpers, custom metrics."""

import json
import logging

import pytest
from prometheus_client import REGISTRY
from pydantic import ValidationError

from backend.core.config import Settings, get_settings
from backend.core.logging import (
    ContextJsonFormatter,
    fingerprint_topic,
    reset_request_id,
    reset_task_id,
    set_request_id,
    set_task_id,
)
from backend.core.metrics import record_agent_step, record_kafka_event


def test_settings_parses_cors_origins() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        cors_origins="http://localhost:3000, https://app.example.com ",
    )
    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "https://app.example.com",
    ]


def test_settings_defaults_are_dev_sane() -> None:
    settings = Settings(_env_file=None)
    assert settings.port == 8000
    assert settings.cors_origin_list == ["http://localhost:3000"]
    assert settings.agent_model_version


def test_settings_rejects_invalid_port() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, port=70000)


def test_settings_rejects_unknown_environment() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="staging")


def test_get_settings_is_cached_singleton() -> None:
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
    get_settings.cache_clear()


def test_fingerprint_topic_never_contains_raw_topic() -> None:
    digest, length = fingerprint_topic("quantum error correction advances")
    assert length == len("quantum error correction advances")
    assert "quantum" not in digest
    assert fingerprint_topic("quantum error correction advances") == (digest, length)
    assert fingerprint_topic("other topic")[0] != digest


def test_json_formatter_emits_context_fields() -> None:
    request_token = set_request_id("req-123")
    task_token = set_task_id("task-456")
    try:
        record = logging.LogRecord(
            name="backend.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )
        payload = json.loads(ContextJsonFormatter("%(message)s").format(record))
    finally:
        reset_task_id(task_token)
        reset_request_id(request_token)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["service"] == "ai-research-pipeline"
    assert payload["request_id"] == "req-123"
    assert payload["task_id"] == "task-456"
    assert payload["timestamp"]


def test_record_agent_step_increments_counter_and_histogram() -> None:
    before = REGISTRY.get_sample_value(
        "agent_step_total", {"agent_role": "search", "status": "completed"}
    )
    record_agent_step("search", "completed", 0.25)
    after = REGISTRY.get_sample_value(
        "agent_step_total", {"agent_role": "search", "status": "completed"}
    )
    assert after == (before or 0.0) + 1.0
    count = REGISTRY.get_sample_value("agent_step_duration_seconds_count", {"agent_role": "search"})
    assert count is not None and count >= 1.0


def test_record_kafka_event_increments_counter() -> None:
    before = REGISTRY.get_sample_value(
        "kafka_events_emitted_total", {"event_type": "step_completed"}
    )
    record_kafka_event("step_completed")
    after = REGISTRY.get_sample_value(
        "kafka_events_emitted_total", {"event_type": "step_completed"}
    )
    assert after == (before or 0.0) + 1.0
