# AGENTS.md Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the stale root and backend `AGENTS.md` files and add `apps/mobile/AGENTS.md`, so an AI agent learns layout, verified commands and non-negotiable rules from them.

**Architecture:** Layered guides (approach A). Root holds shared invariants, the repository map, the D-12 command table and the change process. Each app guide holds only rules, layout and commands specific to that app and states that it extends root.

**Tech Stack:** Markdown only. Facts come from `docs/`, `apps/backend/`, `apps/mobile/package.json`, `scripts/`.

**Spec:** `docs/superpowers/specs/2026-11-11-agents-md-refresh-design.md`

## Global Constraints

- English, imperative voice, no history ("previously…") and no competing versions.
- Every path named must exist; every command must be in D-12 (`docs/product/decisions.md`), `apps/mobile/package.json` scripts, or `apps/backend/scripts/smoke_harness.py`.
- Each rule appears in exactly one file; child files say "extends the root `AGENTS.md`".
- No secret values, only variable names.
- Do not modify `docs/`, README files, scripts or code. Do not commit: the human partner commits.

## Review Focus

1. A path listed in a guide that does not exist (removed `src/workflows/`, `src/tools/`, `src/configs/`, `core/config/`) — Task 4 greps for them.
2. A command that is not verified, e.g. root still saying D-12 is `N/A` — Task 4 greps for `N/A` and cross-checks commands.
3. A rule dropped from the old files (ownership from JWT `sub`, booking approval binding, reviewer read-only, redaction) — Task 4 checks each keyword is present.
4. Mobile guide permitting direct calls to providers/Supabase or persistent token storage — Task 3 states the prohibition; Task 4 greps.
5. A rule duplicated in two files with different wording — Task 4 compares key rules across files.

---

### Task 1: Root `AGENTS.md`

**Files:** Modify: `AGENTS.md` (full rewrite)

Sections, in order:
1. `How to use these guides` — read root, then nearest `apps/*/AGENTS.md`; child extends root; docs win over guides when they conflict, then fix the guide.
2. `Read before changing anything` — `docs/CONTENT.md` path; conflict order `requirement.md` → `product/decisions.md` → `product/spec.md` → `design/` + `use-cases/` → `quality/` → `phase-plan.md`/`plans/` → `meetings/`; plans are intent, not proof.
3. `Fixed scope and stack` — six graded UCs (UC-01/02/03/04/06/07) are slices of a full application; destinations `da-lat`, `nha-trang` via `DestinationRegistry`, never hard-coded; stack line per layer; LangChain multi-provider via `AGENT_*`; Gemini Embedding 2 (768) for RAG only.
4. `Repository map` — tree with one-line responsibility each: `apps/backend`, `apps/mobile`, `data/{destinations,sources,ps1.2.5-seed.yaml}`, `docs/{product,design,use-cases,quality,plans,meetings,reports,traces,superpowers}`, `evals/{fixtures,gold}`, `mocks/` (README; implementation in `apps/backend/src/modules/mocks/`), `scripts/{check-secrets.sh,run-ci.sh,run-dev.sh,run_eval.py,validate_sources.py}`, `skills/itinerary-planning`.
5. `Non-negotiable rules` — identity/ownership, destination isolation, no invented facts, booking approval binding, untrusted input, reviewer read-only, external-service boundary, secrets, redaction.
6. `API contract workflow` — backend DTO + route + tests → OpenAPI → `bun run api:generate` → `bun run api:check-generated` → mobile integration, in one change.
7. `Commands` — table copied from D-12 (root/backend/mobile); backend unit tests via `./scripts/run-ci.sh` or `uv run --locked python -m unittest discover -s tests -v`; add a command only after it runs, then update D-12, `docs/product/spec.md`, root README.
8. `Changing code or decisions` — smallest complete change, lockfiles, focused tests (security/ownership/booking/resume/destination direct tests), completion definition, decision change goes to `decisions.md` first.

- [ ] Step 1: Write the file with the sections above.
- [ ] Step 2: Run `grep -n "N/A\|src/workflows\|src/tools\|core/config" AGENTS.md` — expected: no output.

### Task 2: `apps/backend/AGENTS.md`

**Files:** Modify: `apps/backend/AGENTS.md` (full rewrite)

Sections: scope line; `Layout` (tree of `src/` as it exists: `app.py`, `db.py`, `error_models.py`, `api/{routes,dtos}`, `core/{setting,qdrant,migrations}.py`, `models/`, `services/`, `modules/{auth,mocks}`, `agentic/{model,runtime,state,workflows/{harness,intake},tools/{search_poi,get_weather_forecast,shared},skills,trace,memory}`; plus `migrations/`, `scripts/`, `tests/`, `tests/integration/`); `Layering rules`; `Agentic rules` (fixed bounded graphs, tools built per `AuthenticatedRunContext`, destination injected server-side, model only through `LangChainModelFactory`, structured output + Pydantic re-validation, `with_transient_retry` semantics, trace allowlist and `guardrail`, `create_agent_runtime` per request); `Auth and isolation`; `External services and configuration` (env var names); `Commands` (install, format, lint, mypy, tests, integration, run, smoke harness, migrations/check scripts present in `scripts/`); `Tests and completion`.

- [ ] Step 1: Write the file.
- [ ] Step 2: For every path in the Layout tree run `test -e apps/backend/<path>` — expected: all exist.

### Task 3: `apps/mobile/AGENTS.md`

**Files:** Create: `apps/mobile/AGENTS.md`

Sections: scope line; `Layout` (`App.tsx`, `app.json`, `openapi.json`, `src/api/client/{http,errors,tourGuideApi}.ts`, `src/api/generated/` (generated, never edit), `src/features/<feature>/`, `src/components/`, `src/theme/`, `src/config/environment.ts`, `tests/`); `Rules` (generated client only, backend-first, no direct provider/Supabase/Qdrant calls, no secrets, `EXPO_PUBLIC_API_BASE_URL` only, tokens in memory only, UI states `loading/success/empty/validation_error/unauthorized/conflict/unavailable` with 401→unauthorized and 409→conflict, render `null`/unverified explicitly, location consent and no persisted exact coordinates, dependency policy per `SECURITY.md`); `Commands` (from `package.json`).

- [ ] Step 1: Write the file.
- [ ] Step 2: For every path in the Layout run `test -e apps/mobile/<path>` and confirm every `bun run <script>` exists in `package.json`.

### Task 4: Cross-check

- [ ] Step 1: Grep all three files for removed paths and `N/A` — expected: none.
- [ ] Step 2: Confirm keywords present once across the set: `sub`, `destination_id`, `approval`, `read-only`, `redact`, `generated`.
- [ ] Step 3: Run `./scripts/check-secrets.sh` — expected: exit 0 (no secret-like values introduced).
- [ ] Step 4: Report the diff to the human partner; do not commit.
