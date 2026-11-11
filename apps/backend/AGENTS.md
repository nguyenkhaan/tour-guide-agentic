# Backend Agent Guide

This guide applies to `apps/backend/` and supplements the repository-level `AGENTS.md`.

## Runtime and Commands

- Use Python 3.12, `pyproject.toml`, and the committed `uv.lock`.
- Run the API from `apps/backend/` with `uv run python main.py`.
- Run the current backend suite with `uv run python -m unittest discover -s tests -v`.
- These are verified component commands, not the final root-level D-12 contract. Re-run them after relevant changes.

## Architecture

- Application endpoints use the `/api` prefix. The documented liveness contract is `GET /api/health/liveness` returning `{ "status": "ok", "message": "Cloudian 💙 Cloud" }` without authentication.
- The six graded use cases are agentic evaluation slices, not the complete backend surface. Implement every approved application capability through a real FastAPI route/DTO/service/persistence flow even when it has no UC number.
- FastAPI owns self-managed registration, login, refresh/logout, JWT issuance and verification. Supabase is PostgreSQL only; do not use Supabase Auth or `auth.uid()` as the application identity source.
- Put all agentic code in the `src/agentic/` package: LangGraph graphs and nodes in `src/agentic/workflows/`, graph state schemas in `src/agentic/state/`, LangChain model factory in `src/agentic/model/`, agent tools in `src/agentic/tools/`, skills in `src/agentic/skills/`, and trace in `src/agentic/trace/`. Keep it in this backend deployment; do not introduce a top-level `ai/` service.
- Only agentic/model workflows go through LangGraph. Authentication, CRUD, permission checks, deterministic validators, approval gates, retention and audit remain ordinary FastAPI/service code.
- Put HTTP routing and auth dependencies in `src/api/routes/`, Pydantic request/response DTOs in `src/api/dtos/`, SQLAlchemy mappings in `src/models/`, business logic in `src/services/`, agentic orchestration in `src/agentic/`, agent tools and their HTTP client in `src/agentic/tools/`, the Qdrant connection in `src/core/qdrant.py`, mock/fault-injection fixtures in `src/modules/mocks/`, configuration in `src/core/setting.py`, and session setup in `src/db.py`.
- Use explicit API DTO names such as `CreateTripRequest` and `TripProfileResponse`. Persistence classes end in `Model`. Never return a SQLAlchemy model from an endpoint.
- Do not add a domain or repository layer. Services and workflows receive the request-scoped `AsyncSession` and query directly.
- `get_db()` creates and closes one `AsyncSession` per request. Never share a global session or keep a transaction open while waiting for user input.
- Keep deterministic validation, citation checks, permission checks, and approval gates in code rather than delegating them to a model.

## Authentication and Data Isolation

- Validate the JWT and use `sub` as the immutable `user_id` for authorization.
- Do not accept ownership from request bodies or query parameters. Apply owner filters to every state, memory, trace, and approval operation.
- Validate `destination_id` through the registry and include it in database queries, RAG filters, cache keys, traces, and eval records.
- Use versioned state updates, bounded workflow loops, transactions, and idempotency keys for write operations.

## External Services and Secrets

- Secrets belong only in backend environment variables or the CI secret store. Keep `.env.example` value-free.
- External calls use an allowlist, typed input/output, a 10-second timeout, at most one transient retry, and explicit error codes such as `timeout`, `unavailable`, `invalid_data`, `permission_denied`, and `conflict`.
- Send only public licensed corpus data or redacted inputs to Qdrant, the embedding API and the configured LangChain model provider; remove personal data, precise coordinates, health data, tokens, and private memory first.
- Preserve old state on tool failure. Never replace missing data with zero, an empty string, or a plausible guess.

## Tests and Completion

- Add unit tests for DTOs, validators, permissions, and pure logic; add integration tests for route-service-workflow-tool-state boundaries.
- Override `get_db()` with an isolated session in database tests. Unit tests must not call shared cloud services.
- Test authentication failure, cross-user access, cross-destination access, rollback/conflict behavior, and approval rejection where applicable.
- For API changes, verify response DTOs, the shared error envelope, OpenAPI, and contract tests together.
- Do not report completion without fresh test output. Run the relevant eval set when workflow, RAG, safety, or user-visible agent behavior changes.
