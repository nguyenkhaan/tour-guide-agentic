# Non-Blocking Multi-Agent Background Planning in General Chat

- **Status:** `Accepted`
- **Date:** `2026-12-05`
- **Related Spec:** `.pipeline/bg-multi-agent-planning/spec.md` (PR / Feature: `bg-multi-agent-planning` on `feat-chat-plan-creation`)
- **Supersedes:** `NONE` (Extends `docs/product/decisions.md` D-26; aligns with `docs/adr/20261113-planning-map-weather-progress.md` Option C1)

---

> **Update 2026-12-07:** chat proposals now carry exactly one plan (see `docs/product/decisions.md` D-26 update of 07/12/2026). The job manager below still accepts the 1–3 plan DTO shape; destination lanes apply unchanged.

## 1. Context and Problem Statement

General chat plan creation (`intent="auto"`, D-26) currently executes `TripPlanningService.create_draft_plan_for_chat` synchronously inside the approval `NarrationRun` and iterates through approved proposals sequentially.
Because full itinerary planning plus UC-06 three-reviewer validation takes 30 seconds to several minutes, the active `NarrationRun` holds the per-session lock (`409 A reply is already running`), freezes the mobile chat composer, prevents concurrent conversation, and runs independent multi-destination plans one after another.
We need a non-blocking multi-agent background execution model that unlocks general chat immediately after proposal approval, delivers live per-plan progress and `PlanBoardCard` results cleanly into the session, and parallelizes independent destinations without sacrificing same-destination POI de-duplication.

## 2. Decision Drivers

- **Immediate Chat Responsiveness:** Approving a plan proposal must unlock the conversation immediately (`< 1s` post-approval DB commit) so users can keep chatting, asking place Q&A, or negotiating another plan.
- **Correctness & Deterministic Safety Gates:** Single-use proposal approval (`FOR UPDATE`), owner isolation (JWT `sub`), validator/read-only three-reviewer gates, and same-destination POI de-duplication (`must_exclude_poi_ids`) must remain strictly deterministic.
- **Multi-Destination Latency Reduction:** Independent destinations (e.g., `da-lat` + `nha-trang`) should execute concurrently instead of serially without risking SQLAlchemy `AsyncSession` sharing.
- **Cross-Platform Mobile Reliability & Simplicity (YAGNI):** Must work reliably across Expo iOS/Android/Web without adding external queue infrastructure (Redis/Celery), new DB tables, or fragile RN `ReadableStream` SSE.

## 3. Considered Options

1. **Option A (Chosen) - Decoupled In-Process `ChatPlanJobManager` + Destination-Lane Parallelism + REST Polling:**
   Separate foreground chat turns (`NARRATION_RUNS`) from detached background planning jobs (`ChatPlanJobManager`) inside FastAPI, run distinct `destination_id` lanes concurrently with isolated per-plan `AsyncSession`s while keeping same-destination plans sequential, expose owner-scoped REST polling/list/cancel endpoints (`/api/narration/plan-jobs/*`, `/api/narration/sessions/{id}/plan-jobs`), and persist one tagged assistant completion message (`background_plan_delivery: true`) on terminal completion.
   - *Good:* Unlocks chat immediately and reduces multi-destination wall-clock latency through parallel execution.
     Preserves exact same-destination POI de-duplication, survives mobile navigation via session job listing, adds no DB migrations or infrastructure, and aligns with D-26 and ADR `20261113` Option C1.
   - *Bad:* In-process job status is lost on FastAPI server restart (mitigated by explicit client 404 handling without auto re-POST, matching D-26; already-committed draft trips remain durable in PostgreSQL).
2. **Option B (Rejected) - Database-Backed Persistent Job Queue or External Worker (Celery/Redis):**
   Add new PostgreSQL job tables or an external message broker and separate worker process.
   - *Good:* Job status survives backend process restarts and scales across multiple API replicas.
   - *Rejected because:* Violates D-19 (single FastAPI deployable, no separate AI worker service), D-26 ("chỉ giữ trong process, không thêm schema lưu trữ"), and adds unnecessary operational complexity for the bounded scope.
3. **Option C (Rejected) - Server-Sent Events (SSE) or WebSockets Over `NarrationRun`:**
   Stream background planning updates over a persistent SSE/WebSocket connection.
   - *Good:* Sub-second push delivery without periodic polling.
   - *Rejected because:* Explicitly rejected in ADR `20261113` Option C2 due to React Native Hermes `fetch` incremental streaming limitations and mobile proxy buffering; polling at ~800ms-1000ms is negligible compared to multi-second LLM/tool stages.
4. **Option D (Rejected) - Full Parallelism Across Same-Destination Plans:**
   Run all 1-3 plans concurrently even when they share the same `destination_id`.
   - *Good:* Lowest possible latency for 2-3 variations of the same city.
   - *Rejected because:* Eliminates deterministic `must_exclude_poi_ids` chaining between variation #1 and variation #2/#3, producing overlapping duplicate itineraries for the same destination.

## 4. Decision Outcome

Chosen option: **"Option A - Decoupled In-Process `ChatPlanJobManager` + Destination-Lane Parallelism + REST Polling"**, because it satisfies immediate chat unlock, deterministic safety/POI de-duplication, multi-destination speedup, and cross-platform mobile reliability without introducing new infrastructure or violating D-19/D-26/ADR `20261113`.

### Consequences

- **Good:** General chat stays responsive throughout multi-minute planning/review runs; independent destination plans execute concurrently; session reopen seamlessly reattaches live progress; concurrent foreground proposals are protected from background delivery races.
- **Bad:** Single-process in-memory job tracking means a mid-run server restart interrupts live progress (the client handles `404` gracefully without re-approving, and any already-saved draft trip remains accessible in the Plans tab).

## 5. Architectural Invariants (Verifiable Constraints)

> **For Coder, Tester & Reviewer:** Concrete rules that code and tests MUST enforce going forward.

- Every background plan execution inside a destination lane and every terminal message persistence write MUST create its own isolated `AsyncSession` via `get_sessionmaker()()`; never share an `AsyncSession` across concurrent coroutines or use a request-scoped DB session inside a background `asyncio.Task`.
- Plans sharing the same `destination_id` within a `ChatPlanJob` MUST execute sequentially in `plan_index` order, accumulating non-lodging `slot.poi_id` values into `must_exclude_poi_ids`; plans for distinct `destination_id`s MAY execute concurrently.
- Proposal capacity checks MUST execute BEFORE mutating `proposal.status` to `"approved"` under `agent_sessions FOR UPDATE` so capacity rejections (`409`) never burn a single-use proposal.
- Terminal assistant messages persisted by `ChatPlanJobManager` MUST set `metadata_json["background_plan_delivery"] = True`, MUST NOT write `"plan_chat_state"`, and MUST be skipped by `proposal_is_adjacent` checks so background delivery never breaks natural-language confirmation of a newer concurrent proposal.
- All `/api/narration/plan-jobs/*` and `/api/narration/sessions/{id}/plan-jobs` endpoints MUST derive `user_id` strictly from JWT `sub` and return HTTP `404` on cross-user or unknown IDs (anti-leak).
- FastAPI lifespan shutdown MUST cancel active `ChatPlanJob` tasks cleanly; mobile MUST NOT auto-retry `POST /api/narration/runs` (`approve_plan`) when a polled `job_id` returns `404`.
- Shutdown closes job admission before draining workers and bounds the time spent settling in-flight approvals.
  A fresh transaction reconciles ambiguous commits using the owner, session and reserved job ID after taking the approval lock.
  Only a confirmed commit while admission is open starts planning, and a confirmed rollback releases an unsettled reservation.
  If shutdown prevents a start, reconciliation is interrupted or inconclusive, or settlement reaches the shutdown deadline, the reservation settles once as an owner-readable cancelled job and no planning runs.
  These jobs stop counting toward active capacity and carry a localized interruption summary, unlike explicit cancellations with no saved drafts.
  The session reopens with a dismissible notice and does not replay approval.
- Cancellation can interrupt planning and review, but waits for the bounded draft commit and card publication step.
  Once every item is settled, the dock shows that the result is being saved instead of offering Cancel.
  A stale Cancel request returns the current snapshot without interrupting delivery, and clients keep polling until history is ready to reconcile.
- Terminal delivery uses one stable message ID per job and retries ambiguous writes before declaring the result undelivered.
  If delivery cannot be confirmed, the progress banner explains the failure and keeps saved drafts openable from the dock or Plans.
