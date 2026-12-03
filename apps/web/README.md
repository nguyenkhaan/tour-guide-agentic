# Tour Guide Agent — Eval Admin Dashboard (`apps/web`)

Standalone React + TypeScript + Vite web application for running and monitoring agent evaluation suites (`Eval Control`).

## Commands

Run from `apps/web/`:

```bash
bun install
bun run dev        # http://localhost:5173 (proxies /api -> http://127.0.0.1:4000)
bun run typecheck  # tsc --noEmit
bun run build      # production bundle in dist/
bun run preview    # preview production build
```

## Configuration

Copy `.env.example` to `.env` if you need to point to a non-default backend:

- `VITE_API_PROXY_TARGET` (default `http://127.0.0.1:4000`): backend target used by the Vite dev server proxy for `/api/*`.
- `VITE_API_BASE_URL` (default empty): optional explicit backend origin for production builds.
