# Backend Agent Guide

Applies to `apps/backend/`. Extends the root `AGENTS.md`; every rule there still applies.

## 1. Layout

```text
apps/backend/
├── main.py                      # uvicorn entry point (port 4000)
├── pyproject.toml, uv.lock      # Python 3.12 dependencies (locked)
├── .env.example                 # variable names only; real values in .env (never committed)
├── migrations/                  # versioned SQL: NNNN_name.sql + NNNN_name.down.sql, README
├── scripts/                     # operational CLIs (see Commands)
├── src/
│   ├── app.py                   # FastAPI app, routers, error envelope, CORS
│   ├── db.py                    # async engine, session factory, get_db() (one AsyncSession per request)
│   ├── error_models.py          # shared HTTP error envelope {path, timestamp, detail}
│   ├── core/
│   │   ├── setting.py           # all environment configuration (incl. AGENT_*, SUPPORTED_PROVIDERS)
│   │   ├── qdrant.py            # Qdrant client factory and redacted health check
│   │   └── migrations.py        # migration runner used by scripts/migrate.py
│   ├── shared/                 # shared Pydantic DTOs for profiles, itineraries, weather and state
│   ├── middlewares/             # auth_middleware (access JWT → AuthenticatedUser), role_middleware(*roles)
│   ├── modules/
│   │   ├── auth/                # self-managed stateless JWT auth: router, service, dependency, DTOs; JWT sub → user_id
│   │   ├── trip/                # trip router, DTOs, CRUD and itinerary planning services
│   │   ├── trip_profile/        # profile intake, clarification and suggestions
│   │   ├── destination/         # destination catalog, POIs and routing endpoints
│   │   └── mocks/               # mock weather/booking router + fixture registry for fault injection and evals
│   ├── models/                  # SQLAlchemy mappings (classes end in Model)
│   ├── services/                # deterministic business services (DestinationRegistry, retention)
│   └── agentic/                 # everything agentic, inside this deployment
│       ├── model/               # LangChain multi-provider factory, config, structured-output parsing
│       ├── runtime/             # AuthenticatedRunContext, AgentRuntime, error mapping, model_call helper
│       ├── state/               # LangGraph state schemas per workflow
│       ├── workflows/
│       │   ├── harness/         # P1 harness graph: load_skill → prepare_facts → generate_result
│       │   └── intake/          # UC-01 graph: extract_profile ⇄ repair → route_profile
│       ├── tools/               # read-only POI, hours, restrictions, weather and routing tools; shared HTTP client, registry
│       ├── skills/              # skill registry (allowlist + checker) and runner
│       ├── trace/               # trace events, payload allowlist, recorder, database sink
│       └── memory/              # UC-07 snapshots and private planning policy; trip-only data stays in RAM
└── tests/                       # unit tests (offline); tests/integration/ needs TEST_DATABASE_URL
```

## 2. Layering rules

- Routes handle HTTP and auth dependencies only; services hold business logic; agentic workflows hold model orchestration. No domain or repository layer: services and workflows receive the request-scoped `AsyncSession` and query directly.
- `src/modules/` contains application business modules. Each module has exactly four files: `<module>_service.py` (a class that implements business rules), `<module>_dto.py` (request DTO classes), `<module>_router.py` (the FastAPI `APIRouter`), and `<module>_dependency.py` (dependency-injection providers). Keep module-specific code inside its module rather than scattering it across shared folders.
- Name DTOs explicitly (`CreateTripRequest`, `TripProfileResponse`); persistence classes end in `Model`. Never return a SQLAlchemy model from an endpoint.
- `get_db()` opens and closes one session per request. Never share a global session or hold a transaction open while waiting for user input or a LangGraph interrupt.
- FastAPI owns registration, login, refresh/logout, JWT issuance and verification. Auth is stateless: access tokens are signed with `ACCESS_SECRET`, refresh tokens with `REFRESH_SECRET`, both carry `jti`; no server-side session lookup. Supabase is PostgreSQL only; never use Supabase Auth or `auth.uid()` as identity.
- Schema changes are new migration pairs (`.sql` + `.down.sql`); never edit an applied migration. Shared schema/DTO changes are reviewed by the shared-contract owner and the affected UC owner (D-10).

## 3. Agentic rules (`src/agentic/`)

- Only model/agent workflows run through LangGraph. Authentication, CRUD, permission checks, validators, approval gates, retention and audit stay ordinary service code.
- Graphs are fixed and bounded: explicit nodes and edges, loop limits from the spec (≤ 2 schema repairs, ≤ 4 planner rounds, ≤ 2 review rounds). Graph state holds serializable public facts only: never a session, API key, raw prompt, raw provider payload or raw model output.
- Build one `AgentRuntime` per request with `create_agent_runtime(context=..., session=...)`. `AuthenticatedRunContext` carries `user_id` (from JWT `sub`), `trip_id`, `run_id`, `destination_id` and `actor`; it is never built from client input.
- Tools come from `AgentToolRegistry.for_context(context)`. The agent-visible argument schema never contains `user_id`, actor or approval fields; the server injects identity and destination/trip scope and validates tool output.
  Reads are allowlisted; booking/memory writes require their server-bound user approvals.
  Reviewers never get write, booking or memory-write tools.
- Narrow unpinned exception (ADR `docs/adr/20261214-unpinned-chatbot-tools-and-assistant-integration.md`): only when `actor="chatbot"` and `context.destination_id is None`, tool schemas may expose `destination_id`, validated against enabled `DestinationRegistry` IDs, or a `trip_id` for `adjust_itinerary`, verified against the JWT owner through `TripService`.
  Every call still builds a single-destination `AuthenticatedRunContext` before any skill, workflow, RAG or trace work, and rejects any cross-destination output.
  Pinned chatbots and all other actors keep `destination_id` out of their schemas.
- Call models only through `LangChainModelFactory` (or `runtime.model`) and `invoke_structured_model(...)`. Never import a provider SDK in a workflow. Output is a Pydantic schema; invalid output becomes `ToolError("invalid_data")`, never a guessed value.
- Provider, model and key come from `.env` only (`AGENT_MODEL_PROVIDER` ∈ `SUPPORTED_PROVIDERS`, `AGENT_MODEL`, `AGENT_API_KEY`). Switching provider/model must not require code changes. `openrouter/free` and other routers are dev-only; eval/release runs pin one model slug and record it.
- Retry and timeout: SDK retries are disabled; `with_transient_retry` retries at most `AGENT_MAX_RETRIES` (0 or 1) times and only for timeout, connection, 429 or 5xx; each attempt is cut at `AGENT_TIMEOUT_MS`. Approved UC-03 exception: only detailed narration generation uses a factory copy with a minimum 30-second attempt timeout; short narration/checker, tokens/retries and the 180-second job deadline stay unchanged.
- Trace every model, tool and skill call through `TraceRecorder`; payloads pass the `TracePayload` allowlist. Denied tools/skills record a `guardrail` event. The database sink never commits; the caller owns the transaction.
- Skills are loaded only through `SkillRegistry` from `skills/` (allowlist + section/executable-content checker).

## 4. Authentication and data isolation

- Get `user_id` only from `auth_middleware` (`src/middlewares/auth_middleware.py`, validated access JWT `sub`) and pass it into services and `AuthenticatedRunContext`; DTOs never carry an owner field.
- Protect role-restricted routes with `Depends(role_middleware(UserRole.ADMIN, UserRole.OPERATOR, ...))`; it allows the request when the JWT `role` claim matches at least one listed role, otherwise `403`.
- Validate `destination_id` through `DestinationRegistry` and include it in every query, RAG filter, cache key, trace and eval record. Apply owner filters to every state, memory, trace and approval operation.
- Use versioned state updates, transactions and idempotency keys for writes. On tool failure, keep the previous state.

## 5. External services and configuration

- Allowed callers: only this backend calls Supabase, the model provider, Gemini embeddings, Qdrant, Open-Meteo and openrouteservice. HTTP tools use the endpoint allowlist in `src/agentic/tools/shared/http_client.py`, a 10-second timeout and at most one transient retry, with error codes `timeout`, `unavailable`, `not_found`, `invalid_data`, `permission_denied`, `conflict`, `approval_required`.
- Send only public licensed data or redacted inputs to the model provider, embedding API and Qdrant: no personal data, precise coordinates, health data, tokens or private memory.
- Environment variables (names only; see `.env.example`): `APP_ENV`, `DATABASE_URL`, `TEST_DATABASE_URL`, `TEST_DB_SCHEMA`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `ACCESS_SECRET`, `REFRESH_SECRET`, `JWT_ALGORITHM`, `CORS_ALLOWED_ORIGINS`, `GEMINI_API_KEY` (embeddings only), `QDRANT_URL`, `QDRANT_API_KEY`, `RAG_RETRIEVAL_MODE`, `ORS_API_KEY`, `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`, `AGENT_TIMEOUT_MS`, `AGENT_MAX_RETRIES`, `AGENT_TEMPERATURE`, `AGENT_MAX_OUTPUT_TOKENS`, `AGENT_CONTEXT_WINDOW_TOKENS` (context compaction, D-13), `SUPPORTED_PROVIDERS`. Add new names to `src/core/setting.py` and `.env.example` together.

`RAG_RETRIEVAL_MODE` accepts `dense` (default), `hybrid_bm25_rrf`, or `hybrid_bm25_rrf_rerank`. The third mode requires the optional `rerank-gpu` environment, pinned model cache and compatible CUDA GPU; no CPU or hybrid fallback.

## 6. Commands

Run from `apps/backend/`.

| Purpose | Command |
| --- | --- |
| Install | `uv sync --locked` |
| Optional UC-03 CUDA reranker | `uv sync --locked --extra rerank-gpu` |
| Prepare pinned reranker cache and validate CUDA | `uv run --locked --extra rerank-gpu python -m scripts.prepare_reranker --download` |
| Format (check / fix) | `uv run --locked ruff format --check .` · `uv run --locked ruff format .` |
| Lint (check / fix) | `uv run --locked ruff check .` · `uv run --locked ruff check --fix .` |
| Type check | `uv run --locked mypy --explicit-package-bases src` |
| Unit tests | `uv run --locked python -m unittest discover -s tests -v` |
| One test module | `uv run --locked python -m unittest tests.test_agentic_harness_graph -v` |
| Integration tests (isolated Supabase schema) | `uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v` |
| Start API (`http://127.0.0.1:4000`, liveness `GET /api/health/liveness`) | `uv run python main.py` |
| Refresh sourced travel matrix for one destination (requires `ORS_API_KEY`) | `uv run --locked python scripts/build_travel_matrix.py --destination <destination_id>` |
| Harness smoke with real model and tools (needs `AGENT_API_KEY`) | `uv run python scripts/smoke_harness.py [--destination da-lat] [--date YYYY-MM-DD]` |
| Migrations | `uv run python scripts/migrate.py status` · `upgrade [--target NNNN_name]` · `downgrade --steps 1` |
| Connectivity checks | `uv run python scripts/check_db.py` · `uv run python scripts/check_qdrant.py` |
| Create/upgrade isolated test schema and role (keeps the shared password; `--rotate-password` issues a new one) | `uv run python scripts/setup_test_db.py` |
| Retention purge | `uv run python scripts/run_retention.py` |
| Export OpenAPI for mobile | `uv run python scripts/export_openapi.py ../mobile/openapi.json` (normally via `bun run api:generate`) |

Before claiming completion run format check, lint, mypy and unit tests; the CI list lives in `../../scripts/run-ci.sh`. A new test module must also be added there.

## 7. Tests and completion

- Unit tests cover DTOs, validators, permissions and pure logic; integration tests cover route → service → workflow → tool → state boundaries.
- Unit tests never call shared cloud services: use fakes for the model (`RunnableLambda`), tools and trace sink. Database tests override `get_db()` with an isolated session.
- Test authentication failure, cross-user access, cross-destination access, rollback/conflict and approval rejection wherever they apply.
- For API changes verify response DTOs, the error envelope, OpenAPI and contract tests together, then regenerate the mobile client.
- Use obviously fake values in tests through named constants (for example `SYNTHETIC_MODEL_CREDENTIAL`); a literal assigned to `*_API_KEY`, `*_SECRET_KEY` or `*_TOKEN` fails `check-secrets.sh`.
- Report completion only with fresh test output. Run the relevant eval set or `scripts/smoke_harness.py` when workflow, RAG, safety or user-visible agent behaviour changes.
