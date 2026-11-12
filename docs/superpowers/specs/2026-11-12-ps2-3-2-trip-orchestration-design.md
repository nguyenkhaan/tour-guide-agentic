# PS2.3.2 — Graph điều phối trip có checkpoint (thiết kế)

Ngày: 2026-11-12 · Phạm vi: `docs/plans/P2.MoRongNangLuc/03-state-workflow-va-uc04.md` mục PS2.3.2 · Nền cho PS2.3.3 (UC-04), PS2.3.4 (compaction), PS2.3.5 (approval).

## Mục đích

Tạo một graph LangGraph điều phối vòng đời trip, gọi được qua workflow service của FastAPI, có checkpoint lưu trong `trip_states` để các bước dừng chờ người dùng (incident, approval) chạy tiếp được sau khi request kết thúc. PS2.3.3 sẽ cắm node incident thật vào graph này thay vì tự dựng cơ chế dừng/resume riêng.

## Mục tiêu

- Một graph điều phối duy nhất trong `apps/backend/src/agentic/workflows/trip/`, nhận lệnh (`command`) và định tuyến tới node tương ứng.
- State graph dùng contract hiện có (`TripProfile`, `ItineraryDTO`, `ToolError`, `AuthenticatedRunContext`); persisted state (`state_json`) có một DTO `TripState` duy nhất theo `docs/design/contracts.md`.
- `destination_id` bất biến trong một trip, có mặt trong mọi node/tool/trace.
- Giới hạn vòng: 2 lần sửa schema (đã có trong intake), 4 vòng planner, 2 vòng reviewer — là hằng số dùng chung và có guard trong graph.
- Checkpoint trước/sau node có thể dừng hoặc tạo side effect, ghi qua compare-and-swap `version`.
- Không giữ transaction DB mở khi graph dừng chờ người dùng.
- Progress event (trace) cho node, tool, skill, validation, checkpoint, error.
- UC-01 hiện có chạy qua graph điều phối mà không đổi hành vi/API.

## Ngoài phạm vi (non-goals)

- Planner UC-02 và narration UC-03: chưa có graph (PS2.1.4, PS2.2.4 chưa làm). Graph điều phối chỉ khai báo route và trả lỗi `unavailable` rõ ràng.
- Logic incident (PS2.3.3), compaction (PS2.3.4), approval booking (PS2.3.5): chỉ có node giữ chỗ + hợp đồng state/checkpoint để các task đó cắm vào.
- Endpoint HTTP mới. PS2.3.2 không thêm route; endpoint incident/resume thuộc PS2.3.3.
- Package mới hoặc bảng mới (không dùng `langgraph-checkpoint-postgres`).

## Anti-goals (coi là thất bại dù chạy được)

- Checkpoint nằm ngoài `trip_states` hoặc thiếu owner/destination filter.
- Graph tự tạo `AsyncSession`, hoặc giữ transaction mở xuyên qua model call/lúc chờ người dùng.
- Route UC-02/03 giả vờ thành công hoặc sinh dữ liệu giả.
- Hành vi/contract UC-01 (`POST /api/trips`, `PATCH /api/trips/{id}/profile`) thay đổi.

## Ràng buộc

- AGENTS.md §5: `user_id` chỉ từ JWT `sub`; mọi đọc/ghi lọc owner + `destination_id`; dữ liệu ngoài là untrusted.
- D-02/architecture: graph chạy trong FastAPI, nhận context + service qua interface; router không import node.
- D-08: state trong `trip_states` (TTL 30 ngày) nên checkpoint tự hưởng retention hiện có.
- Không thêm dependency; dùng `langgraph==1.2.20` sẵn có.

## Các hướng đã cân nhắc

1. **Checkpoint mức ứng dụng trong `trip_states.state_json` (đã chọn).** Node ghi checkpoint qua một port do FastAPI cấp (dựa trên `TripService.update_trip_state`, compare-and-swap version → 409). Dừng = graph kết thúc với `status=awaiting_user` và `pending_decision` đã lưu; resume = workflow service đọc `state_json` và gọi lại graph với lệnh `resume`. Ưu: tái dùng owner filter, version, retention, trace; không package mới; dễ test. Nhược: không dùng `interrupt()` của LangGraph, resume do code ứng dụng định tuyến.
2. **Checkpointer tự viết kế thừa `BaseCheckpointSaver`, lưu vào `trip_states`.** Dùng được `interrupt()`/`Command(resume=...)`. Nhược: phải tự serialize state graph nội bộ, test khó, dễ lệch giữa state graph và `TripState` DTO.
3. **`langgraph-checkpoint-postgres`.** Loại: thêm psycopg3, bảng riêng không có owner/destination, ngoài migration và retention, cần duyệt.

Người dùng chọn hướng 1 (2026-11-12).

## Thiết kế

### Persisted state: `TripState`

`apps/backend/src/api/dtos/trip_state.py` — Pydantic DTO cho `trip_states.state_json`, đúng hình dạng `docs/design/database.md` §4.1 (tài liệu có thẩm quyền cao hơn spec này): `schema_version`, `profile`, `clarification_questions`, `itinerary` (mapping cho tới khi UC-02 thống nhất `database.md` với `ItineraryDTO` của validator), `review_round`, `review_reports`, `completed_slot_ids`, `active_slot_id`, `bookings`, `actual_spend_vnd`, `pending_decision` (`decision_id` chuỗi, `kind`, `incident_type`, `scope`, `affected_slot_ids`, `options` 1–3, `created_at`, `state_version?`), `checkpoint_at`, `last_checkpoint` (`checkpoint_id`, `node`, `state_version`, `saved_at`), `compaction_summary` (object, PS2.3.4). Mọi trường có default để đọc được `state_json` UC-01 hiện có; test parse chính ví dụ JSON trong `database.md` §4.1.

`TripState` không trả trực tiếp cho mobile (giữ quy tắc không trả raw `state_json`).

### Graph state: `TripWorkflowState`

`apps/backend/src/agentic/state/trip.py` — `TypedDict` gồm: `command` (`intake` | `plan` | `narrate` | `incident` | `approval` | `resume`), `trip_state: TripState` (bản đọc từ DB), `state_version`, `destination_id` (bản khóa lúc bắt đầu run), `input` (payload đã redact theo lệnh), bộ đếm `planner_rounds`, `review_rounds`, `status` (`completed` | `awaiting_user` | `failed`), `result`, `error: ToolError | None`. Không chứa session, API key, message gốc.

### Graph điều phối

`apps/backend/src/agentic/workflows/trip/graph.py`:

```
START → guard_context → dispatch ─┬─ intake   → respond → END
                                  ├─ plan     → respond   (unavailable)
                                  ├─ narrate  → respond   (unavailable)
                                  ├─ incident → respond   (placeholder PS2.3.3)
                                  ├─ approval → respond   (placeholder PS2.3.5)
                                  └─ resume   → respond   (trả pending_decision đang lưu, không sinh lại)
```

- `guard_context`: kiểm `destination_id` của context = của `trip_state`/row; lệch → `error=conflict`, không chạy node khác.
- `intake`: bọc `IntakeAgent` hiện có (không viết lại), giữ `MAX_SCHEMA_REPAIRS=2`.
- `plan`/`narrate`: trả `ToolError(code="unavailable")`, trace `status=unavailable`.
- `resume`: nếu có `pending_decision` → `status=awaiting_user` trả nguyên quyết định đã lưu; không có → `completed` không làm gì.
- `incident`/`approval`: placeholder trả `unavailable` cho tới task tương ứng.
- Giới hạn: `src/agentic/workflows/trip/limits.py` chứa `MAX_SCHEMA_REPAIRS=2` (re-export từ intake), `MAX_PLANNER_ROUNDS=4`, `MAX_REVIEW_ROUNDS=2` và hàm guard; vượt giới hạn → `error=invalid_data`, `status=failed`. Planner/reviewer tương lai phải dùng các guard này.

### Checkpoint port và transaction

`apps/backend/src/agentic/workflows/trip/contract.py` khai báo `CheckpointStore` (Protocol): `save(trip_state, *, expected_version, node, reason) -> int` trả version mới. Node không biết SQLAlchemy.

Cài đặt ở lớp ứng dụng: `TripCheckpointStore` trong `apps/backend/src/modules/trip/trip_service.py` (module chỉ có bốn file theo `apps/backend/AGENTS.md`) dùng `TripService.update_trip_state` (owner + destination + version filter), mỗi lần `save` là một transaction ngắn tự commit. Workflow service:

1. Đọc trip (owner/destination), copy `state_json` → `TripState`, `rollback()` để đóng transaction đọc.
2. Gọi graph (model/tool call diễn ra khi không có transaction mở).
3. Node cần dừng/side effect gọi `checkpoint.save(...)` trước và sau; xung đột version → 409, graph dừng, state cũ giữ nguyên.
4. Graph kết thúc → service flush trace event đã buffer, commit, trả kết quả. Không có transaction nào sống qua lúc chờ người dùng.

Trace: mỗi `save` ghi event `event_type="checkpoint"` với `state_version`, `checkpoint_ref` (`{trip_id}:{version}`).

### Workflow service

`TripWorkflowService` trong `apps/backend/src/modules/trip/trip_service.py` — điểm vào duy nhất từ FastAPI tới graph: tạo `AuthenticatedRunContext`, `AgentRuntime`, `CheckpointStore`, gọi `TripWorkflow.run(...)`. `TripProfileService._intake` đổi sang gọi `TripWorkflow` với `command=intake` thay vì `create_intake_agent` trực tiếp; response, status code, trace node name của UC-01 giữ nguyên.

### Progress event

Wrapper `traced_node(name, fn)` trong `src/agentic/workflows/trip/nodes/` ghi `workflow_step` (success/error/unavailable) cho mỗi node; tool/skill/validator/model tiếp tục dùng `TraceRecorder` sẵn có. Mọi event mang `run_id`, `trip_id`, `destination_id` từ context.

## Kiểm thử

- Unit: dispatch đúng route; `plan`/`narrate`/`incident`/`approval` trả `unavailable`; `guard_context` chặn lệch destination; guard vòng planner/reviewer; `resume` trả nguyên `pending_decision` và không gọi model; `TripState` đọc được `state_json` UC-01 cũ.
- Checkpoint: version cũ → 409 và `state_json` không đổi; hai `resume` đồng thời chỉ một bên commit; cross-user không đọc/ghi được.
- Hồi quy UC-01: các test `test_trip_profile*`, `test_intake_agent`, `test_agentic_*` hiện có phải qua không sửa kỳ vọng.
- Integration (schema test): route UC-01 qua workflow service (plan/ask_user/unsupported/model lỗi), route UC-02/03 trả `unavailable`, checkpoint ghi đúng owner/destination/version và trace `checkpoint`.

## Quyết định do tôi đưa ra (cần bạn kiểm khi đọc)

- UC-02/UC-03 chỉ là route trả `unavailable`, không làm planner tối thiểu trong task này.
- `TripState` đặt ở `src/api/dtos/trip_state.py` (là contract), graph state ở `src/agentic/state/trip.py`, graph/nodes/limits/port ở `src/agentic/workflows/trip/`, cài đặt port và workflow service ở `src/modules/trip/`.
- `PendingDecision.options` để payload chung; PS2.3.3 khóa schema phương án cụ thể.
- Không thêm endpoint HTTP trong PS2.3.2, nên không cần sinh lại OpenAPI.
- Mục checklist "Xác nhận cuối P2 có hơn ba UC chạy được" và phần UC-02/03 của "integration test cho route UC-01, UC-02, UC-03" sẽ chưa tick được sau task này.

## Để lại cho người triển khai

Tên hàm/biến chi tiết, cách tách file node, thứ tự test.
