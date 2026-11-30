# PS3.1.6 T10 — Observed workflow boundary evidence

Date: 2026-11-30. Scope: issue #64 T10, offline runtime evidence for both
`da-lat` and `nha-trang`. This report does **not** certify six complete use cases,
the full eval runner, provider quality, or mobile end-to-end behavior.

Latest API/PostgreSQL/Playwright results and the acceptance matrix are recorded in
[the acceptance report](PS3.1.6-acceptance.md). Artifacts below were regenerated
from a successful ten-test execution on 2026-11-30.

## What runs

`apps/backend/tests/test_trace_workflow_evidence.py` invokes the existing production
services and compiled LangGraph implementations. Models, external weather/routing,
retrieval results, checkpoint storage and SQL sessions are synthetic boundaries.
Catalog reads, model-call instrumentation, tool registry, skill runner, validators,
reviewer orchestration, memory service and booking service execute real code.
No test constructs a `TraceEvent` or substitutes a graph/node result.

The ten test methods cover both destinations:

| Boundary | Observed behavior and conditional evidence |
| --- | --- |
| UC-01 | `TripProfileService._intake` → trip graph → intake graph → real LangChain generator; plan, ask-user and unsupported routes. Requires actual model, schema-validation and route events. Unsupported input uses an unbound destination context. Synthetic email/coordinates are absent from model input and emitted trace. |
| UC-02 | Real planner, catalog tools, skill runner and deterministic validator. A deliberately overlapping draft is revised to a non-invalid result within four rounds. Separate first-draft-success execution passes the collector. Checks skill-parent references on tool calls, permissions, safe arguments/results, destination namespaces and validator count. |
| UC-03 | Real narration graph consumes synthetic retrieval evidence and structured generation/checker responses. Local evidence produces server-built citations; empty and foreign-destination evidence produce no answer without model calls. Citation validation is required only on the answered path. |
| UC-04, checkpoint/resume | Real checkpoint helper saves through an in-memory checkpoint boundary. The saved state is serialized and reloaded, then the real trip graph resumes its pending decision twice, preserving completed slots and the original input without additional writes. Incident alternative generation/application remains deferred under D-25. |
| UC-06 | Real planner, PlannerReviewAdapter and planning-review graph converge over two rounds: an unpriced POI produces reviewer findings, then revision selects a catalog POI with verified price. All three reviewer nodes run in both rounds. Coordinator validate/review/revise/finish now emit duration, round and coded failures. Separate timeout coverage leaves the failed reviewer missing rather than approved. |
| UC-07 | Real proposal service binds an explicit user confirmation; the registry invokes authorized memory_write. A distinct run/trip then invokes memory_read and receives the saved pace. Separate tests cover owner/destination/expiry, consented private records and denied reviewer writes. SQL and model boundaries remain synthetic; this does not certify the complete memory UI or planner personalization. |
| Mock booking | Real `BookingService`, `TripService` and `DatabaseTraceSink` execute confirm/cancel using a SQL boundary double. A missing approval-state binding is rejected before success emission. Each successful action emits an actual approval decision and persists the resulting mock state. PostgreSQL approval/CAS enforcement is outside this double's guarantees. |

The central trip graph is separately tested for its existing `incident`, `narrate`
and `approval` unavailable paths. An unavailable central route does not imply that
the separately implemented narration or booking service is absent.

## Evidence validation

Requirements are stated from each exercised boundary, independently of emitted
events. `ExecutionEvidence` validates the original runtime events, with matching
run/trip/owner/destination, before any export. Each checked scope removes each
required event in turn and verifies `incomplete` plus the corresponding
`missing_event:<type>:<node>` diagnostic. The original event list is restored for
export; the deliberately incomplete list is never presented as successful evidence.

Correlation, unique event IDs, parent existence, timestamps, duration, destination
namespaces and absence of synthetic private markers are checked directly. Fake
models have no provider usage: model events must say `token_source=unavailable`
and leave usage counts null. These tests do not measure actual model tokens/cost.

The collector's `complete` result means the explicitly required boundary events
are present. It is not the product's use-case Definition of Done.

## Observed artifacts

Files are new structural exports produced from successful local test-suite runs
through `ExecutionEvidence.export`. Existing historical traces were not overwritten.
Each row retains the actual event/run/trip/parent identifiers, timestamp, duration,
destination, node, event type and status, with synthetic case/version markers.
Owner, payload, prompts, answers, health content and approval identifiers are not
exported. Full payload checks occur in memory; structural JSONL alone cannot
re-run all payload-specific requirements.

| Scope | Đà Lạt | Nha Trang | Interpretation |
| --- | --- | --- | --- |
| UC-01 | [6 events](../traces/PS3.1.6-UC01-da-lat.jsonl) | [6 events](../traces/PS3.1.6-UC01-nha-trang.jsonl) | Intake plan boundary complete |
| UC-02 | [86 events](../traces/PS3.1.6-UC02-da-lat.jsonl) | [87 events](../traces/PS3.1.6-UC02-nha-trang.jsonl) | First-draft planner boundary complete |
| UC-02 repair | [91 events](../traces/PS3.1.6-UC02-repair-da-lat.jsonl) | [93 events](../traces/PS3.1.6-UC02-repair-nha-trang.jsonl) | Planner revises successfully; collector complete with invalid_data and round metadata |
| UC-03 | [4 events](../traces/PS3.1.6-UC03-da-lat.jsonl) | [4 events](../traces/PS3.1.6-UC03-nha-trang.jsonl) | Retrieval/generation/citation boundary complete |
| UC-04 checkpoint/resume | [5 events](../traces/PS3.1.6-UC04-da-lat.jsonl) | [5 events](../traces/PS3.1.6-UC04-nha-trang.jsonl) | Checkpoint and two resumes of serialized saved pending state |
| UC-06 | [15 events](../traces/PS3.1.6-UC06-da-lat.jsonl) | [15 events](../traces/PS3.1.6-UC06-nha-trang.jsonl) | One complete three-reviewer boundary; not two-round planner/reviewer convergence |
| UC-06 convergence | [128 events](../traces/PS3.1.6-UC06-convergence-da-lat.jsonl) | [128 events](../traces/PS3.1.6-UC06-convergence-nha-trang.jsonl) | Two rounds with real validation, revision and three reviewers per round |
| UC-07 read/isolation | [1 event](../traces/PS3.1.6-UC07-da-lat.jsonl) | [1 event](../traces/PS3.1.6-UC07-nha-trang.jsonl) | Authorized private-safe memory-read boundary |
| UC-07 confirmed write | [1 event](../traces/PS3.1.6-UC07-write-da-lat.jsonl) | [1 event](../traces/PS3.1.6-UC07-write-nha-trang.jsonl) | User confirmation binds the production write capability |
| UC-07 next trip | [1 event](../traces/PS3.1.6-UC07-next-trip-da-lat.jsonl) | [1 event](../traces/PS3.1.6-UC07-next-trip-nha-trang.jsonl) | Different trip/run reads the previously saved pace |
| Booking confirm | [1 event](../traces/PS3.1.6-BOOKING-confirmed-da-lat.jsonl) | [1 event](../traces/PS3.1.6-BOOKING-confirmed-nha-trang.jsonl) | Successful mock confirmation |
| Booking cancel | [1 event](../traces/PS3.1.6-BOOKING-cancelled-da-lat.jsonl) | [1 event](../traces/PS3.1.6-BOOKING-cancelled-nha-trang.jsonl) | Successful mock cancellation |

Booking creates a fresh run inside each persisted action. Tests check the expected
owner/trip/destination and use the observed action run ID for collector validation;
they cannot demonstrate correlation to an upstream caller run that is not supplied.

The test module exposes `OBSERVED_TRACES` after executing its suite in the same
Python process. Artifact creation was a transient driver that ran that suite,
required a successful result, called the shared structural exporter, scanned all
rows for synthetic private markers and excluded `user_id`/`payload`, then wrote
the `PS3.1.6-*` artifacts. Ordinary test runs do not write files.

## Current instrumentation and remaining limits

The planner now emits invalid_data on invalid validation, and model/validator
events carry planner round. Narration retrieval emits read permission and safe
argument/result summaries. The collector checks these fields independently of
business output. Both repaired planner traces pass completeness without patched
or fabricated events. Free-text references are pseudonymized by the shared filter;
known rule codes and short numbered slot labels retain their public form.

Remaining limits:
- `apps/backend/src/modules/booking/booking_service.py` emits approval action/rule
  with a new local run, without a safe approval reference. Linking to an upstream
  run/reference would require an explicit design decision and any dependent trace
  schema/filter changes; this test does not claim that linkage.

**Unimplemented workflow:** `apps/backend/src/agentic/workflows/trip/graph.py`
still routes incident to the unavailable node. There is no incident generation →
validated options → selected-option application in the tested path. Existing
checkpoint/resume helpers cannot supply a successful full UC-04 trace. Generating
such a trace by inventing incident or approval events would misrepresent execution.
Compaction helpers were inspected but their integration into a full incident run
is not demonstrated by this module.

**Runner coverage:** the existing runner
does not execute UC-02/03/04/06/07, booking or resume workflows. These direct runtime
tests supply bounded evidence for implemented paths; they do not turn those runner
cases into end-to-end evaluation support or satisfy their quality thresholds.

## Validation and handoff

Executed from `apps/backend` using the existing locked environment:

```text
uv run --locked python -m unittest tests.test_trace_workflow_evidence -v
uv run --locked ruff format --check tests/test_trace_workflow_evidence.py
uv run --locked ruff check tests/test_trace_workflow_evidence.py
uv run --locked mypy --explicit-package-bases src
```

Latest same-process suite/export driver: **10 tests passed**. The orchestration
suite separately passes six tests, including invalid validation, revision timeout,
unexpected exception and cancellation; private exception text is absent from trace.
Ruff format/check passed; mypy reported no issues in 262 source files. The driver
saved **24 JSONL files containing 683 observed events** across both destinations.
The earlier module runs exposed fixture mistakes that were fixed before the
successful final run; no production event was fabricated or repaired by the tests.

The default uv cache was inaccessible in the sandbox; commands used a temporary
`UV_CACHE_DIR`. No configuration values or `.env` contents were read or printed.

This suite is in the CI module list. PostgreSQL, HTTP integration, Playwright and
cron metadata were subsequently checked separately; see the acceptance report.
Live providers and complete business eval coverage remain outside this suite.
