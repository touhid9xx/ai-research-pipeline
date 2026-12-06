# Agentic Research Pipeline backend image (BACKEND-B6).
# Build context is the repo root:  docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# pyproject reads README.md as the project readme (hatchling) — copy both.
COPY pyproject.toml README.md ./
COPY backend ./backend

RUN pip install --upgrade pip && pip install .

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# API default command; compose overrides this for the worker service.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
