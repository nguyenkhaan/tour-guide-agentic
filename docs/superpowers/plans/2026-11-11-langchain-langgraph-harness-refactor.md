# LangChain/LangGraph Harness Refactor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:executing-plans` to implement this plan phase-by-phase. Every executable change follows test-first: an agent writes the failing test, the human partner writes production code, then the agent verifies the relevant suite is green.

**Goal:** Replace the legacy P1 Harness with a provider-configurable LangChain + LangGraph implementation, while preserving the project's FastAPI, database, safety, destination-isolation, skill, and trace contracts.

**Architecture:** All agentic code becomes one package at `apps/backend/src/agentic/`. LangGraph graphs live in `agentic/workflows/`; LangChain provides `ChatOpenRouter`, `StructuredTool`, messages, and structured-output runnables. FastAPI remains the only HTTP boundary; SQLAlchemy/Postgres remain the only persistent state/memory/trace implementation. Graphs receive a request-scoped runtime through closures/dependencies, never a global `AsyncSession` or raw credential in graph state.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy async, Pydantic v2, LangChain Core, `langchain-openrouter`, LangGraph 1.2.20, OpenRouter, Supabase Postgres, `unittest`, uv.

**Spec:** `docs/product/decisions.md`, `docs/product/spec.md`, `docs/design/architecture.md`, `docs/design/contracts.md`, `docs/quality/observability.md`, `docs/use-cases/UC-01-trip-profile.md`, `docs/use-cases/UC-07-memory.md`, and this plan.

## Status at plan creation

- LangGraph `1.2.20` and its transitive `langchain-core==1.7.7` are already locked and import correctly.
- The existing P1 harness is imperative code in `src/workflows/harness.py` and `src/workflows/harness_factory.py`.
- `src/workflows/langgraph/intake.py` contains a partial `StateGraph`, but it calls the legacy `GeminiClient` directly and is not yet connected to an application route/service.
- The current database trace sink is incompatible with the database model: it attempts to insert `event_json` and event types `model/tool/skill`, whereas the approved schema uses `payload` and types such as `model_call/tool_call/skill_call`.
- `tests/test_agentic_model_config.py` is intentionally RED until Phase 1 production files are added. This test was added as the first TDD contract.
- No existing public API route, DTO, mobile generated client, database table, retention period, or destination manifest is changed by this refactor.

## Decisions and documentation prerequisites

1. **OpenRouter replaces Gemini only for text/model generation.** Gemini Embedding 2 and Qdrant remain unchanged for UC-03. Replacing embeddings is a separate decision because it changes vector dimension/model provenance and requires a collection version plus full re-embedding.
2. **OpenRouter is the default model gateway.** `AGENT_MODEL` selects a model slug such as `openrouter/free` or a fixed `provider/model` slug. Switching models within OpenRouter must require only `.env` changes.
3. **A new direct provider later requires one adapter, not workflow changes.** `AgentModelProvider` returns the LangChain `BaseChatModel`-compatible surface used by all graphs. Adding direct Gemini/Anthropic/OpenAI is a contained adapter and dependency addition; changing between arbitrary external providers can never be guaranteed by an API-key change alone.
4. **`openrouter/free` is development/demo only.** It may route different free models on different calls. A release/eval run pins one model that has passed structured-output and tool tests. The project never sends PII, health data, approval IDs, precise coordinates, secrets, or private memory to any model provider.
5. Before production code moves, update D-03 and its dependent architecture/contract/plan/README references to record OpenRouter and the new `src/agentic/` package. Do not rewrite `docs/reports/PS1.1.7-harness.md`; it is historical evidence for the original Gemini implementation.

## Target package layout

```text
apps/backend/src/
├── agentic/
│   ├── __init__.py
│   ├── model/
│   │   ├── config.py              # validated provider/model env configuration
│   │   ├── contract.py            # provider-neutral structured model protocol
│   │   └── factory.py             # LangChain chat-model factory
│   ├── runtime/
│   │   ├── context.py             # authenticated/run context; no secret/session in graph state
│   │   ├── dependencies.py        # request-scoped runtime composition
│   │   └── errors.py              # stable model error mapping
│   ├── tools/
│   │   ├── contracts.py           # agent-visible Pydantic arguments/results
│   │   ├── registry.py            # allowlist, actor permission, context-bound StructuredTool
│   │   ├── poi_search.py
│   │   ├── weather_forecast.py
│   │   └── provider_http_client.py
│   ├── skills/
│   │   ├── registry.py
│   │   └── runner.py
│   ├── memory/
│   │   ├── contracts.py
│   │   └── service.py             # deterministic Postgres access; not LangChain buffer memory
│   ├── trace/
│   │   ├── events.py
│   │   ├── payload_filter.py
│   │   ├── event_recorder.py
│   │   └── database_sink.py
│   └── workflows/
│       ├── shared/
│       ├── harness/
│       │   ├── state.py
│       │   ├── nodes.py
│       │   └── graph.py
│       └── intake/
│           ├── state.py
│           ├── nodes.py
│           └── graph.py
├── api/                            # HTTP routes and public DTOs only
├── models/                         # SQLAlchemy mappings only
├── services/                       # non-agentic deterministic application services
└── db.py
```

`DestinationRegistry` remains a deterministic application service. It must not be moved into an LLM/tool implementation. Likewise, SQLAlchemy models such as `MemoryItemModel`, `TripStateModel`, and `TraceEventModel` remain under `src/models/`.

## Global constraints

- FastAPI is the only caller of OpenRouter, Gemini embeddings, Qdrant, Open-Meteo, openrouteservice, and Supabase.
- Derive `user_id` only from validated JWT `sub`; never accept it from model output, graph state, client body, or tool input.
- Every tool and memory operation uses the run `destination_id`; destination is injected server-side, not selected by the model.
- Use `AsyncSession` created by `get_db()` per request. Do not cache, serialize, or keep it open across LangGraph interruption/human wait.
- Keep authorization, validators, approval gates, retention, transaction commits, and memory writes deterministic FastAPI/service code.
- Do not use LangChain `ConversationBufferMemory` or an in-memory LangGraph checkpointer as durable user memory/state.
- Preserve timeout of 10 seconds and at most one transient retry. The OpenRouter SDK retry must be disabled when the LangChain runnable applies the single application-level retry, preventing nested retry multiplication.
- Tools outside the allowlist and all write/booking/memory-write tools remain unavailable to reviewers.
- Trace never stores raw prompts, raw model output, health data, approval IDs/tokens, secrets, or precise coordinates.
- Do not add a top-level deployed AI service. `src/agentic/` is a Python package inside the existing FastAPI deployment.

## Environment contract

Only `.env.example` is changed in Git; it contains variable names and safe defaults only.

```env
AGENT_MODEL_PROVIDER=openrouter
AGENT_MODEL=openrouter/free
OPENROUTER_API_KEY=
AGENT_TIMEOUT_MS=10000
AGENT_MAX_RETRIES=1
AGENT_TEMPERATURE=0
AGENT_MAX_OUTPUT_TOKENS=1024
```

The user supplies the real key locally/through the CI secret store. `AGENT_MODEL` can change freely within OpenRouter only after the harness structured-output/tool smoke test passes for that model.

## Phase 0 — Record the approved architecture change

**Purpose:** Make documentation the source of truth before moving production code.

1. Update D-03 in `docs/product/decisions.md`: OpenRouter via `langchain-openrouter` is the generation gateway; `AGENT_MODEL` chooses the text model; Gemini Embedding 2 remains D-05.
2. Update `docs/product/spec.md`, `docs/design/architecture.md`, `docs/design/contracts.md`, `docs/plans/README.md`, P1/P2/P3 references, `apps/backend/AGENTS.md`, and `apps/backend/README.md` to name `src/agentic/` as the agentic package.
3. Keep all FastAPI/database trust-boundary rules unchanged. Replace stale source paths (`src/workflows/harness.py`, `src/workflows/langgraph/`) with the target package paths.
4. Add a dated refactor report after verification rather than editing the historical PS1.1.7 report.

**Done when:** all documentation has one provider/path story; no product document still claims Gemini is the text-generation provider or requires LangGraph source only under the old directory.

## Phase 1 — Lock dependencies and establish provider-configurable model factory

**Human owns:** production files. **Agent owns:** `tests/test_agentic_model_config.py` and verification.

1. From `apps/backend`, declare the direct dependencies:

   ```bash
   uv add "langchain-core==1.7.7" "langchain-openrouter>=0.2.8,<0.3"
   uv sync --locked
   ```

   Do not add the unused `langchain` umbrella package. Keep existing `langgraph==1.2.20`.

2. Create `src/agentic/runtime/model_config.py` with immutable `AgentModelConfig` and `get_agent_model_config()`.
   - Permit `provider="openrouter"` in this phase.
   - Require `OPENROUTER_API_KEY` without a fallback/default.
   - Validate model nonblank, `timeout_ms > 0`, `max_retries in {0, 1}`, `0 <= temperature <= 2`, and positive output limit.
3. Create `src/agentic/runtime/model_factory.py` with `OpenRouterModelFactory(config, create_chat=ChatOpenRouter)`.
   - Instantiate `ChatOpenRouter` with model/key/config values.
   - Set SDK `max_retries=0`.
   - Return `chat.with_structured_output(schema, method="json_schema", strict=True, include_raw=True).with_retry(stop_after_attempt=max_retries + 1)`.
   - Do not log the key or return raw provider output from the public interface.
4. Add safe keys to `.env.example`; configure the real key only in local `.env`/secret store.
5. Run:

   ```bash
   cd apps/backend
   uv run --locked python -m unittest tests.test_agentic_model_config -v
   ```

**Done when:** the existing RED test turns green; model/key/timeout/limits come solely from environment; changing `AGENT_MODEL` changes the OpenRouter model without production-code edits.

## Phase 2 — Add common agent runtime, error policy, and correct trace persistence

**Human owns:** production files. **Agent owns:** unit and fake-session trace tests.

1. Define immutable `AuthenticatedRunContext` in `agentic/runtime/context.py` with `user_id`, `agent_session_id?`, `trip_id`, `run_id`, `destination_id`, and actor. It does not contain JWT, API key, raw location, or `AsyncSession`.
2. Add a request-scoped `AgentRuntime` factory. It receives the authenticated context and session from the FastAPI service layer, creates safe dependencies, and binds them into graph node closures. It must never be cached.
3. Replace `services/trace.py` with `agentic/trace/events.py`, `payload_filter.py`, `event_recorder.py`, and `database_sink.py`.
   - Persist `node`, `event_type`, and redacted `payload` into the actual `trace_events` columns.
   - Map calls to schema-approved event types: `model_call`, `tool_call`, `skill_call`, `workflow_step`, or `error`.
   - Retain owner/trip/destination conditions in the insert and never commit internally.
   - Make provider/model names dynamic strings validated as nonblank; do not retain Gemini-only `Literal` types.
4. Add tests for cross-owner rejection, cross-destination rejection, correct columns/event types, zero raw prompt/key/coordinate leakage, and no internal commit.

**Done when:** a fake `AsyncSession` observes an insert using `payload`, and every trace test has the same owner/destination isolation as the database model.

## Phase 3 — Convert tool gateway into context-bound LangChain `StructuredTool`

**Human owns:** production files. **Agent owns:** registry/permission/schema tests.

1. Move P1 tool contracts, POI search, weather forecast, HTTP client, and registry beneath `agentic/tools/` without changing their data validation or weather caching semantics.
2. Split schemas into:
   - internal provider/service inputs that include `destination_id`; and
   - agent-visible `StructuredTool` argument schemas that exclude `destination_id`, `user_id`, actor, `trip_id`, and approval fields.
3. `AgentToolRegistry.for_context(context)` builds a fixed list of `StructuredTool` instances. Each closure injects authenticated destination/actor and validates the output Pydantic model after the handler returns.
4. Preserve allowlist: only `search_poi` and `get_weather_forecast` in P1. Reviewers receive read-only allowed tools only. No arbitrary command, HTTP URL, booking, database-write, or memory-write tool is exposed.
5. Test schema hiding, injected destination, denied unknown tool, reviewer restriction, output validation, weather timeout, and no cross-destination cache/data leak.

**Done when:** model/tool inputs cannot select another destination, and the old harness tests pass through the new registry API.

## Phase 4 — Keep skills declarative and introduce memory boundary correctly

**Human owns:** production files. **Agent owns:** skill/memory contract tests.

1. Move `SkillRegistry` into `agentic/skills/registry.py`; retain the existing allowlist/checker and reject executable content or unlisted files.
2. Add `SkillRunner` that records `skill_call` and delegates only deterministic bounded preparation steps. A skill is not executable Python and cannot expand permissions.
3. Add `agentic/memory/contracts.py` and `service.py` as the future UC-07 boundary:
   - `MemoryReader` queries only active records for authenticated user and `global OR matching destination` scope.
   - A future `MemoryWriter` is called only by deterministic FastAPI consent flow, never a LangChain tool/model call.
   - Expiry/sensitivity/consent continue to use `MemoryItemModel` and existing retention policy.
4. Do not implement extra mobile endpoints in this refactor. UC-07's API/DTO/generated-client vertical slice remains its own phase.
5. Test external skill rejection; test the memory query predicate and ensure a destination-scoped item cannot cross from Đà Lạt to Nha Trang.

**Done when:** a later UC-07 graph has a safe location to read approved memories without granting LLM database-write authority.

## Phase 5 — Replace imperative Harness with a bounded LangGraph graph

**Human owns:** production files. **Agent owns:** `test_harness` migration and graph tests.

1. Create `agentic/workflows/harness/state.py` using a small serializable state: skill name/version, forecast date, public POI IDs, weather availability, result/error metadata. Never put session, API key, prompt, raw weather payload, or raw model output in state.
2. Implement graph nodes in `nodes.py`:
   - `load_skill` verifies allowlist and actor;
   - `prepare_facts` calls the two context-bound tools and marks eligible weather failures unavailable;
   - `generate_technical_result` invokes a Pydantic structured model via `OpenRouterModelFactory` and emits redacted usage trace.
3. `graph.py` compiles a fixed graph `START → load_skill → prepare_facts → generate_technical_result → END`, with explicit error termination. The model does not autonomously choose new tools in this P1 graph.
4. Preserve `requires_planner_validation`; do not introduce itinerary planning, routing, validator loops, booking, or write capabilities.
5. Move/replace `workflows/harness.py` and `harness_factory.py` only after tests demonstrate equivalent success/error traces.
6. Test both destinations, weather transient failure, unlisted skill, reviewer denial, model schema failure, one retry maximum, run/trip/destination correlation, and trace redaction.

**Done when:** the P1 smoke path remains `search_poi → get_weather_forecast → itinerary-planning → model`, now visibly as LangGraph nodes and LangChain calls.

## Phase 6 — Refactor Intake graph to the shared runtime/model surface

**Human owns:** production files. **Agent owns:** intake regression tests.

1. Move `workflows/langgraph/intake.py` and `intake_state.py` into `agentic/workflows/intake/` split into state/nodes/graph modules.
2. The extract node builds redacted `SystemMessage` + `HumanMessage` and calls `OpenRouterModelFactory.structured(TripProfileExtraction)`.
3. Keep every UC-01 rule unchanged: no inferred missing facts; destination registry validation; 1–5 day date rule; traveller limits; unsupported route; at most three clarification questions; two schema-repair attempts; timeout/error never becomes `plan`.
4. Route and validation remain deterministic Python nodes. They do not become a prompt or agent tool.
5. Record node/model/route trace events via the shared recorder, but do not put prompt text in trace.
6. Migrate `tests/test_intake_agent.py` to injected fake structured runnable tests; preserve all existing behavioural assertions and add provider error/schema-repair trace assertions.

**Done when:** Intake has no import of legacy `GeminiClient`, all UC-01 tests pass, and no raw graph state is exposed to mobile.

## Phase 7 — Final package migration, documentation, and regression evidence

**Human owns:** production import moves/removal. **Agent owns:** final test/doc checks and report evidence.

1. Update all imports to `src.agentic.*`; remove old workflow/tool/service modules only after no import references remain. Do not delete test fixtures until their compatible replacement is green.
2. Update `apps/backend/README.md`, docs contracts/architecture/plans, and `.env.example`; leave historical reports intact.
3. Run focused suites after every phase and then the approved backend suite:

   ```bash
   cd apps/backend
   uv run --locked python -m unittest tests.test_harness tests.test_intake_agent tests.test_agentic_model_config -v
   uv run --locked ruff format --check .
   uv run --locked ruff check .
   uv run --locked mypy --explicit-package-bases src
   uv run --locked python -m unittest discover -s tests -v
   ```

4. Run model smoke separately for each pinned candidate. Free-router smoke is development evidence only; release evidence records a fixed model slug and actual usage/latency/error metrics.
5. Add a redacted refactor report with test output summary, model configuration name (not key), two-destination smoke result, known limitations, and no raw trace payload.

**Done when:** all affected tests are green, no legacy Gemini text-generation client remains, the project has one documented agentic package, and the harness remains a P1 preparatory workflow rather than a premature UC-02 planner.

## Review focus

1. A model switch to one without strict JSON Schema/tool capability must fail preflight/smoke rather than silently create invalid profile/plan data.
2. Nested SDK and runnable retries must never produce more than two provider attempts.
3. A model-generated tool argument must not override run destination, actor, owner, trip, or approval binding.
4. A trace insert must use the real schema and reject owner/destination mismatch without silently losing the error event.
5. Free-model routing must not be presented as reproducible evaluation or production evidence.

## Handoff protocol

1. The human partner writes only production code for one phase at a time.
2. The assisting agent adds/adjusts tests first, runs them RED, and provides the acceptance command.
3. The human partner implements the smallest code necessary to turn that phase GREEN.
4. The assisting agent runs focused verification, reports the exact result, then opens the next phase.
5. Do not start a later phase while its prerequisite test suite is red.
