# Agentic Research Pipeline

Multi-agent autonomous research platform: submit a topic → parallel
**Search / Extract / Validate / Synthesize** agents → structured report with
interactive charts streamed to the UI. Built learn-by-doing, backend ↔
frontend stages alternating (B1…B6, F1…F6), every backend stage gated by
`ruff` + `mypy --strict` + `pytest --cov-fail-under=80` + architecture tests.

## Architecture (Onion + Single Point of Entry)

Dependencies point **inward only**. Only `composition/` wires concrete
implementations; only `composition/app_factory.py` constructs `FastAPI()`.

```
        ┌──────────────────────── composition/ (SPE) ────────────────────────┐
        │  app_factory.create_app() · container.build_container()            │
        │  lifespan.app lifecycle · worker.py (B5)                           │
        └───────────────┬──────────────────────────────────┬─────────────────┘
                        │                                  │
       interfaces/ ─────┴───► application/ports.py ◄─── infrastructure/
       FastAPI routers        (Protocols)                adapters (Redis,
       schemas, errors,       ▲                           Kafka, Celery,
       middleware, deps       │                           LangChain)
                              │
                           domain/   (pure Python — entities, value
                                      objects, exceptions; zero I/O)

   core/  config (pydantic-settings) · structured JSON logging · metrics
          (imported by outer layers; in none of them)

   dependency rule:  domain <- application <- infrastructure
                                          <- interfaces
                         composition imports everything, nothing imports it
                         (except deps.py TYPE_CHECKING annotation of Container)
```

### Module map

```
backend/
  domain/          entities.py (B2) · value_objects.py (B2) · exceptions.py
  application/     ports.py · use_cases/ (submit_research B2, run_agent B3, stream_events B4)
  infrastructure/  repositories/ (redis_cache, redis_task_store — B2)
                   external/ (langchain_runtime, kafka_producer/consumer — B3; celery_queue — B5)
  interfaces/      api/v1/ (routes_health · routes_research B4) · schemas/ · errors.py · deps.py · middleware/request_id.py
  composition/     app_factory.py · container.py · lifespan.py · worker.py (B5)
  core/            config.py · logging.py · metrics.py
  tests/           unit/ · integration/
pyproject.toml     (repo root — see note in the file)
docker-compose.yml redis · kafka · prometheus · grafana  (api/worker in B6)
```

## Stage status

- ✅ **BACKEND-B1** — skeleton, Docker infra, config/logging, SPE
  (factory/container/lifespan/deps), `/healthz` + `/readyz`, Prometheus,
  CI, architecture tests. This README section.
- ✅ **FRONTEND-F1** — Next.js 15 app in `frontend/` (see Frontend section).
- ✅ **BACKEND-B2** — domain entities/value objects, entity-based
  `TaskStorePort`, `submit_research` use case (idempotent by topic hash),
  Redis cache + task-store adapters wired in `composition/container.py`
  (queue/event-bus/agent-runtime still in-memory stubs until B3/B5).
- ✅ **FRONTEND-F2** — static research shell: glass topic card (Zustand
  draft, 2000-char counter), disabled submit, empty report state,
  skeleton-preview toggle. No API wiring yet (F3 mocks it, F4 goes live).
- ✅ **BACKEND-B3** — LangChain 1.0 runtime (`create_agent` per role,
  summarization/PII/HITL middleware, stub tools, deterministic stub model),
  Kafka `AIOProducer` event bus (retry+DLQ) + `AIOConsumer` stream,
  `run_agent` use case emitting started/step_completed/completed/failed.
- ✅ **FRONTEND-F3** — mocked submit mutation (`lib/api/mock-research.ts`):
  spinner → Zod-parsed fake task_id/status card, event-log placeholder,
  toasts. F4 swaps the mock transport for the real B4 API.
- ✅ **BACKEND-B4** — `POST /api/v1/research` (202, idempotent),
  `GET /api/v1/research/{task_id}`, SSE `GET .../events` (Kafka-backed,
  heartbeats), Pydantic schemas; uvicorn entry `backend/main.py`
  (`uvicorn backend.main:app --port 8000`).
- ✅ **FRONTEND-F4** — live submit: real `POST /api/v1/research` mutation
  (mock transport deleted), Zod boundary validation, styled error state +
  toasts carrying the backend `request_id`, empty-topic validation toast.
- ✅ **BACKEND-B5** — Celery queue (`celery_queue.py`, `send_task` by name
  with deterministic task ids) + `composition/worker.py` wrapping
  `run_agent` across all four roles (fresh container per task, autoretry
  for broker/stream errors only). Manual live check: long topic →
  202 → polling `pending→running→completed`; Kafka SSE replay verified.
- ✅ **FRONTEND-F5** — status polling (2s `refetchInterval` until
  terminal), live SSE agent-event log (EventSource + Zod frames, dedupe,
  reconnect), “Agent running…” shimmer, completion/failure verdict
  banners with retry.
- ✅ **BACKEND-B6** — full Compose stack (api + worker + redis + kafka +
  prometheus + grafana) via `backend/Dockerfile`; OpenAPI tags/responses
  polished; `/health` hidden alias of `/healthz`. Frontend still host-run.
- ✅ **FRONTEND-F6** — error boundaries (`app/error.tsx` +
  `global-error.tsx`, probe-verified), micro-interaction + reduced-motion
  + responsive audit pass, `frontend/README.md`. **All stages complete.**

## Run (BACKEND-B1, Windows PowerShell 7 assumed — `&&` works)

```powershell
# one-time: venv + deps  (if activation is blocked first run:
#   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass)
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
Copy-Item .env.example .env

# infra (Redis, Kafka, Prometheus, Grafana on :3001)
docker compose up -d redis kafka prometheus grafana
docker compose ps

# API (separate PowerShell tab) — backend/main.py exposes app = create_app()
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
# equivalent: python -m backend.main

# Worker (separate PowerShell tab; Windows requires the solo pool)
.\.venv\Scripts\Activate.ps1
celery -A backend.composition.worker:celery_app worker --loglevel=info --pool=solo -Q rp.research

# --- Full stack in Docker (BACKEND-B6; replaces the API/worker tabs) ---
docker compose up -d --build
docker compose ps   # api should turn healthy; worker logs show ready
$payload = @{ topic = "docker compose end-to-end verification topic" }
$created = Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/research -Method Post -Body ($payload | ConvertTo-Json) -ContentType "application/json"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/research/$($created.task_id)"
curl.exe --max-time 20 "http://127.0.0.1:8000/api/v1/research/$($created.task_id)/events"

# checks (another tab)
Invoke-RestMethod http://127.0.0.1:8000/healthz
Invoke-RestMethod http://127.0.0.1:8000/readyz
curl.exe http://127.0.0.1:8000/metrics
# Prometheus http://localhost:9090 · Grafana http://localhost:3001 (admin/admin)

# quality gate = CI
ruff check .
mypy backend
pytest --cov=backend --cov-report=term-missing --cov-fail-under=80
docker compose config --quiet
```

Endpoints: `GET /healthz`, `GET /readyz`, `GET /metrics`, `GET /docs`,
`POST /api/v1/research` (202 `{task_id}`), `GET /api/v1/research/{task_id}`,
`GET /api/v1/research/{task_id}/events` (SSE).

## Frontend (FRONTEND-F1…F6 — complete)

Next.js 15 (App Router, TS strict) in `frontend/`: Tailwind v4 CSS-first
design tokens (CSS vars only — indigo/violet primary, emerald/amber/rose
semantics, rich light/dark), shadcn/ui-style components (`components.json`,
`src/components/ui/`), `next-themes`, TanStack Query v5 provider, sonner
toasts, Framer Motion entrance/hover animation, Zustand UI store
(`src/lib/stores/ui-store.ts`, topic draft), typed API client
(`src/lib/api/client.ts` — `NEXT_PUBLIC_API_BASE_URL`, Zod boundary schemas,
normalized `ApiError` with backend `request_id`) and a query-key factory
(`src/lib/query-keys.ts`).

```powershell
# one-time
cd frontend
Copy-Item .env.example .env.local
npm install

# dev (separate tab; backend API tab from the backend section above)
npm run dev            # http://localhost:3000
npm run typecheck
npm run build
```

Full flow (F1–F6): vibrant hero + theme toggle + live API health ping;
glass topic card (Zustand draft, 2000-char counter) → real
`POST /api/v1/research` → status polling every 2s until terminal →
live SSE agent-event log → completion/failure verdict with retry.
Error boundaries (`app/error.tsx`, `app/global-error.tsx`) catch render
errors with reset/home recovery; reduced-motion is honored throughout.
See `frontend/README.md` for the frontend architecture and file map.

Environment: see `.env.example`. Company config only via env vars, validated
at startup (fail-fast). Never commit `.env`.

## Notes / deliberate spec deviations (B1)

1. `pyproject.toml` at repo root (not inside `backend/`) so
   `mypy backend` / `pytest --cov=backend` work verbatim from the root.
2. `domain/exceptions.py` + `application/ports.py` created minimally in B1
   (the SPE container/DI need them to type-check); B2 expands both.
3. In-memory adapters (`MemoryCache`, …) behind the ports for B1; Redis in
   B2, Kafka/LangChain in B3, Celery in B5 — swapped inside
   `composition/container.py` only. `celery`/`confluent-kafka`/`langchain`
   deps are added to `pyproject.toml` in the stage that imports them.
4. Grafana host port **3001** so Next.js can own 3000 from F1.
5. B1 skeleton adapters are constructed with keyword wiring only in
   `build_container` — no module outside `composition/` constructs clients.
