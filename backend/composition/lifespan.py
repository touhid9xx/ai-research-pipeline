"""Application lifespan — SPE rule 3.

Single asynccontextmanager: builds the container (or adopts the test
override installed by create_app), attaches it to ``app.state.container``,
and disposes it on shutdown.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from backend.composition.container import build_container
from backend.core.config import Settings
from backend.core.logging import configure_logging, get_logger

if TYPE_CHECKING:
    from fastapi import FastAPI

logger = get_logger("lifespan")


@asynccontextmanager
async def lifespan(app: "FastAPI") -> AsyncIterator[None]:
    """Wire the container on startup; dispose it on shutdown."""
    settings: Settings = getattr(app.state, "settings", None) or Settings()
    configure_logging(settings)
    override = getattr(app.state, "container_override", None)
    app.state.settings = settings
    app.state.container = override if override is not None else build_container(settings)
    logger.info("application_started environment=%s", settings.environment)
    try:
        yield
    finally:
        await app.state.container.aclose()
        logger.info("application_stopped")
