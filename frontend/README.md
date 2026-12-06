# Agentic Research Pipeline — Frontend

Next.js 15 (App Router, TypeScript strict) single-page UI: submit a
research topic, watch the four agents (Search → Extract → Validate →
Synthesize) stream lifecycle events, and see the final task verdict.

## Run

```powershell
# one-time
cd frontend
Copy-Item .env.example .env.local   # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm install

# dev (backend must be reachable — see the repo README for the Docker/host options)
npm run dev        # http://localhost:3000

npm run typecheck
npm run build      # production build (also type-checks)
npm run start      # serve the production build
```

Environment: `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`).
The browser calls the API directly, so the API's `CORS_ORIGINS` must list
`http://localhost:3000`.

## How it works

1. Type a topic (or click a sample prompt) — the draft lives in the
   Zustand UI store, with a 2000-character counter matching the backend limit.
2. **Start research** submits `POST /api/v1/research` through TanStack
   Query (`retry: false`, so a topic is never double-submitted).
3. The status query polls `GET /api/v1/research/{id}` every 2s until the
   task reaches a terminal state.
4. In parallel, an `EventSource` streams `GET .../{id}/events`; frames are
   Zod-parsed and deduped by event id, with auto/manual reconnect.
5. The run banner shows “Agent running…”, then a completion verdict
   (report section chips) or a failure verdict with retry.

All API responses are validated with Zod at the boundary; failures are
normalized to `ApiError` carrying the backend `request_id`, which toasts
and inline alerts surface. Error boundaries (`app/error.tsx`,
`app/global-error.tsx`) catch render errors with reset/home recovery, and
`prefers-reduced-motion` is honored throughout.

## Key files

```
src/
  app/
    layout.tsx          fonts, metadata, Providers
    page.tsx            hero composition (header + Hero + footer)
    globals.css         design tokens (CSS vars only) + glass/gradient utils
    error.tsx           route error boundary
    global-error.tsx    root-layout error boundary
  components/
    providers.tsx       ThemeProvider + QueryClientProvider + MotionConfig + Toaster
    site-header.tsx     sticky glass header + theme toggle
    theme-toggle.tsx    sun/moon crossfade toggle
    hero.tsx            headline, sample-topic chips, agent cards
    api-status-card.tsx backend /healthz ping card
    error-fallback.tsx  shared error-boundary fallback UI
    research/
      research-panel.tsx    submit form + polling/SSE orchestration + retry + error alerts
      task-status-card.tsx  submitting spinner + task projection card
      agent-event-log.tsx   live event log, connection badge, run banners
      report-states.tsx     empty state (before any task is submitted)
    ui/                 shadcn-style button/card/badge/textarea/label/skeleton
  lib/
    agent-meta.ts         shared agent labels/icons (single source of truth)
    api/client.ts         typed fetch client (ApiError + formatApiError)
    api/schemas.ts        Zod boundary schemas (health, research, events, error envelope)
    api/use-agent-events.ts  EventSource hook (dedupe, reconnect, per-task reset)
    query-keys.ts       TanStack key factories (healthKeys, researchKeys)
    stores/ui-store.ts  Zustand UI state (topic draft)
    utils.ts            cn() class helper
```

## Backend contract used

- `GET /healthz` (plus hidden `/health` alias on the backend)
- `POST /api/v1/research` → `202 {task_id}`; `GET /api/v1/research/{id}`
- `GET /api/v1/research/{id}/events` → SSE frames
  (`event: <type>`, `id:`, `data: {agent event JSON}`, `: heartbeat`)

Errors everywhere use the uniform envelope
`{error:{code,message,request_id}}`. Async surfaces always have
loading / error / empty / success states; there is no `console.log` in `src/`.

## Notes

- The SSE stream stays open until the terminal *event* (`completed` /
  `failed`) arrives — not just the terminal *status* — so very fast tasks
  still replay their full event log. Each SSE connection gets its own
  Kafka consumer group on the backend.
