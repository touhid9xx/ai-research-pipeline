"""Uvicorn entry point.

Run from the repo root (venv activated):

    uvicorn backend.main:app --host 127.0.0.1 --port 8000
    # or, equivalently:
    python -m backend.main

``app`` is built by the SPE factory (composition/app_factory.create_app) —
this module only calls it; it constructs nothing itself. The ``__main__``
block reads host/port from Settings (env/.env, default 127.0.0.1:8000).
"""

import uvicorn

from backend.composition.app_factory import create_app
from backend.core.config import get_settings

app = create_app()

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(app, host=settings.host, port=settings.port)
