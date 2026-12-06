# Agentic Research Pipeline — Frontend

Next.js 15 (App Router, TypeScript strict) single-page UI: submit a
research topic, watch the four agents (Search → Extract → Validate →
Synthesize) stream lifecycle events, and see the terminal status verdict.

## Run

```powershell
# one-time
cd frontend
Copy-Item .env.example .env.local   # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
npm install

# dev (backend must be reachable — host uvicorn/worker tabs or compose, see repo README)
npm run dev        # http://localhost:3000

npm run typecheck
npm run build      # production build (also type-checks)
npm run start      # serve the production build
```

Environment: `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`).
If your API runs on another port (e.g. `0.0.0.0:8000` uvicorn with
`PORT=8080`), set it to that origin — the browser calls it directly, so
CORS (`CORS_ORIGINS` on the API) must list `http://localhost:3000`.

## How it works (by stage)

| Stage | What landed |
|---|---|
| F1 | Design system (Tailwind v4 CSS-variable tokens: indigo/violet primary, emerald/amber/rose semantics, light+dark), shadcn-style UI kit, next-themes, TanStack Query + sonner providers, Framer Motion, typed API client (Zod boundary + normalized `ApiError` with backend `request_id`), Zustand UI store |
| F2 | Static research shell: glass topic card (Zustand draft, 2000-char counter), disabled submit, empty state, skeleton preview toggle |
| F3 | Mocked submit mutation (fake `task_id`) — **removed in F4** |
| F4 | Real `POST /api/v1/research` mutation → status card; empty-topic validation toast; styled errors with `request_id` |
| F5 | Status polling every 2s until terminal (`refetchInterval`), live SSE event log (`EventSource`, Zod frames, dedupe, reconnect), “Agent running…” shimmer, completion/failure verdict banners with retry |
| F6 | Error boundaries (`app/error.tsx` + `app/global-error.tsx`), reduced-motion support (MotionConfig + CSS), micro-interaction/responsive audit pass |

## Key files

```
src/
  app/
    layout.tsx          fonts, metadata, Providers
    page.tsx            animated gradient backdrop + hero composition
    globals.css         design tokens (CSS vars only) + glass/gradient utils
    error.tsx           route error boundary
    global-error.tsx    root-layout error boundary
  components/
    providers.tsx       ThemeProvider + QueryClientProvider + MotionConfig + Toaster
    theme-toggle.tsx    sun/moon crossfade toggle
    site-header.tsx     sticky glass header
    hero.tsx            headline, sample-topic chips, health ping card, agent cards
    research/
      research-panel.tsx    submit form + polling/SSE orchestration + retry surfaces
      task-status-card.tsx  submitting spinner + task projection card
      agent-event-log.tsx   live event log, connection badge, reconnect, run banners
      report-states.tsx     empty state + report skeleton (loading preview)
    ui/                 shadcn-style button/card/badge/textarea/label/skeleton
    error-fallback.tsx  shared error-boundary fallback UI
  lib/
    api/client.ts       typed fetch client (ApiError normalization)
    api/schemas.ts      Zod boundary schemas (health, research, events, error envelope)
    api/use-agent-events.ts  EventSource hook (dedupe, reconnect)
    query-keys.ts       TanStack key factories (healthKeys, researchKeys)
    stores/ui-store.ts  Zustand UI state (topic draft)
    utils.ts            cn() class helper
```

## Backend contract used

- `GET /healthz` (+ hidden `/health` alias), `GET /readyz`
- `POST /api/v1/research` → `202 {task_id}`; `GET /api/v1/research/{id}`
- `GET /api/v1/research/{id}/events` → SSE frames
  (`event: <type>`, `id:`, `data: {agent event JSON}`, `: heartbeat`)

Errors everywhere use the uniform envelope
`{error:{code,message,request_id}}` — toasts and inline alerts surface
the `request_id`. No `console.log` in `src/`; async surfaces always have
loading / error / empty / success states.

## Notes

- SSE uses one shared backend consumer group: a second tab on an already
  finished task may not replay events (status polling still shows the
  verdict). Per-connection consumer groups are a backend follow-up.
- Reduced motion: `prefers-reduced-motion` disables gradient pan/float
  animations and Framer Motion transforms via `MotionConfig`.
