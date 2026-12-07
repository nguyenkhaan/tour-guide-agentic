# PS2.3.2 Trip Orchestration Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Một LangGraph điều phối trip trong `src/agentic/workflows/trip/`, checkpoint lưu vào `trip_states.state_json` qua compare-and-swap `version`, UC-01 chạy qua graph này mà không đổi API/hành vi.

**Architecture:** Graph nhận `command` và định tuyến (`intake` bọc `IntakeAgent` có sẵn; `plan`/`narrate`/`incident`/`approval` trả `unavailable`; `resume` trả `pending_decision` đã lưu). Graph không biết SQLAlchemy: checkpoint đi qua Protocol `CheckpointStore`, cài đặt ở `src/modules/trip/` bằng `TripService.update_trip_state`. Mọi node ghi progress event qua `TraceRecorder` sẵn có.

**Tech Stack:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy async, `langgraph==1.2.20`, `unittest`.

**Spec:** `docs/superpowers/specs/2026-11-12-ps2-3-2-trip-orchestration-design.md`

## Global Constraints

- Không thêm dependency, bảng hay migration; không endpoint HTTP mới (không cần `api:generate`).
- Code AI/graph chỉ nằm trong `apps/backend/src/agentic/`; router không import node; graph không tạo `AsyncSession`.
- `user_id` chỉ từ JWT `sub`; mọi đọc/ghi lọc owner + `destination_id`.
- `MAX_SCHEMA_REPAIRS=2`, `MAX_PLANNER_ROUNDS=4`, `MAX_REVIEW_ROUNDS=2`.
- Hành vi UC-01 giữ nguyên: test `tests.test_trip_profile*`, `tests.test_intake_agent`, `tests.test_agentic_*`, `tests/integration/test_trip_profile_api.py` qua mà không sửa kỳ vọng; patch target `src.modules.trip_profile.trip_profile_service.create_agent_runtime` vẫn hoạt động.
- Progress event của graph dùng `metadata={"operation": <node>}`, không dùng `action="edge"` (trùng với harness test).
- Người dùng tự commit: các bước kết thúc bằng `git add`, không `git commit`.
- Lệnh chạy từ `apps/backend`: `uv run --locked python -m unittest <module> -v`.

## Review Focus

1. `state_json` UC-01 cũ (chỉ có `profile`, `clarification_questions`) phải parse được thành `TripState` — Task 1 có test.
2. Checkpoint với version cũ → 409 và `state_json` trong DB không đổi — Task 4 integration test.
3. Context `destination_id` khác destination của trip → graph trả `conflict`, không chạy node nào khác — Task 3 test.
4. `resume` không gọi model và không ghi checkpoint (không sinh lại phương án) — Task 3 test.
5. Lỗi model trong intake qua graph vẫn trả `IntakeResult.error` để `TripProfileService` map 503/422 như cũ — Task 3 + Task 5 hồi quy.

---

### Task 1: `TripState` DTO cho `state_json`

**Files:**
- Create: `apps/backend/src/api/dtos/trip_state.py`
- Test: `apps/backend/tests/test_trip_state_dto.py`

**Interfaces:**
- Produces:
  - `DecisionKind = Literal["incident", "approval"]`
  - `CheckpointReason = Literal["before_side_effect", "after_side_effect", "awaiting_user"]`
  - `class CheckpointMeta(BaseModel)`: `checkpoint_at: datetime`, `node: str (1..64)`, `reason: CheckpointReason`
  - `class PendingDecision(BaseModel)`: `decision_id: UUID`, `kind: DecisionKind`, `created_at: datetime`, `state_version: int (ge=1)`, `options: list[dict[str, Any]] (min_length=1, max_length=3)`
  - `class TripState(BaseModel)`: `profile: TripProfile | None = None`, `clarification_questions: list[str] = []`, `itinerary: ItineraryDTO | None = None`, `review_reports: list[dict[str, Any]] = []`, `completed_slot_ids: list[str] = []`, `active_slot_id: str | None = None`, `bookings: list[dict[str, Any]] = []`, `actual_spend_vnd: int | None = Field(None, ge=0)`, `pending_decision: PendingDecision | None = None`, `checkpoint: CheckpointMeta | None = None`, `compaction_summary: str | None = None`
  - Tất cả `ConfigDict(extra="forbid", frozen=True)`. Không export trong `src/api/dtos/__init__.py` (không phải response mobile).

- [ ] **Step 1: Viết test** `TripStateDtoTests`:
  - `test_legacy_uc01_state_json_parses_with_defaults`: dict `{"profile": <TripProfile plan da-lat dump json>, "clarification_questions": []}` → `TripState.model_validate` ok; `itinerary is None`, `pending_decision is None`, `completed_slot_ids == []`.
  - `test_round_trip_json_preserves_pending_decision`: `TripState(pending_decision=PendingDecision(..., options=[{"option_id": "a"}]))` → `model_dump(mode="json")` → `model_validate` bằng nhau.
  - `test_rejects_unknown_keys_and_user_id`: `{"user_id": "x"}` → `ValidationError`.
  - `test_pending_decision_limits_options_to_one_to_three`: 0 và 4 options → `ValidationError`.
  - `test_negative_actual_spend_rejected`.
- [ ] **Step 2:** Run `uv run --locked python -m unittest tests.test_trip_state_dto -v` → FAIL (ModuleNotFoundError).
- [ ] **Step 3:** Cài đặt các class trên trong `src/api/dtos/trip_state.py`, import `TripProfile` từ `src.api.dtos.trip_profile`, `ItineraryDTO` từ `src.api.dtos.itinerary`.
- [ ] **Step 4:** Chạy lại → PASS.
- [ ] **Step 5:** `git add src/api/dtos/trip_state.py tests/test_trip_state_dto.py`

### Task 2: Contract, state và giới hạn vòng của graph điều phối

**Files:**
- Create: `apps/backend/src/agentic/workflows/trip/__init__.py`, `.../trip/contract.py`, `.../trip/limits.py`
- Modify: `apps/backend/src/agentic/state/trip.py` (create), xóa comment placeholder không cần trong `src/agentic/state/incident.py`/`planning.py` thì giữ nguyên (không thuộc task).
- Test: `apps/backend/tests/test_trip_workflow_limits.py`

**Interfaces:**
- Consumes: Task 1 `TripState`, `PendingDecision`, `CheckpointReason`.
- Produces (`contract.py`):
  - `TripCommand = Literal["intake", "plan", "narrate", "incident", "approval", "resume"]`
  - `TripRunStatus = Literal["completed", "awaiting_user", "failed"]`
  - `class CheckpointStore(Protocol)`: `async def save(self, trip_state: TripState, *, expected_version: int, node: str, reason: CheckpointReason) -> int` (trả version mới; xung đột → `ToolError("conflict", "checkpoint")`).
  - `@dataclass(frozen=True) class IntakeInput`: `user_message: str`, `selected_destination_id: str | None = None`, `requested_destination: str | None = None`, `preferred_language: str | None = None`, `previous_profile: TripProfile | None = None`
  - `@dataclass(frozen=True) class TripWorkflowDeps`: `context: AuthenticatedRunContext`, `trace: TraceRecorder`, `intake_agent: IntakeAgent | None = None`, `checkpoint: CheckpointStore | None = None`
  - `@dataclass(frozen=True) class TripWorkflowResult`: `command: TripCommand`, `status: TripRunStatus`, `state_version: int | None`, `intake: IntakeResult | None = None`, `pending_decision: PendingDecision | None = None`, `error: ToolError | None = None`
- Produces (`limits.py`): hằng `MAX_SCHEMA_REPAIRS` (re-export từ `src.agentic.workflows.intake.nodes.extract_profile`), `MAX_PLANNER_ROUNDS = 4`, `MAX_REVIEW_ROUNDS = 2`; `def ensure_round_available(kind: Literal["planner", "review"], completed_rounds: int) -> None` — ném `ToolError("invalid_data", f"{kind}_round_limit")` khi `completed_rounds >= max`.
- Produces (`src/agentic/state/trip.py`): `class TripWorkflowState(TypedDict)`: `command: TripCommand`, `destination_id: str | None`, `state_version: int | None`, `trip_state: NotRequired[TripState | None]`, `intake_input: NotRequired[IntakeInput | None]`, `planner_rounds: int`, `review_rounds: int`, `status: NotRequired[TripRunStatus]`, `intake: NotRequired[IntakeResult]`, `pending_decision: NotRequired[PendingDecision | None]`, `error: NotRequired[ToolError]`.

- [ ] **Step 1: Viết test** `TripWorkflowLimitsTests`:
  - `test_limits_match_spec`: `MAX_SCHEMA_REPAIRS == 2`, `MAX_PLANNER_ROUNDS == 4`, `MAX_REVIEW_ROUNDS == 2`.
  - `test_planner_round_guard_allows_four_rounds_then_rejects`: `ensure_round_available("planner", 3)` không lỗi; `("planner", 4)` → `ToolError` với `.code == "invalid_data"` và `.source == "planner_round_limit"`.
  - `test_review_round_guard_rejects_third_round`: `("review", 1)` ok; `("review", 2)` → `ToolError`.
- [ ] **Step 2:** Run `uv run --locked python -m unittest tests.test_trip_workflow_limits -v` → FAIL.
- [ ] **Step 3:** Tạo các file theo Interfaces.
- [ ] **Step 4:** Chạy lại → PASS; `uv run --locked mypy --explicit-package-bases src` → no issues.
- [ ] **Step 5:** `git add` các file trên.

### Task 3: Graph điều phối và các node

**Files:**
- Create: `apps/backend/src/agentic/workflows/trip/graph.py`, `.../trip/nodes/__init__.py`, `.../trip/nodes/traced.py`, `.../trip/nodes/guard_context.py`, `.../trip/nodes/intake.py`, `.../trip/nodes/unavailable.py`, `.../trip/nodes/resume.py`, `.../trip/nodes/checkpoint.py`
- Test: `apps/backend/tests/test_trip_workflow_graph.py`

**Interfaces:**
- Consumes: Task 2 contract/state/limits; `IntakeAgent.collect(...)` (`src/agentic/workflows/intake/graph.py`); `TraceRecorder.record(...)`.
- Produces:
  - `class TripWorkflow` (`graph.py`): `__init__(self, deps: TripWorkflowDeps)`; `async def run(self, command: TripCommand, *, state_version: int | None = None, trip_state: TripState | None = None, destination_id: str | None = None, intake_input: IntakeInput | None = None) -> TripWorkflowResult`.
  - `def create_trip_workflow(deps: TripWorkflowDeps) -> TripWorkflow`.
  - `async def save_checkpoint(deps: TripWorkflowDeps, trip_state: TripState, *, expected_version: int, node: str, reason: CheckpointReason) -> int` (`nodes/checkpoint.py`): gắn `CheckpointMeta(checkpoint_at=now UTC, node, reason)` vào bản sao `trip_state`, gọi `deps.checkpoint.save`, ghi trace `event_type="checkpoint"`, `metadata={"state_version": new_version, "checkpoint_ref": f"{trip_id}:{new_version}", "operation": node}`; `deps.checkpoint is None` → `ToolError("unavailable", "checkpoint")`; store ném `ToolError("conflict")` → ghi trace `status="error"`, `code="conflict"` rồi ném lại. Đây là API PS2.3.3/2.3.5 sẽ dùng.
- Topology (`graph.py`): `START → guard_context → (conditional theo command, hoặc "respond" nếu đã có error) → {intake, plan, narrate, incident, approval, resume} → respond → END`. `plan`/`narrate`/`incident`/`approval` dùng chung factory `unavailable_node(name)` trả `{"status": "failed", "error": ToolError("unavailable", name)}`. `respond` gom state thành `TripWorkflowResult`.
- Quy tắc node:
  - `guard_context`: nếu `deps.context.destination_id` và `state["destination_id"]` đều khác `None` mà khác nhau → `error=ToolError("conflict", "destination_guard")`, `status="failed"`.
  - `intake`: `deps.intake_agent is None` → `unavailable`; gọi `collect(**fields của IntakeInput)`; `result.error` → `status="failed"`, `error=result.error`, vẫn gắn `intake=result`; ngược lại `status="completed"`.
  - `resume`: `trip_state.pending_decision` có → `status="awaiting_user"` và trả đúng object đó; không có → `status="completed"`. Không gọi model, không gọi checkpoint.
  - `traced.py`: `def traced_node(name: str, deps: TripWorkflowDeps, fn)` bọc node async, ghi `workflow_step` với `metadata={"operation": name}` và `status` = `"success"` | `"unavailable"` (error code unavailable) | `"error"`, kèm `code` khi có lỗi.

- [ ] **Step 1: Viết test** `TripWorkflowGraphTests` (dùng `FakeTripProfileGenerator`/`complete_extraction` copy theo `tests/test_intake_agent.py`, `IntakeAgent(fake)`, sink list `events`, `AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")`, `FakeCheckpointStore` ghi lại lời gọi và trả `expected_version + 1` hoặc ném `ToolError("conflict", "checkpoint")`):
  - `test_intake_command_routes_to_existing_intake_agent`: result `status == "completed"`, `intake.profile.route == "plan"`, `intake.profile.destination_id == "da-lat"`; có event `workflow_step` với `payload.operation == "intake"`.
  - `test_intake_model_error_is_returned_not_raised`: generator ném `ToolError("unavailable","model", retryable=True)` → `status == "failed"`, `intake.error.retryable is True`.
  - `test_plan_and_narrate_routes_report_unavailable`: với từng `"plan","narrate","incident","approval"`: `status == "failed"`, `error.code == "unavailable"`, trace `status == "unavailable"`.
  - `test_destination_mismatch_blocks_every_node`: context `da-lat`, `run("intake", destination_id="nha-trang", ...)` → `error.code == "conflict"`, generator `inputs == []`.
  - `test_resume_returns_saved_pending_decision_without_model_or_checkpoint`: `trip_state` có `pending_decision` → `status == "awaiting_user"`, `pending_decision == saved`, generator `inputs == []`, `store.calls == []`.
  - `test_resume_without_pending_decision_completes`.
  - `test_save_checkpoint_records_version_and_trace`: `save_checkpoint(..., expected_version=3, node="incident", reason="awaiting_user")` → `4`; store nhận `trip_state.checkpoint.reason == "awaiting_user"`; event `checkpoint` có `state_version == 4`, `checkpoint_ref == f"{trip_id}:4"`.
  - `test_save_checkpoint_conflict_traces_and_reraises`: store conflict → `ToolError` code `conflict`; event `checkpoint` `status == "error"`.
  - `test_save_checkpoint_without_store_is_unavailable`.
- [ ] **Step 2:** Run `uv run --locked python -m unittest tests.test_trip_workflow_graph -v` → FAIL.
- [ ] **Step 3:** Cài đặt các file theo Interfaces (state graph `StateGraph(TripWorkflowState)`, node là closure nhận `deps`).
- [ ] **Step 4:** Chạy lại → PASS; ruff + mypy sạch.
- [ ] **Step 5:** `git add` các file trên.

### Task 4: `TripCheckpointStore` và `TripWorkflowService` ở lớp ứng dụng

**Files:**
- Modify: `apps/backend/src/modules/trip/trip_service.py` (thêm `TripCheckpointStore`, `TripWorkflowService`; module chỉ được có bốn file)
- Test: `apps/backend/tests/test_trip_workflow_service.py`, `apps/backend/tests/integration/test_trip_checkpoint_store.py`

**Interfaces:**
- Consumes: `TripService.get_trip(user_id, trip_id) -> TripStateModel`, `TripService.update_trip_state(user_id, trip_id, *, expected_version, state_json, destination_id=...) -> TripStateModel` (409 khi lệch version/destination); Task 3 `create_trip_workflow`, `TripWorkflowDeps`; `DatabaseTraceSink(session, authenticated_subject)`.
- Produces:
  - `class TripCheckpointStore` (implements `CheckpointStore`): `__init__(self, trip_service: TripService, *, user_id: str, trip_id: UUID, destination_id: str | None)`; `save(...)` gọi `update_trip_state(..., state_json=trip_state.model_dump(mode="json"), destination_id=self._destination_id)` và trả `trip.version`; `HTTPException(409)` → `ToolError("conflict", "checkpoint")`; `HTTPException(404)` → `ToolError("not_found", "checkpoint")`.
  - `class TripWorkflowService`: `__init__(self, session: AsyncSession, trip_service: TripService | None = None)`; `async def run(self, user_id: str, trip_id: UUID, command: TripCommand) -> TripWorkflowResult` — đọc trip qua `get_trip`, `TripState.model_validate(row.state_json)`, lưu `version`/`destination_id`, `await session.rollback()` trước khi chạy graph, tạo `AuthenticatedRunContext(user_id, trip_id, destination_id)`, `TraceRecorder(context, DatabaseTraceSink(session, user_id))`, `TripCheckpointStore`, chạy graph, rồi `await session.commit()` để lưu trace. Không tạo `IntakeAgent` (UC-01 vẫn đi qua `TripProfileService`).

- [ ] **Step 1: Viết unit test** `TripWorkflowServiceTests` với `FakeSession` (đếm `rollback`/`commit`/`add`) và `FakeTripService` (trả row giả có `state_json` chứa `pending_decision`, `version=5`, `destination_id="da-lat"`):
  - `test_resume_reads_state_closes_read_transaction_and_returns_pending`: `status == "awaiting_user"`, `pending_decision.decision_id` đúng; `rollback` được gọi trước khi graph chạy (ghi thứ tự sự kiện), `commit` gọi đúng 1 lần ở cuối.
  - `test_plan_command_is_unavailable_and_state_untouched`: `error.code == "unavailable"`, `FakeTripService.update_calls == []`.
  - `test_checkpoint_store_maps_409_to_conflict` và `test_checkpoint_store_maps_404_to_not_found` (gọi `TripCheckpointStore.save` với fake service ném `HTTPException`).
- [ ] **Step 2: Viết integration test** `TripCheckpointStoreIntegrationTests(IsolatedSupabaseIntegrationTestCase)` (theo mẫu `tests/integration/test_trip_service.py`): tạo trip `da-lat` version 1 cho `user-a`:
  - `test_save_increments_version_and_persists_checkpoint`: `save(expected_version=1, node="incident", reason="awaiting_user")` → `2`; đọc lại row: `version == 2`, `state_json["checkpoint"]["reason"] == "awaiting_user"`.
  - `test_stale_version_conflicts_and_keeps_state`: lưu v1→2 rồi `save(expected_version=1)` → `ToolError("conflict")`; `state_json` vẫn là bản v2.
  - `test_other_user_cannot_checkpoint`: store `user_id="user-b"` → `ToolError("not_found")`; row của `user-a` không đổi.
  - `test_concurrent_saves_only_one_commits`: hai store trên hai session, cùng `expected_version=1`, `asyncio.gather(..., return_exceptions=True)` → đúng một kết quả `2`, một `ToolError` conflict.
- [ ] **Step 3:** Run `uv run --locked python -m unittest tests.test_trip_workflow_service -v` → FAIL; cài đặt; chạy lại → PASS.
- [ ] **Step 4:** Integration (người dùng chạy, cần schema test): `uv run --locked python -m unittest tests.integration.test_trip_checkpoint_store -v` → PASS.
- [ ] **Step 5:** `git add` các file trên.

### Task 5: Đưa UC-01 đi qua graph điều phối

**Files:**
- Modify: `apps/backend/src/modules/trip_profile/trip_profile_service.py` (hàm `_intake`, khoảng dòng 263–275: chỗ gọi `create_intake_agent(runtime).collect(...)`)
- Test: hồi quy test hiện có (không sửa kỳ vọng)

**Interfaces:**
- Consumes: Task 3 `create_trip_workflow`, `TripWorkflowDeps(context=runtime.context, trace=runtime.trace, intake_agent=create_intake_agent(runtime))`, `IntakeInput`.

- [ ] **Step 1:** Thay lời gọi trực tiếp bằng `await create_trip_workflow(deps).run("intake", destination_id=context.destination_id, intake_input=IntakeInput(...))` và lấy `result.intake` (đúng `IntakeResult` như trước; nếu `result.error` không đến từ intake — vd. `conflict` của guard — map thành `HTTPException(409, "Trip destination cannot change")`). Giữ nguyên `create_agent_runtime` import/gọi trong module này (patch target của test), giữ nguyên các trace `intake_input`, `schema_validation`, `intake_error`, `route_profile`.
- [ ] **Step 2:** Run `uv run --locked python -m unittest tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_harness_graph -v` → PASS không sửa test.
- [ ] **Step 3:** Integration (người dùng chạy): `uv run --locked python -m unittest tests.integration.test_trip_profile_api -v` → PASS.
- [ ] **Step 4:** `git add src/modules/trip_profile/trip_profile_service.py`

### Task 6: CI, checklist và tài liệu

**Files:**
- Modify: `scripts/run-ci.sh` (thêm `tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service` vào danh sách unit; thêm `tests.integration.test_trip_checkpoint_store` vào danh sách integration nếu file liệt kê tường minh)
- Modify: `docs/plans/P2.MoRongNangLuc/03-state-workflow-va-uc04.md` mục PS2.3.2
- Modify: `docs/design/architecture.md` mục "Ranh giới FastAPI và LangGraph" — một đoạn mô tả checkpoint mức ứng dụng (`CheckpointStore` → `trip_states`, không dùng checkpointer Postgres của LangGraph)

- [ ] **Step 1:** Cập nhật `run-ci.sh`; chạy `uv run --locked ruff format --check . && uv run --locked ruff check . && uv run --locked mypy --explicit-package-bases src` → sạch.
- [ ] **Step 2:** Tick các mục PS2.3.2 đã có code + test chứng minh; mục chưa xong để `[ ]` kèm ghi chú `— Còn lại: ...` nêu phần thiếu và task phụ thuộc (PS2.1.4 planner, PS2.2.4 narration, PS2.3.3/2.3.5). Ít nhất: "Ghép các graph UC-01/02/03…" (chỉ UC-01; UC-02/03 là route `unavailable`), "Thêm integration test cho route UC-01, UC-02, UC-03…" (UC-02/03 chờ graph), "Xác nhận cuối P2 có hơn ba UC…".
- [ ] **Step 3:** `./scripts/check-secrets.sh` → `Secret scan passed.`
- [ ] **Step 4:** `git add scripts/run-ci.sh docs/plans/P2.MoRongNangLuc/03-state-workflow-va-uc04.md docs/design/architecture.md`
