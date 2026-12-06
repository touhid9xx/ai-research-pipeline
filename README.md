# Agentic Research Pipeline

A multi-agent research platform: submit a topic in the browser and four
specialised agents — **Search → Extract → Validate → Synthesize** — run in
sequence on the backend while their progress streams live into the page
(status polling + Server-Sent Events over a Kafka event backbone).

It is a full-stack learning project built stage by stage: a strictly
layered FastAPI backend (onion architecture) and a Next.js frontend, each
stage gated by lint, type checks, and tests.

> **Honest scope:** the pipeline, queuing, event streaming, and UI are
> complete end-to-end. By default the agents run on a deterministic
> **stub model with stub tools** (offline, no API keys) so the whole flow
> works out of the box; set `LLM_PROVIDER=ollama` to run the agent graphs
> against a local [Ollama](https://ollama.com) model instead. Real
> web-search/extraction tools and rendering report body text are not
> wired up yet — the UI shows agent lifecycle events, task status, and
> the completed task's report section names.

## How it works

```
Browser (Next.js :3000)
  │  POST /api/v1/research {topic}            GET .../{id}        (poll 2s)
  │  GET  /api/v1/research/{id}/events        (SSE stream)
  ▼
FastAPI (:8000) ──► Redis task store (idempotent by topic hash)
  │ enqueue
  ▼
Celery worker ──► for each role (search, extract, validate, synthesize):
  │                 LangChain create_agent graph step (timeout-bounded)
  │                 lifecycle events ──► Kafka topic rp.agent.events (+ DLQ)
  ▼
Task marked completed (with report schema) or failed ──► UI verdict + retry
```

### Backend architecture (onion + single point of entry)

Dependencies point inward only, enforced by architecture tests:

```
composition/      the ONLY place concrete adapters are wired;
                  app_factory.py is the only place FastAPI() is built
interfaces/       FastAPI routers, schemas, error envelope, middleware
application/      ports (Protocols) + use cases (submit / run_agent / stream)
infrastructure/   adapters: Redis, Kafka, Celery, LangChain runtime
domain/           pure Python entities/value objects/exceptions, zero I/O
core/             config, structured JSON logging, Prometheus metrics
```

## Tech stack

| Area | Tools |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, Uvicorn |
| Agents | LangChain 1.x (`create_agent` / LangGraph graphs), summarization + PII-redaction + human-in-the-loop middleware; stub model by default, local Ollama optional |
| Async/eventing | Celery (Redis broker), Apache Kafka via confluent-kafka (producer retry + DLQ, per-connection consumer groups for SSE replay) |
| Storage | Redis (task store, cache, Celery broker/results) |
| Frontend | Next.js 15 (App Router), React 19, TypeScript strict, Tailwind CSS v4, shadcn-style/Radix UI components, TanStack Query v5, Zustand, Zod, Framer Motion, next-themes, Sonner, Lucide icons |
| Observability | Prometheus (`/metrics`), Grafana dashboard (provisioned), structured JSON logs, per-request `request_id` |
| Infra/CI | Docker Compose (api + worker + redis + kafka + prometheus + grafana), GitHub Actions, pre-commit |

## What has been achieved

**Backend**
- [x] Layered onion architecture with composition-root wiring + architecture tests
- [x] Fail-fast env config, structured JSON logging, request-id middleware, uniform error envelope `{error:{code,message,request_id}}`
- [x] Domain model (tasks, agent events, report schema) + use cases: idempotent submit (by topic hash), per-role agent execution, Kafka-backed event streaming
- [x] LangChain agent runtime: one `create_agent` graph per role, middleware stack, stub tools; model selected by `LLM_PROVIDER` (`stub` | `ollama`)
- [x] Kafka event bus with retry + dead-letter topic; SSE endpoint with heartbeats and per-connection consumer groups (each client replays from the group offset)
- [x] Celery worker running all four roles per task (fresh DI container per task; autoretry only for transient broker/stream errors)
- [x] REST API: health/readiness/metrics + `POST/GET /api/v1/research`, SSE `GET /api/v1/research/{id}/events`, OpenAPI docs at `/docs`
- [x] Full Docker Compose stack with healthchecks; Prometheus scraping the API, provisioned Grafana dashboard

**Frontend**
- [x] Design system: Tailwind v4 CSS-variable tokens, light + dark themes, glass surfaces, reduced-motion support
- [x] Live flow: topic draft (Zustand, 2000-char limit) → real submit → status polling every 2s → live SSE agent-event log (deduped, reconnectable) → completion/failure verdict with retry
- [x] Backend health ping card, sample-topic chips, agent preview cards
- [x] Typed API client with Zod boundary validation; errors normalized to `ApiError` and shown with the backend `request_id`
- [x] Error boundaries (route + root) with reset/home recovery; responsive layout

**Quality gate (CI on every push/PR)**
- [x] `ruff check .`, `mypy backend` (strict), `pytest` with ≥80% coverage floor (unit + integration + architecture tests), `docker compose config` validation

**Known limitations**
- Agent tools/model are stubs by default (`LLM_PROVIDER=stub`); Ollama swaps only the model, tools remain stubs.
- The UI renders task status and report *section names*; report body text is not stored or displayed.
- The frontend runs on the host (`npm run dev`); it is not containerised in Compose. The Celery worker uses the `solo` pool (required on Windows) — scale by adding worker replicas.

## Repository structure

```
backend/            FastAPI application (see architecture above)
  domain/ application/ infrastructure/ interfaces/ composition/ core/
  tests/              unit + integration + architecture tests
  Dockerfile
frontend/           Next.js app (see frontend/README.md)
docker-compose.yml  redis · kafka · api · worker · prometheus · grafana
prometheus/ grafana/  monitoring config + provisioned dashboard
pyproject.toml      Python project + ruff/mypy/pytest config (repo root)
.env.example        backend environment template
```

## Running it

### Prerequisites

- Docker + Docker Compose (for Redis/Kafka, or the full backend stack)
- Python 3.12 and Node.js 20+ (only for the host/dev option)
- Optional: [Ollama](https://ollama.com) with a pulled model (e.g. `ollama pull qwen2:7b`) if `LLM_PROVIDER=ollama`

### Option A — Docker backend + host frontend (recommended)

```powershell
# 1. Backend stack (api + worker + redis + kafka + prometheus + grafana)
Copy-Item .env.example .env
docker compose up -d --build
docker compose ps            # api should turn healthy

# 2. Frontend (second terminal)
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev                  # http://localhost:3000
```

On Linux/macOS use `cp .env.example .env` (and likewise for the frontend).

### Option B — everything on the host (Windows PowerShell shown)

```powershell
# 1. Python env + infra services only
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1   # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -e ".[dev]"
Copy-Item .env.example .env
docker compose up -d redis kafka prometheus grafana

# 2. API (terminal 1)
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# 3. Celery worker (terminal 2; --pool=solo is required on Windows)
.\.venv\Scripts\Activate.ps1
celery -A backend.composition.worker:celery_app worker --loglevel=info --pool=solo -Q rp.research

# 4. Frontend (terminal 3)
cd frontend
Copy-Item .env.example .env.local
npm install
npm run dev
```

### Try it

Open http://localhost:3000, enter a topic (or click a sample prompt), and
press **Start research** — watch the status card move
`pending → running → completed` while agent events stream into the log.

Or via the API:

```powershell
$created = Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/research -Method Post `
  -Body '{"topic":"solid-state battery recycling trade-offs"}' -ContentType "application/json"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/research/$($created.task_id)"
curl.exe --max-time 20 "http://127.0.0.1:8000/api/v1/research/$($created.task_id)/events"
Invoke-RestMethod http://127.0.0.1:8000/healthz
```

### Ports

| Service | Port | Notes |
|---|---|---|
| Frontend | 3000 | Next.js dev server |
| API | 8000 | FastAPI; docs at `/docs` |
| Redis | 6379 | task store + Celery broker |
| Kafka | 9092 | host listener (Compose-internal: `kafka:29092`) |
| Prometheus | 9090 | scrapes the API's `/metrics` |
| Grafana | 3001 | `admin` / `admin` (or `$GRAFANA_ADMIN_PASSWORD`) |

## API

| Endpoint | Description |
|---|---|
| `GET /healthz` (`/health` alias) | Liveness |
| `GET /readyz` | Readiness with per-dependency checks |
| `GET /metrics` | Prometheus metrics |
| `POST /api/v1/research` | Submit a topic → `202 {task_id}` (idempotent per topic) |
| `GET /api/v1/research/{task_id}` | Task status projection (`pending/running/completed/failed`) |
| `GET /api/v1/research/{task_id}/events` | SSE stream of agent lifecycle events (heartbeats every 15s) |

Errors everywhere use `{error:{code,message,request_id}}`.

## Configuration

Copy `.env.example` to `.env` (backend) — all settings are env-driven and
validated at startup. Key variables:

| Variable | Default | Purpose |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | task store/cache |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | `redis://localhost:6379/1` | worker queue |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | event bus/stream |
| `CORS_ORIGINS` | `http://localhost:3000` | allowed frontend origin(s) |
| `LLM_PROVIDER` | `stub` | `stub` (deterministic offline) or `ollama` (local server) |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://localhost:11434` / `qwen2:7b` | used when `LLM_PROVIDER=ollama` |
| `LOG_LEVEL`, `METRICS_ENABLED` | `INFO`, `true` | logging/metrics toggles |

Frontend: `frontend/.env.local` sets `NEXT_PUBLIC_API_BASE_URL`
(default `http://localhost:8000`). Never commit `.env` files.

## Quality checks

```powershell
# Backend (this is what CI runs)
ruff check .
mypy backend
pytest --cov=backend --cov-report=term-missing --cov-fail-under=80
docker compose config --quiet

# Frontend
cd frontend
npm run typecheck
npm run build
```

## License

MIT
