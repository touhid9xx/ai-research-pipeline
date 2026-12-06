"""Twelve-factor configuration.

All config comes from environment variables (``.env`` locally, real env vars
in Docker/CI), is loaded exactly once via pydantic-settings, and is validated
at startup so the process fails fast on missing/invalid values (rule 1-2).
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings. Construct via ``get_settings()`` in production."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ai-research-pipeline"
    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    metrics_enabled: bool = True

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_queue_name: str = "rp.research"
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_events_topic: str = "rp.agent.events"
    kafka_events_dlq_topic: str = "rp.agent.events.dlq"
    kafka_consumer_group_id: str = "rp-sse-consumer"

    agent_step_timeout_seconds: int = Field(default=120, gt=0)

    # Comma-separated env value; use cors_origin_list for the parsed form.
    cors_origins: str = "http://localhost:3000"

    agent_model_version: str = "stub-0.1.0"

    # LLM provider: "stub" (deterministic offline, default) or "ollama"
    # (local Ollama server, e.g. qwen2:7b via `ollama run qwen2:7b`).
    llm_provider: Literal["stub", "ollama"] = "stub"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2:7b"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse the comma-separated CORS_ORIGINS env value."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton (loaded once)."""
    return Settings()
