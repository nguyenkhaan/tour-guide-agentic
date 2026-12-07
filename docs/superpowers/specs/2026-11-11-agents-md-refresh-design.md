# AGENTS.md refresh — design

## Intent

AI agents opening the repository must learn, from `AGENTS.md` alone, where code lives, which commands are verified, and which business/safety rules are non-negotiable. The current files are stale after the `src/agentic/` refactor: root claims D-12 is `N/A`, lists removed backend folders, omits `scripts/`, and mobile has no guide at all.

## Goals

- Root, backend and mobile guides describe the folder layout that exists on 2026-11-11.
- Every command listed is one recorded in D-12 (`docs/product/decisions.md`) or a backend/mobile command already verified in this session.
- Business and safety invariants from `docs/` stay intact and appear in exactly one file.
- Written in English.

## Non-goals

- No change to product scope, providers, thresholds, retention or permissions.
- No change to `docs/` sources of truth, README files, CI scripts or code.
- `docker-compose.yaml` (unrelated bookstore services) is not documented.

## Approach (chosen: A — layered)

| Option | Trade-off | Decision |
| --- | --- | --- |
| A. Root = shared invariants + repo map + D-12 commands; child files = app-specific rules | Agent reads two files; no duplication | **Chosen** |
| B. Everything in root; children are pointers | One long file, mixed concerns, drift risk | Rejected |
| C. Root is an index; rules live in children | Invariants duplicated; `data/`, `evals/`, `docs/` work has no rules | Rejected |

## Content plan

**Root `AGENTS.md`**
1. How to use these guides (root + nearest child; child extends root).
2. Read-before-change path and source-of-truth order (`docs/CONTENT.md`, conflict order).
3. Fixed scope: six graded UCs as slices of a full app, `da-lat`/`nha-trang` via registry, stack (Python 3.12/FastAPI/uv, Expo/RN/TypeScript/Bun 1.3.14, Supabase Postgres, Qdrant, LangGraph + LangChain multi-provider, Gemini Embedding 2 for RAG only).
4. Repository map: `apps/backend`, `apps/mobile`, `data`, `docs` (key subfolders), `evals` (fixtures + isolated gold), `mocks` (README only; code in backend `src/modules/mocks/`), `scripts` (check-secrets, run-ci, run-dev, run_eval, validate_sources), `skills`, `docs/traces`.
5. Non-negotiable rules: ownership from JWT `sub`, `destination_id` everywhere, no invented facts, booking approval binding, untrusted input, read-only reviewers, secrets/redaction, only FastAPI calls external services.
6. API contract workflow (backend DTO → OpenAPI → `bun run api:generate` → contract tests together).
7. Commands table from D-12 (root, backend, mobile) plus rule: add a command only after it runs, then update D-12/spec/README.
8. Change and verification rules; decision-change process.

**`apps/backend/AGENTS.md`**: real `src/` tree (`agentic/{model,runtime,state,workflows/{harness,intake},tools,skills,trace,memory}`, `api/{routes,dtos}`, `core/{setting,qdrant,migrations}.py`, `models/`, `services/`, `modules/{auth,mocks}`, `db.py`, `app.py`), `migrations/`, `scripts/`, `tests/`; layering rules; agentic rules (graphs fixed/bounded, tools context-bound, model via `.env` only, structured output + Pydantic, transient-only retry, trace allowlist, guardrail events); auth/isolation; external services; env vars (names only); commands incl. `scripts/smoke_harness.py`; tests and completion.

**`apps/mobile/AGENTS.md`** (new): `src/` tree (`api/client`, `api/generated` (do not edit), `features/<feature>/`, `components`, `theme`, `config/environment.ts`), `tests/`; rules: every screen calls FastAPI through the generated client only, no provider/database calls or secrets, tokens in memory only, only `EXPO_PUBLIC_API_BASE_URL` in `.env`, required UI states and status mapping (401 → unauthorized, 409 → conflict), no exact-coordinate persistence, dependency policy from `SECURITY.md`; commands from `package.json`.

## Builder's calls (mine)

- Commands are copied from D-12 and `package.json` scripts; the long backend unit-test list is referenced via `./scripts/run-ci.sh` and a `discover` form rather than duplicated in three places.
- Stale statements are removed, not kept as history.
