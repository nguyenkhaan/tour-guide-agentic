# Standardized Chat Tong Approval Staging and Read-Only Trip Lookup

- **Status:** `Accepted`
- **Date:** `2026-12-15`
- **Related Spec / PR:** `.pipeline/chat-tong-approvals-tools/spec.md`
- **Supersedes:** `NONE` (extends [20261214-unpinned-chatbot-tools-and-assistant-integration.md](20261214-unpinned-chatbot-tools-and-assistant-integration.md))

---

## 1. Context and Problem Statement
In `20261214-unpinned-chatbot-tools-and-assistant-integration.md`, Chat tong (`actor="chatbot"` with unpinned `destination_id=None`) gained access to `create_itinerary`, `adjust_itinerary`, and `query_location_knowledge`, but `create_itinerary` and `adjust_itinerary` wrote directly to `trip_states` during the chat turn without a preview-vs-confirm approval gate.
In addition, Chat tong lacked read-only tools to look up an authenticated user's existing trips across destinations (`list_user_trips`, `get_user_trip_detail`) and lacked standardized inline UC-07 memory proposals (`Lưu / Hủy`).
We need a single resumable approval mechanism and server-bound trip selection mechanism that keeps unapproved itinerary drafts, adjustment previews, and sensitive memory proposals out of domain tables until explicit user confirmation.

## 2. Decision Drivers
- **Zero Unapproved Domain Mutations:** Generating or adjusting an itinerary preview or proposing a user memory in Chat tong must not write `trip_states` or `memory_items` until the user clicks explicit Approve/Confirm UI controls.
- **No Unapproved Infrastructure Dependencies:** `pyproject.toml` and `docs/product/decisions.md` do not include Redis (`InMemoryApprovalStageStore` and `TripSelectionStore` follow the existing `MemoryProposalStore` and `ChatPlanJobManager` 15-minute in-RAM TTL pattern, behind an `ApprovalStageStore` Protocol so a distributed store can be plugged in later without changing callers).
- **Sensitive Privacy Preservation:** Pending and sensitive UC-07 memory text must stay exclusively in RAM stores and never be written into PostgreSQL `messages.metadata_json`.
- **Single-Owner & Single-Destination Isolation:** Read-only trip lookup must enforce JWT `user_id` filtering on every query, reject cross-owner `trip_id` lookups with `not_found`, and bind multi-trip selections to server-validated `selection_id` tokens.

## 3. Considered Options
1. **Protocol-Backed In-RAM TTL `ApprovalStageStore` + Standardized `ApprovalRequestDTO` + Read-Only Trip Lookup (Chosen):**
   - `create_itinerary` and `adjust_itinerary` run full planner, deterministic validator, and 3-reviewer pipelines in `preview_only=True` mode and save the paused stage checkpoint (validated `TripState`, diff, costs, findings) in `InMemoryApprovalStageStore` (15-min TTL).
   - Memory suggestions from `MemoryProposalService` are wrapped into the same `ApprovalRequestDTO` (`action_type="memory_save"`), keeping raw memory content in RAM only.
   - All 3 approval types confirm/cancel via unified endpoints (`/approvals/{approval_id}/confirm|cancel`) and render via one shared `ApprovalRequestCard` UI component.
   - `list_user_trips` and `get_user_trip_detail` read owned trips strictly from `context.user_id` and issue server-tracked `TripSelectionDTO` lists in `TripSelectionStore` (invalidating stale lists on newer queries).
   - *Good:* Zero DB migrations, zero new infra dependencies, instant conflict detection (`409`) on confirm, and full preview-before-commit truthfulness.
   - *Bad:* Pending stage checkpoints reside in single-worker RAM (matching existing `MemoryProposalStore` and `ChatPlanJobManager`), so server restart expires unconfirmed previews.
2. **Add Redis Dependency Now (`redis` / Upstash) for Stage Storage (Rejected):**
   - *Good:* Survives backend worker restarts.
   - *Rejected because:* Rejected explicitly in favor of keeping the current dependency footprint (`InMemoryApprovalStageStore` behind an `ApprovalStageStore` Protocol leaves the extension seam open without modifying `pyproject.toml` or D-01..D-19).
3. **New PostgreSQL `chat_approval_stages` Table (Rejected):**
   - *Good:* Persistent across restarts.
   - *Rejected because:* Requires a schema migration and violates the privacy rule keeping unconfirmed sensitive memory proposals out of PostgreSQL.

## 4. Decision Outcome
Chosen option: **"Protocol-Backed In-RAM TTL `ApprovalStageStore` + Standardized `ApprovalRequestDTO` + Read-Only Trip Lookup"**, because it satisfies zero-mutation previewing, unified UI/API approval handling across itinerary create/adjust and memory save, strict owner/destination isolation, and in-RAM sensitive memory privacy with zero new dependencies.

### Consequences
- **Good:** Users see complete validated itineraries, server-computed diffs, verified vs unverified cost items, warnings, reviewer findings, and UC-07 memory proposals inside one uniform approval UI before any persistent write occurs.
- **Bad:** Multi-worker production deployment would require swapping `InMemoryApprovalStageStore` for a shared `ApprovalStageStore` implementation backed by Redis.
- **Neutral:** Updates `20261214-unpinned-chatbot-tools-and-assistant-integration.md` guidance on trip lookup and write timing without relaxing any pinned-actor constraints.

## 5. Architectural Invariants (Verifiable Constraints)
- `create_itinerary` and `adjust_itinerary` invoked by `AssistantChatService` (`actor="chatbot"`, unpinned `assistant_chat`) MUST run in preview-only mode and MUST NOT insert or update rows in `trip_states` during `POST /messages`.
- All unconfirmed itinerary previews, adjustment previews, and UC-07 memory proposals in Chat tong MUST use `ApprovalRequestDTO` (`action_type` in `create_itinerary | adjust_itinerary | memory_save`) and confirm/cancel only via explicit user action on `/api/assistant-chat/sessions/{agent_session_id}/approvals/{approval_id}/confirm|cancel` with `idempotency_key` deduplication.
- Chat messages containing acknowledgement text (such as "OK", "Đồng ý", "Lưu luôn") MUST NOT trigger writes or confirm pending approvals.
- Pending or sensitive memory statement text MUST NOT be persisted in `messages.metadata_json` or `trace_events`.
- Chat memory confirmation commits the memory write and card status together before finalizing either in-memory approval record.
  A failed confirmation rolls back and releases any acquired proposal claim.
  A deterministic memory conflict persists the card's `conflict` status in a separate transaction before marking the in-memory approval and returning HTTP `409`.
  A retryable infrastructure or card-write failure leaves the approval pending so the user can retry or cancel.
- A failed or replayed chat turn discards only the backing memory proposals it issued before the turn committed.
- `list_user_trips` and `get_user_trip_detail` MUST filter exclusively by JWT-derived `context.user_id`, omit `user_id` from tool schemas, and return `not_found` for unowned trips.
- Confirming a stale `adjust_itinerary` preview whose live trip version, completed slots, confirmed bookings, or pending incident changed MUST return HTTP `409 Conflict` without auto-replanning or mutating `trip_states`.
- A turn MUST commit its messages and prior card supersession metadata before publishing new stages or invalidating prior stages in RAM.
  A successful single-trip lookup invalidates older pickers even without emitting a replacement card, and the new message carries superseded card IDs for live UI reconciliation.
- Itinerary approval MUST commit the `trip_states` write and approval card metadata in one transaction.
  If that transaction rolls back, the stage stays pending and the same idempotency key can be retried.
