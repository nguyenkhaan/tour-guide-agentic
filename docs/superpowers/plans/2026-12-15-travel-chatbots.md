# Travel Chatbots Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai ba chatbot du lịch đúng phạm vi, có nguồn, xem trước lịch trình trước khi lưu và chỉ ghi sở thích sau đồng ý.

**Architecture:** Phương án A trong thiết kế: AssistantChatGraph, PlaceQaGraph và TripCompanionGraph riêng, dùng chung model runtime, NarrationGraph, planner/validator/reviewer và dịch vụ deterministic. Backend quyết định quyền dữ liệu, proposal và commit; mobile chỉ gọi generated client và hiển thị các quyết định có cấu trúc.

**Tech Stack:** Python 3.12/FastAPI/Pydantic/SQLAlchemy async/uv/LangGraph/LangChain; Expo/React Native/TypeScript/Bun 1.3.14; PostgreSQL, Qdrant và provider hiện có.

**Spec:** [../../design.md](../../design.md). Đọc spec và plan cùng nhau. Ngày lập: 2026-12-15; baseline khảo sát `dev@8d678d7`. Chưa thực thi Task nào.

## Global Constraints

- Cập nhật theo yêu cầu người dùng: không chạy browser/E2E tests; người dùng tự manual test. Các lệnh browser trong Task là tham chiếu cho đến khi có chỉ dẫn mới; unit/component/HTTP/DB checks vẫn phải chạy.
- Chạy **từng Task một theo thứ tự**, kết thúc Task báo kết quả và chờ người dùng yêu cầu Task tiếp theo. Không coi yêu cầu soạn plan là quyền thực thi plan.
- Người dùng tự cập nhật `.env` và chạy database migration. Agent được viết migration/config example và kiểm thử offline, **không sửa `.env`, không chạy migration/DDL/schema setup/rollback trên database thật**, kể cả qua fixture, test hoặc subprocess. Điểm dừng ở dưới là bắt buộc, không tự bỏ qua khi user chưa trả lời.
- Giữ Bun **1.3.14**, Python **3.12**, lockfile hiện có; không npm/yarn/Node runtime, không thêm dependency/provider/deployable/điểm đến.
- Owner chỉ từ JWT `sub`; `jti`/expiry chỉ từ AuthenticatedUser do middleware xác thực. Model/tool input không quyết định owner, actor, approval hoặc binding trip.
- Cẩm nang chỉ hỏi đáp địa điểm; không có nhánh greeting/thanks. Hello/cảm ơn thuần túy là out_of_scope, chỉ nhắc phạm vi, không đáp xã giao hoặc gọi RAG/tool dữ liệu. Không đọc trip/memory, không tạo đề xuất ghi; facts địa điểm phải có nguồn.
- Chat tổng chỉ du lịch; companion chỉ chuyến hiện tại. Facts cụ thể và itinerary chỉ cho destination đang bật qua registry; không gán destination giả cho xã giao.
- Trip không đổi trước xác nhận; tạo mới không có stub trip. Xác nhận áp dụng đúng snapshot đã xem, kiểm OCC/dependency và idempotency, không chạy planner lại.
- Giới hạn tool **4 vòng/lượt**, planner **≤4 vòng**, reviewer **≤2 vòng**; giữ D-13, ngưỡng eval và timeout policy hiện tại.
- Intake draft **24 giờ**, itinerary proposal **30 phút**; memory thường **90 ngày**, nhạy cảm có consent **30 ngày**. Không gia hạn mã RAM/trip-only để khớp TTL itinerary.
- Booking dùng approval riêng hiện có; giữ completed slots/confirmed bookings; reviewer read-only. Không tự confirm/cancel booking khi sửa itinerary.
- Không gửi health/private memory thô tới provider hoặc ghi raw prompt/token/approval ID/toạ độ vào trace. Không đọc/hiển thị giá trị `.env`; thiếu cấu hình chỉ nêu tên biến, không yêu cầu user gửi secret.
- Mỗi thay đổi contract đi cùng backend/test → `bun run api:generate` → `bun run api:check-generated` → client/UI/test trong cùng Task khi có consumer. Không sửa generated files bằng tay.
- Mọi bước test bên dưới là lệnh dự kiến cho implementation, **chưa phải bằng chứng PASS**. Thêm module test mới vào danh sách CI ngay trong Task tạo nó. Chỉ tick checklist sau evidence mới.

## Review Focus

1. Câu ngắn `Hello`, `2`, `OK` trong trạng thái chờ POI/ngân sách/xác nhận không được tự điền field hoặc ghi dữ liệu — Task 5, 9, 11.
2. Memory/trip-only binding hết hạn, bị xóa hoặc JWT đổi giữa preview và confirm phải conflict, không bỏ ràng buộc — Task 3–4, 12.
3. Mất response sau commit, confirm đồng thời, cancel đua confirm phải có một kết quả ghi duy nhất — Task 4, 9, 11.
4. Đổi chuyến trong Chat tổng và compaction không để context chuyến trước lẫn vào câu trả lời hiện tại — Task 8, 13.
5. Client/legacy approval cũ không được bypass preview sau cutover; job đã được duyệt trước cutover cần đối soát — Task 13–14.

## Cách vận hành Task và điểm dừng

Đầu mỗi Task: đọc AGENTS root/app, `docs/CONTENT.md`, spec và các tài liệu nguồn liên quan; `git status --short`; bảo toàn mọi thay đổi có sẵn. Không tạo worktree trừ khi người dùng yêu cầu hoặc có xung đột thực tế. Task chỉ có quyền sửa file được liệt kê hoặc caller trực tiếp cần thiết; nếu baseline khác, sửa lại plan trước khi sửa code.

Cuối mỗi Task: ghi file thay đổi, acceptance đã chứng minh, lệnh/kết quả, test bị chặn và lý do; tạo commit nhỏ chỉ khi workflow hiện tại cho phép, dùng `git add <các file của Task>` thay vì `git add .`. Không tick integration/eval bị skip. Sau đó dừng chờ Task tiếp theo. Không tự push/merge/deploy.

**ENV-STOP (áp dụng ở mọi Task):** Nếu cần thêm/chỉnh biến hoặc thiếu cấu hình cho bước phụ thuộc, hoàn tất patch config/example/docs/test offline trước; báo chính xác tên biến, mục đích, app cần restart, các bước bị chặn. Dừng và yêu cầu user tự cập nhật, chỉ tiếp tục sau khi user báo xong. Mặc định thiết kế **không cần biến mới**. Các biến có thể cần sẵn: `DATABASE_URL`, `TEST_DATABASE_URL`, `TEST_DB_SCHEMA`, `ACCESS_SECRET`, `REFRESH_SECRET`, `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`, `AGENT_CONTEXT_WINDOW_TOKENS`, `GEMINI_API_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`, `ORS_API_KEY`, `EXPO_PUBLIC_API_BASE_URL`. Không đổi model slug/provider thay user.

**DB-STOP (Task 2 và mọi schema change phát sinh):** Giao migration up/down đã review, tác động, constraint/index mới và lệnh từ guide để user chạy. User tự chạy `cd apps/backend && uv run python scripts/migrate.py upgrade --target 0013_assistant_chat_session_kind`; user tự chuẩn bị schema test bằng quy trình `scripts/setup_test_db.py` đã kiểm tra và cấu hình test role. Không áp lệnh migration production một cách máy móc lên `TEST_DATABASE_URL`. Dừng đến khi user xác nhận môi trường/schema đã chuẩn bị; sau đó agent chỉ kiểm metadata bằng SELECT và chạy test CRUD trên schema test đã kiểm an toàn. Nếu số 0013 bị chiếm, cập nhật đồng bộ filename/target trước bàn giao.

**Test có DDL:** `tests.integration.test_agent_session_kind_schema` có down/up thật; `tests.integration.test_release_schema_lifecycle` có tạo schema và chạy migrations. Không chạy chúng hoặc integration discovery/`run-ci.sh --all` dẫn tới chúng. Viết test DDL lifecycle nếu cần nhưng giao user chạy riêng; agent chạy danh sách integration CRUD đã audit. `tests.test_migrations` dùng mock engine có thể chạy offline. Không coi `migrate.py status` là hoàn toàn read-only vì runner có thể tạo tracking table.

## Bản đồ file và giao diện chung

Đường dẫn bên dưới tính từ repo root. File mới là quyết định của plan, không khẳng định đã tồn tại. Module nghiệp vụ mới giữ cấu trúc bốn file router/service/DTO/dependency; không thêm framework repository/domain.

| Vùng          | File và trách nhiệm                                                                                                                                                                                                                    |
| -------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Session        | `apps/backend/src/models/agent_sessions.py`, `modules/conversation/{agent_session_dto,conversation_service}.py`: kind/binding/history; migration 0013                                                                                 |
| Candidate      | `apps/backend/src/modules/trip/{trip_planning_service,trip_dto}.py`: compute candidate không ghi trip, kiểu snapshot/diff/dependency                                                                                                  |
| Proposal       | Tạo `apps/backend/src/modules/itinerary_proposal/itinerary_proposal_{dto,service,router,dependency}.py`: candidate persistence, snapshot confirm/cancel/get; không model call khi commit                                              |
| Chat tổng     | Tạo `apps/backend/src/modules/assistant_chat/assistant_chat_{dto,service,router,dependency}.py`, `agentic/workflows/assistant_chat/{contract,graph}.py`: session/run/du lịch/tool orchestration                                     |
| Cẩm nang      | Tạo `apps/backend/src/agentic/workflows/place_qa/{contract,graph}.py`; sửa narration service/DTO/resolver: scope gate và nguồn                                                                                                      |
| Companion      | `apps/backend/src/modules/trip_companion/companion_{dto,service,runs}.py`, `agentic/workflows/trip_companion/{graph,contract,context,compaction}.py`: giới hạn trip, RAG/proposal                                                   |
| Shared sources | `apps/backend/src/agentic/workflows/narration/graph.py`, tools/registry.py và evidence hiện có: reuse retrieval/citation, không pipeline mới                                                                                       |
| Shared memory  | `modules/memory_proposal/memory_proposal_service.py`, `agentic/memory/{reader,planning}.py`: private policy và dependency revalidation                                                                                               |
| UI             | Tạo `apps/mobile/src/features/assistant_chat/screens/AssistantChatScreen.tsx`; dùng `components/conversation/ItineraryProposalCard.tsx` và `MemorySuggestionRow.tsx` mới cho hai trợ lý; narration/companion giữ màn riêng |
| API            | Backend `src/app.py`; mobile `src/api/client/tourGuideApi.ts`, `openapi.json`, `src/api/generated/schema.ts`                                                                                                                      |
| Docs/eval      | `docs/design.md`, decisions/spec/contracts/interface/rag/database/API matrix/UC; eval harness và CI hiện có                                                                                                                          |

Các kiểu mới dùng xuyên Task được định nghĩa ở nơi sản xuất, không tạo DTO trùng contract:

- Task 3, `trip_dto.py`: `PrepareItineraryRequest` (operation create/update; profile dùng `TripProfile` hiện có; optional target_trip_id/base_version/instruction/target_days; server xác minh mọi reference), `ItineraryCandidate` (candidate_id, destination_id, operation, profile, itinerary, diff, validation, review, target_trip_id?, base_version?, dependency refs chỉ server), `CandidateDependency` (loại, opaque ref, revision/hash, binding digest/expiry; không raw memory). `CandidatePreparationResult` (status ready/no_change/needs_clarification; candidate chỉ khác null khi ready; reason và message an toàn, không raw tool error).
- Task 4, `itinerary_proposal_dto.py`: `ItineraryProposalResponse` (public fields profile/itinerary/diff/validation/review, proposal_id/revision/digest/status/expires_at/result_trip_id?), `ConfirmItineraryProposalRequest` (revision/digest/idempotency_key), `ItineraryProposalResult` (proposal + trip/version khi applied). Public DTO loại dependency refs/JWT/raw health; storage payload versioned tách public projection.
- Task 7, `assistant_chat_dto.py`: `AssistantRunRequest(content, language, client_turn_id)`, `AssistantRunResponse(run_id, agent_session_id, status, outcome, assistant_message?, trip_choices?, itinerary_proposal?, memory_suggestion?, error?)`; kiểu status/outcome theo spec §9. Follow-up action ở Task 8 ràng buộc selection turn, không dùng content model để xác nhận.

Luồng phụ thuộc: Task 1 → 2 → DB-STOP → 3 → 4; Task 5 → 6; Task 7 dùng 2/4/6; Task 8 dùng 7; Task 9 dùng 3/4/8; Task 10 dùng 6/7; Task 11 dùng 4/8/9/10; Task 12 dùng 9/11; Task 13 dùng toàn bộ 5–12; Task 14 nghiệm thu. Thực thi vẫn theo thứ tự số, không chạy song song các Task.

---

### Task 1: Chốt tài liệu nguồn, baseline và phạm vi thay thế

**Files:** Modify `docs/product/{decisions,spec}.md`, `docs/design/{contracts,application-api-matrix,interface,safety-and-privacy}.md`; tham chiếu `docs/use-cases/UC-01-trip-profile.md`, `UC-02-itinerary.md`, `UC-03-narration.md`, `UC-04-incident.md`, `UC-06-review.md`, `UC-07-memory.md` và phase plans tương ứng. Không đổi `requirement.md`.

**Interfaces:** Consumes spec và D-25/26/27. Produces quyết định mới ghi rõ thay thế phạm vi cũ, contract draft và bảng năng lực ba actor; không đánh dấu endpoint draft là đã có.

**Acceptance Criteria:** Không còn quy định cạnh tranh cho companion read-only/RAG và thời điểm xác nhận chat-plan; mọi schema/tool permission mới được nêu để team review, không diễn giải user approval thành đã có team approval.

- [ ] Step 1: Preflight baseline, đọc phase plans UC-01/02/03/04/06/07, tìm mọi caller `create_draft_plan_for_chat`, `_plan_turn`, `TripAssistant`, `chatIntent` bằng `rg`; ghi ảnh hưởng vào mục Task đang làm.
- [ ] Step 2: Viết quyết định kế tiếp sau ID thực tế lớn nhất; cập nhật source docs về preview-before-save, assistant_chat unpinned, Cẩm nang không memory và consent sau trả lời. Không tự tạo một D-number trùng.
- [ ] Step 3: Kiểm thủ công mapping mỗi yêu cầu spec §1/4/7/8 tới contract dự thảo; `git diff --check`; kỳ vọng không có whitespace error và không sửa requirement/secret.
- [ ] Step 4: Bàn giao diff tài liệu cho review nhóm theo AGENTS; chỉ đánh dấu được review khi có bằng chứng. Có thể chuẩn bị code sau đó, nhưng không áp schema/quyền mới lên shared runtime khi review nhóm còn chờ.
- [ ] Step 5: Commit tài liệu có chọn lọc và dừng ở Task 1.

### Task 2: Session assistant_chat, trace scope và migration được bàn giao

**Files:** Create `apps/backend/migrations/0013_assistant_chat_session_kind.sql`, `.down.sql`, `tests/test_assistant_chat_session.py`; Modify models/agent_sessions.py, conversation/agent_session_dto.py, conversation_service.py, runtime/context.py, trace/payload_filter.py, tools/registry.py, `scripts/setup_test_db.py`, `migrations/README.md`, `scripts/run-ci.sh`, docs/design/database.md. Tạo bốn file module assistant_chat ở bản tối thiểu chỉ có session entry point; cập nhật src/app.py. Mobile API/generated files khi backend contract có thêm kind.

**Interfaces:** Consumes Task 1. Produces `AssistantChatService.create_session(user: AuthenticatedUser, title: str | None) -> AgentSessionResponse`; `POST /api/assistant-chat/sessions` chỉ title, server đặt kind/destination/trip. Thêm actor `assistant_chat` trong Actor và permission maps; chưa cấp commit/memory-write tool.

**Acceptance Criteria:** Kind assistant_chat bắt buộc destination/trip NULL; companion trip binding/index cũ giữ nguyên. Client PATCH không đổi kind/binding. Null destination chỉ cho orchestration assistant_chat không đụng dữ liệu scoped; tool scoped vẫn bắt destination đã kiểm.

- [ ] Step 1: Viết unit `test_assistant_session_is_unpinned`, `test_cannot_patch_kind_or_trip`, `test_reviewers_keep_read_only`, `test_null_scope_cannot_call_destination_tool`; assert 422 cho trường thừa và permission_denied cho tool sai scope. Mock session/trace sink, không DDL.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(response.kind, "assistant_chat")
self.assertIsNone(response.trip_id)
self.assertIsNone(response.destination_id)
scoped_tool.assert_not_called()
```

- [ ] Step 2: Run backend `uv run --locked python -m unittest tests.test_assistant_chat_session -v`; kỳ vọng FAIL vì interface/kind chưa có, không phải lỗi cấu hình.
- [ ] Step 3: Implement service/DTO/schema checks và migration up/down. Down phải từ chối khi còn assistant_chat rows thay vì xóa dữ liệu; ghi remediation thủ công vào README. Cập nhật test-schema migration allowlist thêm 0013, không chạy setup. Trace xã giao trip/destination NULL, events có data query phải có scope thật.
- [ ] Step 4: Run unit trên và `tests.test_agent_session_kind tests.test_agentic_tool_registry tests.test_agentic_trace`; kỳ vọng PASS. Sinh/check generated mobile contract sau khi endpoint registered; không nối lối vào người dùng lúc này.
- [ ] Step 5: **DB-STOP:** giao up/down và lệnh user-run đã nêu; dừng trước mọi DB integration. Nếu cần config, dùng ENV-STOP. Chỉ sau xác nhận của user mới SELECT kiểm constraints và chạy test CRUD session trên test schema; không gọi test down/up.
- [ ] Step 6: Ghi trạng thái review/migration/test thực tế, commit Task và dừng. Không đánh dấu Task complete nếu DB verification còn bị chặn.

### Task 3: Tạo candidate itinerary không ghi trip, giữ dependencies

**Files:** Modify `apps/backend/src/modules/trip/{trip_planning_service,trip_dto,trip_service}.py`, `modules/memory_proposal/memory_proposal_service.py`, `agentic/memory/planning.py`; Create `apps/backend/tests/test_itinerary_candidate.py`; Modify tests/test_planner_agent_refactor.py, scripts/run-ci.sh.

**Interfaces:** Consumes Task 2 runtime; produces `TripPlanningService.prepare_candidate(user: AuthenticatedUser, body: PrepareItineraryRequest, *, session_id: UUID) -> CandidatePreparationResult`. Ready chứa ItineraryCandidate, no_change/needs_clarification không chứa candidate và được hai trợ lý chuyển thành phản hồi an toàn, không gọi issue. Produces `MemoryProposalService.validate_itinerary_dependencies(user: AuthenticatedUser, candidate: ItineraryCandidate) -> None`, raises HTTP 409 on missing/changed/revoked dependencies. Existing public create/replan APIs keep semantics.

**Acceptance Criteria:** Prepare không INSERT/UPDATE trip_states hoặc booking; candidate valid qua planner/validator/reviewer; no-op không tạo candidate ghi. Candidate UUID chưa là authenticated trip ID; trace create preview trip_id=None và destination thật. Private constraints chỉ dùng cục bộ.

- [ ] Step 1: Viết `test_prepare_new_trip_does_not_persist`, `test_update_preview_preserves_completed_and_booked_slots`, `test_preview_trace_has_no_unpersisted_trip_fk`, `test_sensitive_dependencies_do_not_enter_prompt_or_metadata`; mock ghi trip để fail nếu được gọi, assert planner≤4/review≤2 và no-op trả clarification thay vì proposal.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(prepared.status, "ready")
self.assertIsNotNone(prepared.candidate)
trip_write.assert_not_called()
self.assertTrue(all(event.trip_id is None for event in create_preview_events))
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_itinerary_candidate -v`; kỳ vọng FAIL trên prepare_candidate chưa có.
- [ ] Step 3: Tách computation khỏi `_create_itinerary`/persistence bằng phần lõi hiện có, không sao chép planner. Define candidate/result DTO/diff do server tính, validate ready iff có candidate; no-op trả no_change, chỉnh thay đổi chưa hỗ trợ trả needs_clarification với reason ổn định. Tasks 9/11 chỉ gọi issue khi result.status=ready; không suy route từ message. Dependency version dùng updated_at/hash hiện có, không thêm cột version chỉ để lưu dependency. Reject incident pending hoặc chỉnh ngày/thời lượng chưa được backend hỗ trợ bằng lý do rõ ràng.
- [ ] Step 4: Implement dependency revalidation trên memory còn hạn/chưa xóa, trip-only JWT/profile binding và is_active; test clock 15 phút so với itinerary 30 phút và đổi JWT. Không gia hạn binding. Với create candidate chưa có trip, không cấp trip-only binding bằng stub trip; nếu cần sensitive input chưa có flow hợp lệ thì trả clarification/consent hiện có, không tự bỏ constraint.
- [ ] Step 5: Run tests.test_itinerary_candidate, tests.test_planner_agent_refactor, tests.test_planner_memory_context, tests.test_memory_trip_only, tests.test_itinerary_api; kỳ vọng PASS offline. Không coi dùng mock là chứng minh transaction DB.
- [ ] Step 6: Commit Task; dừng.

### Task 4: Proposal API và xác nhận nguyên tử đúng snapshot

**Files:** Create bốn file `apps/backend/src/modules/itinerary_proposal/itinerary_proposal_{dto,service,router,dependency}.py`, `tests/test_itinerary_proposal.py`, `tests/integration/test_itinerary_proposal_api.py`; Modify trip_service.py, conversation/message_dto.py, conversation_service.py, src/app.py, scripts/run-ci.sh; mobile tourGuideApi.ts, generated contract, tests/api.integration.bun.test.ts.

**Interfaces:** Consumes Task 3 candidate/validation. Produces `ItineraryProposalService.issue(user, session_id, candidate) -> ItineraryProposalResponse`, `get(user, session_id, proposal_id) -> ItineraryProposalResponse`, `confirm(user, session_id, proposal_id, body: ConfirmItineraryProposalRequest) -> ItineraryProposalResult`, `cancel(user, session_id, proposal_id) -> ItineraryProposalResponse` (all async; user: AuthenticatedUser, IDs UUID). Routes `/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}` GET and POST `/confirm`, `/cancel`. Issue chỉ service nội bộ, không cho client nộp candidate.

**Acceptance Criteria:** Chỉ service ghi snapshot candidate trong message metadata có schema_version; public DTO bỏ dependency/JWT/private fields. Row locks session → proposal message → trip → memory dependencies theo thứ tự cố định; một transaction ngắn lưu trip + applied result. Candidate change yêu cầu digest/revision mới; 30 phút expiry; retry idempotent không planner.

- [ ] Step 1: Viết `test_confirm_applies_exact_preview_without_model`, `test_stale_digest_or_version_is_conflict`, `test_cross_owner_session_trip_and_proposal_are_rejected`, `test_dependency_revoked_before_confirm`, `test_replay_returns_original_result`; assert commit không gọi model/tool HTTP. Thêm test `test_generic_message_history_never_exposes_proposal_storage`: gọi list/get history, session plan-state và hydration hiện có, assert không có dependency refs/JWT/internal candidate, kể cả metadata bị giả mạo hoặc schema_version không hỗ trợ; public preview vẫn đọc được qua projection. Idempotency key gắn owner/session/proposal/action/payload, mismatch 409; validate digest server tự tính từ canonical payload, không tin digest client.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(first.proposal.result_trip_id, replay.proposal.result_trip_id)
self.assertEqual(trips_after - trips_before, 1)
planner.assert_not_called()
self.assertNotIn("dependency_refs", history_response_text)
self.assertNotIn(str(private_dependency_ref), history_response_text)
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_itinerary_proposal -v`; kỳ vọng FAIL vì service chưa có.
- [ ] Step 3: Implement proposal state machine/storage projection và transactional apply. Áp public projection allowlist tại ConversationService._to_message_response và mọi history/hydration/plan-state serializer liên quan; không copy nguyên metadata_json rồi chỉ xóa một key. Không phá safe legacy metadata mà UI đang dùng. Không dùng TripService.create_trip hiện có vốn tự commit bên trong transaction mới: thêm `apply_itinerary_candidate(user_id: str, candidate: ItineraryCandidate) -> TripResponse` không commit, chỉ được service confirm gọi sau kiểm quyền; tạo ID candidate trên INSERT hoặc OCC update. Rollback cả applied marker nếu ghi trip lỗi. Không gọi external API khi giữ locks; evidence hết hạn thì conflict và reprepare, không làm mới candidate lén.
- [ ] Step 4: Integration trên schema đã user chuẩn bị: test `test_two_confirms_commit_once`, `test_disconnect_after_commit_replay`, `test_cancel_confirm_race`, `test_trip_deleted_or_changed`, `test_failure_rolls_back_trip_and_marker`. Assert đúng một trip/version increment và không orphan/stub trip. Run `uv run --locked python -m unittest tests.integration.test_itinerary_proposal_api -v`; không skip được tính PASS.
- [ ] Step 5: Generate/check OpenAPI; thêm generated wrappers `getItineraryProposal`, `confirmItineraryProposal`, `cancelItineraryProposal` và integration HTTP envelope/401/409/422. Run `bun run test:integration` từ mobile; fixture launcher chỉ synthetic process env, không sửa `.env`.
- [ ] Step 6: Run unit, API check, docs contract update, commit và dừng. Nếu metadata/transaction buộc đổi schema, chuẩn bị migration review rồi DB-STOP; không lén thêm bảng.

### Task 5: Cẩm nang chỉ hỏi đáp địa điểm và chặn ngoài phạm vi trước RAG

**Files:** Create `apps/backend/src/agentic/workflows/place_qa/{contract,graph}.py`, `tests/test_place_qa_scope.py`; Modify narration service/DTO, services/narration_context.py, tests/test_narration_context.py, tests/integration/test_narration_api.py, scripts/run-ci.sh; mobile NarrationChatScreen.tsx, tests/NarrationChatScreen.test.tsx, e2e/narration-chat.spec.ts, API/generated contract.

**Interfaces:** Consumes existing NarrationGraph/runtime. Produces `PlaceQaGraph.classify(question: str, *, poi_ids: tuple[str, ...], history: tuple[NarrationTurn, ...]) -> PlaceQaDecision` async; decision routes knowledge/clarification/out_of_scope, không có greeting/thanks. Mixed intent có câu hỏi địa điểm thì bỏ qua phần chào/cảm ơn và chỉ trả lời câu hỏi; không thêm acknowledgement xã giao. Only knowledge invokes resolver/RAG. `NarrationResponse.outcome` optional for old responses.

**Acceptance Criteria:** Hello/cảm ơn/coding thuần túy trả out_of_scope với câu cố định: “Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.”; không gọi retrieval/tool dữ liệu hoặc MemoryReader/MemoryProposalService, không chào đáp lại theo POI. Câu hỗn hợp chào+hỏi POI chỉ trả lời câu hỏi có nguồn. Lượt ngoài phạm vi không ghi đè POI/topic metadata. NarrationReader tạo bài vẫn dùng knowledge route rõ ràng, không phá tính năng đọc.

- [ ] Step 1: Test `test_hello_is_out_of_scope_even_with_selected_poi`, `test_thanks_only_returns_scope_notice`, `test_unrelated_with_poi_name_is_out_of_scope`, `test_out_of_scope_does_not_resolve_pending_poi`, `test_followup_after_scope_notice_keeps_knowledge_topic`, `test_greeting_with_place_question_only_answers_place_question`; assert RAG/trip/memory call_count=0 khi không cần, và resolver nhận câu nguyên nghĩa sau scope gate.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(response.outcome, "out_of_scope")
self.assertEqual(response.answer, "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.")
self.assertEqual(response.citations, ())
retrieve.assert_not_called()
memory_read.assert_not_called()
memory_propose.assert_not_called()
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_place_qa_scope tests.test_narration_context -v`; kỳ vọng test mới FAIL trên hiện trạng.
- [ ] Step 3: Implement scope gate structured model theo chủ đề địa điểm, không thêm nhánh/regex Hello riêng; loại lỗi schema/provider khỏi fallback knowledge. Nhánh out_of_scope dùng câu nhắc phạm vi cố định ở Acceptance Criteria; câu có lời chào nhưng kèm câu hỏi địa điểm vẫn đi knowledge. Giữ context giải tham chiếu; tách redaction an toàn khỏi việc tạo memory proposal. Câu hỏi trip/booking trả hướng dẫn mở trợ lý chuyến đi, không tìm trip. Classifier không được truyền toàn context itinerary.
- [ ] Step 4: DTO/API generate/check rồi UI hiển thị lời nhắc out_of_scope như phản hồi phạm vi, không badge thiếu bằng chứng giả; kiểm UI không hiện memory card hoặc tự giới thiệu POI. Test Hello → nhắc phạm vi → câu POI → trả lời có nguồn → cảm ơn → nhắc phạm vi → hỏi tiếp vẫn giữ chủ đề, cùng ca Hello kèm câu hỏi POI và provider error.
- [ ] Step 5: Run backend tests trên + tests.test_narration + tests.integration.test_narration_api (sau DB gate); mobile lint/typecheck/api:check-generated/test và `bun run test:integration`; E2E `bun run test:e2e -- e2e/narration-chat.spec.ts`.
- [ ] Step 6: Commit và dừng.

### Task 6: Facts địa điểm có provenance và citation đúng field

**Files:** Modify place_qa/{contract,graph}.py, narration/graph.py, destination_registry.py và tools/get_poi hoặc get_opening_hours khi cần giữ provenance sẵn có, narration DTO; Create `apps/backend/tests/test_place_qa_sources.py`; Modify mobile guide/components/NarrationSources.tsx và tests/NarrationChatScreen.test.tsx; docs/design/rag.md, API/generated files, scripts/run-ci.sh.

**Interfaces:** Consumes Task 5 decision và existing citation checker. Produces server evidence projection cho POI facts: evidence_id, source_type, field, value/status, source reference/URL; reuse DTO citation hiện có bằng backward-compatible extension, không DTO thứ hai trùng shape. `PlaceQaGraph.answer(decision: PlaceQaDecision) -> NarrationResponse` async dispatches RAG/catalog provenance.

**Acceptance Criteria:** Facts lịch sử qua RAG/checker; giá/giờ từ backend chỉ công bố khi nguồn hỗ trợ đúng field. `source_urls` chung của POI không tự chứng minh giá/giờ. Thiếu/mâu thuẫn provenance thì báo rõ, không sửa dataset để pass test.

- [ ] Step 1: Test `test_hours_require_field_provenance`, `test_price_null_is_unverified`, `test_model_url_or_chunk_not_in_evidence_is_rejected`, `test_partial_answer_keeps_supported_claims`, `test_cross_destination_evidence_is_rejected`; fake corpus/tool chứa injection không đổi route/permissions.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertTrue(response.insufficient_evidence)
self.assertEqual(response.citations, ())  # case: price has no field-level provenance
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_place_qa_sources -v`; kỳ vọng FAIL vì evidence mapping chưa có.
- [ ] Step 3: Dùng registry/source inventory đã có, ánh xạ citation server-side; không cho model viết URL. Giữ insufficient_evidence khác provider_unavailable/generation_failed. Không coi opening hours null thành đóng cửa hoặc giá null thành miễn phí.
- [ ] Step 4: Generate/check contract; UI citation mở đúng nguồn, không render URL model tự chế hoặc label backend chung chung thành verified. Giữ renderer citations legacy.
- [ ] Step 5: Run tests.test_place_qa_sources, tests.test_narration, tests.test_uc03_narration_eval và mobile required checks/test; nếu thay HTTP wrapper run integration. Chưa chạy live eval nếu config cần cập nhật — ENV-STOP.
- [ ] Step 6: Commit và dừng.

### Task 7: Chat tổng du lịch tự nhiên qua API và màn riêng

**Files:** Extend bốn file module assistant_chat từ Task 2; Create `agentic/workflows/assistant_chat/{contract,graph}.py`, `tests/test_assistant_chat_graph.py`, `tests/test_assistant_chat_api.py`, `tests/integration/test_assistant_chat_api.py`; Modify runtime dependencies/tools permission maps/trace events, scripts/run-ci.sh. Create mobile `features/assistant_chat/screens/AssistantChatScreen.tsx`, styles nếu cần; Modify navigation/types.ts, tourGuideApi.ts/generated; Create tests/AssistantChatScreen.test.tsx, e2e/assistant-chat.spec.ts.

**Interfaces:** Consumes Task 2 session, Task 6 grounded answering. Produces async `AssistantChatGraph.run(body: AssistantRunRequest, *, history: tuple[BaseMessage, ...]) -> AssistantTurnResult`; service `start_run(user, session_id, body) -> AssistantRunResponse`, `get_run(user, session_id, run_id) -> AssistantRunResponse`, `cancel_run(user, session_id, run_id) -> AssistantRunResponse`. Routes POST/GET `/api/assistant-chat/sessions/{session_id}/runs[/{run_id}]`, POST `/{run_id}/cancel`. Generated wrappers `createAssistantChatSession`, `startAssistantChatRun`, `getAssistantChatRun`, `cancelAssistantChatRun`.

**Acceptance Criteria:** Hello/trò chuyện/lời khuyên du lịch chung hoạt động không destination; coding/ngoài du lịch bị từ chối. Facts scoped gọi shared services khi destination rõ; thiếu thì hỏi. Tối đa bốn vòng tool, unknown/forbidden tool bị chặn; service persist safe messages, client_turn_id dedup và owner-bound polling/cancel.

- [ ] Step 1: Test `test_hello_uses_no_destination_tools`, `test_pack_luggage_advice_is_in_scope`, `test_coding_is_out_of_scope`, `test_unsupported_destination_does_not_invent_facts`, `test_tool_limit_and_schema_error_do_not_fall_back`, `test_retry_turn_and_other_owner_poll`, `test_health_and_private_input_never_reaches_model_or_persisted_message`; assert model nhận câu đã lọc, không có raw health/private input trong history/trace/metadata ngay từ Task 7, chưa cần suggestion UI. Assert tool counts, correct scope and no trip mutation.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(response.outcome, "greeting")
self.assertEqual(destination_tool.call_count, 0)
self.assertNotIn(private_input, captured_model_and_history_text)
self.assertEqual(trip_write.call_count, 0)
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_assistant_chat_graph tests.test_assistant_chat_api -v`; kỳ vọng FAIL vì run chưa có.
- [ ] Step 3: Tái sử dụng prepare_memory_input/privacy filter trước classifier, history/model, trace và ghi message ngay trong Task này; toàn câu bị redact thì trả acknowledgement an toàn, không send raw input. Chưa phát memory suggestion đến Task 12. Implement bounded graph và server-selected capabilities; dụng job-in-process pattern hiện có với TTL/capacity/cancel/error rõ, không giữ request session giữa background tasks. State serializable, runtime/session qua closure như house pattern. Dùng giới hạn hiện có của companion cho run registry: TTL900 giây sau hoàn tất, tối đa256 records,2 active/user,32 active toàn process,12 progress steps; một active run/session. Không sửa các giới hạn planner job riêng hiện có. Replay cùng client_turn_id không nhân message; DB gate kiểm message dedup khi retry sau worker restart.
- [ ] Step 4: Generate/check; tạo AssistantChatScreen dùng shared ChatBubble/composer/states. Input content strip/nonblank, max1000 ký tự theo companion; language auto/vi/en, client_turn_id 8–64 ký tự theo pattern hiện có; Pydantic extra=forbid. Đăng ký route riêng nhưng chưa chuyển home/history/legacy trong Task này; dùng route test để nghiệm thu trước cutover. Không thêm env feature flag.
- [ ] Step 5: Run backend unit + tests.integration.test_assistant_chat_api; mobile required checks/test/integration và `bun run test:e2e -- e2e/assistant-chat.spec.ts`. Assert unauthorized/conflict/unavailable UI và cancel/restart không tự replay POST.
- [ ] Step 6: Commit và dừng.

### Task 8: Tìm/chọn trip của owner và context có giới hạn

**Files:** Modify assistant_chat service/DTO/graph, trip_service.py, conversation message projection; Create `apps/backend/tests/test_assistant_chat_trip_selection.py`; Modify tests/integration/test_assistant_chat_api.py, mobile AssistantChatScreen.tsx, tourGuideApi.ts/generated, tests/AssistantChatScreen.test.tsx; scripts/run-ci.sh.

**Interfaces:** Consumes Task 7 run. Produces `AssistantChatService.find_trip_choices(user: AuthenticatedUser, session_id: UUID, query: str, *, cursor: str | None = None) -> TripChoicePage` async; `TripChoicePage`/`TripChoice` in assistant_chat_dto.py: page có items/cursor/selection_turn_id; mỗi item chỉ ID/title/destination/dates. POST `/api/assistant-chat/sessions/{session_id}/trip-selection` body selection_turn_id/trip_id; service `select_trip(user, session_id, selection_turn_id, trip_id) -> AgentSessionResponse` async. Selection lưu server metadata, không gán trip_id vào assistant_chat session row.

**Acceptance Criteria:** Search owner AND enabled destinations, không dùng list_trips unfiltered rồi lọc sau model. 0 → báo không tìm thấy, 1 rõ → chọn, nhiều → hỏi chọn trước khi đọc detail. Selection không thể đổi owner hoặc phá unpinned session.

- [ ] Step 1: Test `test_many_matches_do_not_load_trip_detail`, `test_other_owner_or_disabled_destination_not_returned`, `test_choice_must_belong_to_current_selection_turn`, `test_switch_trip_excludes_previous_context`; assert SQL filter/scope và không lấy mọi TripStateModel vào prompt.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertGreater(len(page.items), 1)
load_trip_detail.assert_not_called()
self.assertTrue(all(item.destination_id in enabled_ids for item in page.items))
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_assistant_chat_trip_selection -v`; kỳ vọng FAIL vì selection API chưa có.
- [ ] Step 3: Implement search paginated tại service, tránh thay semantics list_trips cho mọi caller chỉ để thêm chatbot. Context server nạp đúng trip/version đã chọn; model không quyết định owner. IDs từ action vẫn kiểm owner/expiry/destination; stale choice thì hỏi chọn lại.
- [ ] Step 4: Generate/check; render thẻ chọn trip có ngày/điểm đến để phân biệt tên trùng; chọn gửi structured action, không nhắn tên trip làm giả selection. Test không render details trước chọn.
- [ ] Step 5: Run focused unit/DB API + mobile required checks/test/integration; thêm E2E nhiều chuyến và đổi chuyến. Kiểm trang tiếp theo vẫn ổn khi trip mới xuất hiện.
- [ ] Step 6: Commit và dừng.

### Task 9: Tạo chuyến từ Chat tổng bằng preview thực tế

**Files:** Modify assistant_chat graph/service/DTO, reuse plan_chat/{nodes,questions,merge}.py khi phù hợp; Create tests/test_assistant_chat_create_preview.py; Modify integration/test_assistant_chat_api.py; Create mobile `src/components/conversation/ItineraryProposalCard.tsx`, `tests/ItineraryProposalCard.test.tsx`; Modify AssistantChatScreen.tsx, tourGuideApi.ts/generated, e2e/assistant-chat.spec.ts; scripts/run-ci.sh.

**Interfaces:** Consumes prepare_candidate Task 3, issue/get/confirm/cancel Task 4 và run/selection Tasks 7–8. Produces `AssistantTurnResult.itinerary_proposal` and pending intake state stored versioned; generated card props `proposal: ItineraryProposalResponse`, `onConfirm`, `onCancel`, `busy` (types from generated schema).

**Acceptance Criteria:** Hỏi một field thiếu mỗi lượt, không hỏi lại field đã có. Generate candidate và reviewer trước khi bật nút xác nhận; chưa có trip row trước confirm. Card chứa hồ sơ, lịch theo ngày/stop, warnings/findings, statuses/null đúng và expiry; confirmation không chạy planner lần hai.

- [x] Step 1: Test `test_intake_short_reply_uses_pending_field_only`, `test_hello_ok_do_not_fill_or_confirm`, `test_mid_intake_question_preserves_draft`, `test_create_shows_itinerary_before_trip_insert`, `test_revision_change_invalidates_old_confirmation`; test draft 24h/proposal 30m bằng clock cố định.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(response.itinerary_proposal.status, "awaiting_confirmation")
self.assertEqual(trips_after_preview, trips_before_preview)
self.assertGreater(len(response.itinerary_proposal.itinerary.days), 0)
```

- [x] Step 2: Run `uv run --locked python -m unittest tests.test_assistant_chat_create_preview -v`; kỳ vọng FAIL ở route create chưa nối.
- [x] Step 3: Nối intake logic có sẵn nhưng không gọi old approve→job-save. Branch CandidatePreparationResult theo status, chỉ issue khi ready; no_change/needs_clarification trả giải thích và giữ các field hợp lệ. Đủ thông tin thì prepare/issue, tiến độ thật trong run hiện có; partial failure không lưu trip. Model câu `OK` không gọi confirm endpoint.
- [x] Step 4: Nối card và confirm/cancel wrappers. Sau mất response tải GET proposal để đối soát; nút cũ disabled khi expired/superseded/applied. Tạo trip mới chỉ hiện PlanBoardCard sau applied result, không giả card đã lưu trong preview.
- [ ] Step 5: Run focused unit/integration + card/screen tests và mobile required checks; E2E create-preview→cancel, create-preview→confirm, mất response sau confirm và proposal mới thay cũ. Assert DB row counts, không chỉ text UI.
- [x] Step 6: Commit và dừng. Commit `df58aa2`; Step 5 vẫn giữ chưa tick đầy đủ theo giới hạn nghiệm thu bên dưới.

**Evidence Task 9:** [Báo cáo triển khai và giới hạn nghiệm thu](../../reports/2026-12-15-task9-create-preview.md). Code/backend/component/HTTP checks đã có; Step 5 chưa tick đầy đủ vì browser preview journey và LLM live chưa nghiệm thu. Không bắt đầu Task 10.

### Task 10: Companion hỗ trợ RAG và tư vấn trong đúng chuyến

**Files:** Modify companion service/DTO/dependency, graph/contract/context/compaction, tools/registry.py, trace payload maps; tests/test_trip_companion_{graph,context,service,api}.py; mobile CompanionMessage.tsx, TripCompanionScreen.tsx, tests/TripCompanionScreen.test.tsx; API/generated files, e2e/trip-companion.spec.ts.

**Interfaces:** Consumes shared grounded answering Task 6. Produces companion citation `source_type=knowledge` theo evidence/checker hiện có, bounded read capability cho POI trong itinerary hoặc candidate liên quan cùng destination; giữ existing start/get/cancel routes.

**Acceptance Criteria:** Hello và tư vấn chuẩn bị theo trip không bị prompt read-only cũ từ chối; facts cần nguồn vẫn grounded. Trip khác bị chặn cả ở lời nhắc và tool args/context; không cấp retrieve_knowledge tự do ngoài scope chuyến.

- [x] Step 1: Test `test_greeting_is_not_out_of_scope`, `test_trip_packing_advice`, `test_history_of_itinerary_poi_is_grounded`, `test_unrelated_poi_asks_purpose`, `test_other_trip_id_cannot_expand_scope`, `test_corpus_injection_does_not_change_binding`; assert destination/trip/source IDs.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertTrue(any(c.source_type == "knowledge" for c in result.citations))
self.assertEqual(rag_context.trip_id, current_trip_id)
self.assertEqual(rag_context.destination_id, current_destination_id)
```

- [x] Step 2: Run `uv run --locked python -m unittest tests.test_trip_companion_graph tests.test_trip_companion_context -v`; kỳ vọng ca mới FAIL trước mở rộng.
- [x] Step 3: Mở rộng system policy/capability qua server context. Candidate POI liên quan cần mục đích sửa chuyến cụ thể; không mở toàn quyền đọc một trip khác cùng owner. Giữ max four tool rounds, validate citations/actions do server dựng.
- [x] Step 4: Generate/check; render citation tri thức trong companion bằng component hiện có, không hiển thị lịch sử model như evidence. Giữ một active companion/trip và versioned trip state refresh.
- [x] Step 5: Run companion unit/API + focused integration CRUD sau audit; mobile required checks/test/integration; browser/E2E được người dùng miễn để tự manual test. Assert generic coding refused và trip advisory supported.
- [x] Step 6: Commit và dừng. Commit `4cefd9e`; không chuyển Task 11.

**Evidence Task 10:** [Báo cáo và manual checklist](../../reports/2026-12-15-task10-companion-knowledge.md). Chưa nghiệm thu LLM live; browser theo yêu cầu người dùng tự kiểm tra.

### Task 11: Sửa chuyến qua hai trợ lý với diff và xác nhận riêng

**Files:** Modify assistant_chat graph/service/DTO và companion graph/contract/service/DTO, itinerary_proposal service; Create `apps/backend/tests/test_chat_itinerary_update.py`; Extend integration/test_itinerary_proposal_api.py; mobile ItineraryProposalCard.tsx, AssistantChatScreen.tsx, TripCompanionScreen.tsx và screen/card tests; API/generated files, scripts/run-ci.sh.

**Interfaces:** Consumes Task 4 update apply, Task 8 selected trip, Task 9 card, Task 10 companion scope. Produces update proposal bằng cùng prepare_candidate/issue API; companion target always from verified route context, assistant target only selected trip. Không tạo tool confirm.

**Acceptance Criteria:** Diff thêm/bỏ/đổi giờ/POI/chi phí do server tính; target_days đúng. Completed/booked slots giữ nguyên; incident đang pending trả conflict; no-op báo không đổi; change-duration chưa hỗ trợ không được claim đã sửa.

- [ ] Step 1: Test `test_companion_cannot_target_another_trip`, `test_general_requires_selection_before_update`, `test_completed_and_confirmed_booking_unchanged`, `test_pending_incident_blocks_update`, `test_noop_and_unsupported_duration_are_truthful`, `test_ok_is_not_confirmation`; assert trip version không đổi trước confirm.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(trip_after_preview.version, trip_before.version)
self.assertEqual(confirmed_booking_before, confirmed_booking_after)
self.assertEqual(completed_slots_before, completed_slots_after)
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_chat_itinerary_update -v`; kỳ vọng FAIL ở route đề xuất update chưa nối.
- [ ] Step 3: Nối model decision prepare-update tới server service; xử lý CandidatePreparationResult như Task 9, không dereference candidate khi status không ready; validate current trip version và permissible target days, render review findings. Thay instruction có ảnh hưởng candidate supersede proposal trước đó; câu xã giao không supersede.
- [ ] Step 4: Hai màn dùng chung card nhưng copy rõ “Lưu thay đổi lịch trình”; booking yêu cầu approval riêng hiện có, không button đồng ý gộp. Conflicting version hiển thị cần xem lại bản mới; không tự replan+commit.
- [ ] Step 5: Run unit/integration với double-confirm/cancel-race/rollback/memory-dependency expiry, mobile required checks/test/integration và hai E2E chat. Kiểm ngày quá khứ, slot ID đã bị xóa và itinerary version đổi giữa hai màn.
- [ ] Step 6: Commit và dừng.

### Task 12: Đề nghị lưu sở thích sau câu trả lời, có Lưu/Hủy

**Files:** Modify assistant_chat service, companion service, memory_proposal service/reader/planning, legacy deferral chỉ ở caller cần chuyển; tests/test_memory_{flow,proposals,trip_only}.py; Create tests/test_chat_memory_suggestion.py; mobile Create `src/components/conversation/MemorySuggestionRow.tsx`, `tests/MemorySuggestionRow.test.tsx`; Modify profile/components/MemorySuggestionDialog.tsx (nơi export useMemorySuggestion) khi cần, hai screen trợ lý và tests/fixtures/memorySuggestion.ts; scripts/run-ci.sh.

**Interfaces:** Consumes existing `MemoryProposalResultResponse`/confirm/decline and Task 3 dependency checker. Produces optional memory_suggestion sau completed answer; shared UI props dùng generated existing memory DTO, không parallel response shape. Existing sensitive consent/conflict dialog remains authority.

**Acceptance Criteria:** Explicit preference mới → câu đề nghị + Lưu/Hủy; trip logistics/giả định không tạo global memory. Current instruction thắng memory; memory không hợp lệ bị loại khỏi context, confirm itinerary kiểm lại như Task 4. Cẩm nang tuyệt đối không đọc/đề nghị memory.

- [ ] Step 1: Test `test_suggestion_after_answer_without_write`, `test_trip_budget_is_not_global_preference`, `test_decline_does_not_cancel_itinerary`, `test_sensitive_save_requires_separate_consent`, `test_expired_or_changed_jwt_disables_old_proposal`, `test_deleted_memory_not_restored_by_history`, `test_place_qa_never_invokes_memory`; assert insert chỉ sau confirm đúng owner.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(result.memory_suggestion.status, "proposed")
memory_insert.assert_not_called()
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_chat_memory_suggestion tests.test_memory_proposals -v`; kỳ vọng ca mới FAIL trước nối flow mới.
- [ ] Step 3: Reuse prepare_memory_input redaction trước classifier/model/message persistence; chỉ phát proposal sau trả lời an toàn. Nếu toàn câu bị redact thì trả acknowledgement/hỏi rõ an toàn rồi suggestion, không send raw health. Suggestion failure không rollback answer hoặc applied trip. Pending sensitive content chỉ RAM, không metadata/history replay.
- [ ] Step 4: Row có câu “Tôi thấy …, bạn có muốn lưu …?” và hai nút. Lưu gọi existing consent/conflict flow; Hủy gọi decline. Tên accessibility phân biệt Lưu sở thích / Lưu lịch trình. Không đề nghị lặp cùng phát biểu đã hủy/lưu; sau restart/expiry không tự tạo lại từ raw private history.
- [ ] Step 5: Run focused memory unit + tests.integration.test_memory_api và proposal integration cases, mobile required checks/test/integration. UI assert answer hiển thị trước suggestion và sensitive save chưa consent không tạo memory; normal TTL90/sensitive TTL30 giữ nguyên.
- [ ] Step 6: Commit và dừng.

### Task 13: Chuyển lối vào, lịch sử legacy và compaction an toàn

**Files:** Modify mobile App.tsx, navigation/types.ts và navigation stacks thực tế sau `rg`, home/assistant entry caller, conversation/screens/{AgentSessionsScreen,AgentSessionDetailScreen,TripAssistantScreen}.tsx, guide NarrationChatScreen.tsx; backend conversation service/message DTO, narration service/router/chat_plan_job_manager.py, assistant graph history, companion compaction; Create tests/test_chatbot_cutover.py; extend existing UI/E2E history tests, scripts/run-ci.sh; docs/design/interface.md.

**Interfaces:** Consumes Tasks 5–12. Produces server-projected session capability `legacy_general_chat` dựa metadata đã kiểm, không dựa title; new assistant_chat kind route mới. Legacy send/approve trả 409 với safe guidance, existing history GET vẫn đọc được. Safe legacy intake có thể làm seed cho phiên mới qua explicit action, không mang approval/private content.

**Acceptance Criteria:** New general chat vào AssistantChatScreen; Guide vào PlaceQa, itinerary vào companion. Không auto-migrate kind hoặc nối history. Proposal legacy chưa xác nhận bị superseded/rejected, kể cả client cũ gọi API cũ. Compaction không trộn context chuyến khi đổi selection và không mất reference proposal.

- [ ] Step 1: Test `test_legacy_approval_rejected_after_cutover`, `test_legacy_title_cannot_switch_kind`, `test_existing_trips_and_history_remain_readable`, `test_compaction_keeps_pending_field_but_not_other_trip_context`, `test_restart_does_not_replay_pending_create`; fake worker trạng thái queued/running/committed/unknown; test `test_cutover_refuses_restart_with_unsettled_authorized_jobs` phải chặn enable/restart khi còn active/unknown, chỉ cho qua khi quiesce đã xác nhận và mọi kết quả terminal được đối soát.
  Ví dụ assertion bắt buộc cho các test Step 1 (fixtures/spies được tạo trong test, không gọi dịch vụ thật):

```python
self.assertEqual(legacy_approve_response.status_code, 409)
self.assertEqual(legacy_history_response.status_code, 200)
self.assertFalse(cutover_ready_with_unsettled_job)
self.assertNotIn(previous_trip_private_context, active_model_prompt)
```

- [ ] Step 2: Run `uv run --locked python -m unittest tests.test_chatbot_cutover -v`; kỳ vọng FAIL trước cutover guards.
- [ ] Step 3: Tách legacy readers khỏi entry mới; server chặn tạo general-chat/job legacy mới trong code mới. Quy trình cho runtime cũ là **external maintenance/quiesce do người dùng vận hành**: trước deploy, chặn admission POST legacy gây ghi (cả /api/narration, /api/narration/runs và generic message writer liên quan) tại lớp truy cập đang có; vẫn cho poll/GET để đối soát. Không thêm provider/ingress mới trong Task. Nếu môi trường không có cách chặn admission độc lập với restart, dừng tại cutover để người dùng xác định cách bảo trì, không giả định chỉ đóng app là đã chặn mọi client cũ. Đối với authorized job cũ, cung cấp read-only status/result reconciliation bằng endpoint hiện có, không sinh job mới. **CHAT_PLAN_JOBS.shutdown() hiện cancel/settle interrupted, **không phải drain**; không dùng shutdown/restart để thay bước chờ job kết thúc. Không bật cutover trên shared runtime khi còn job chưa đối soát**; ghi thủ tục Task 14 cho user vận hành/restart, không tự chạy SQL supersede hàng loạt.
- [ ] Step 4: Trong service, pending legacy proposal chưa xác nhận được đánh dấu superseded khi truy cập dưới lock; old approve cũng luôn kiểm guard, không chỉ UI. Có thể giữ archived history read-only không xóa. Hết pending/worker drain thì route mới hoạt động sau deployment/restart do user thực hiện.
- [ ] Step 5: Generate/check nếu DTO history đổi; test các entry home/assistant/guide/itinerary/history với Mobile/Tablet, old/new citations, navigation back, source URL, error states và accessibility. Run backend focused tests + mobile required checks/test/integration và ba E2E files đã tạo.
- [ ] Step 6: Commit Task và dừng; ghi rõ trạng thái code-ready khác shared cutover chưa chạy.

### Task 14: Regression, eval thật và hướng dẫn vận hành cuối

**Files:** Create `docs/reports/2026-12-15-travel-chatbots-acceptance.md`; Modify eval fixtures tương ứng UC01/02/03/04/06/07/safety, scripts/eval_harness/adapters và tests/test_eval_harness.py nếu cần mở coverage cho ba chat; scripts/run-ci.sh, docs/design.md, docs/quality/evaluation.md, docs/design/application-api-matrix.md và phase plans. Không sửa gold để khớp output implementation.

**Interfaces:** Consumes toàn bộ Tasks 1–13. Produces báo cáo evidence fresh, coverage mapping spec§12 → test/eval/trace, runbook migration/env/cutover với trạng thái user đã làm/chưa làm.

**Acceptance Criteria:** Release gate phân biệt fake-model correctness và live semantic accuracy, không claim PASS khi skip/missing config; không giảm threshold hiện có. Source/owner isolation, mutation safety, UI memory consent và legacy bypass đều có evidence.

- [ ] Step 1: Bổ sung fixture nhiều lượt cho năm Review Focus và spec§12 vào harness hiện có, dùng adapter thật tới workflow/API ba chat, không chỉ test classifier đơn lẻ. Nếu cần suite mới, ghi tiêu chí vào decisions/evaluation cho review nhóm trước; không tự thay threshold hay giả registry UC mới. Thêm negative coding, mixed greeting, destination unsupported, injection, stale dependency, context switch và old approve.
- [ ] Step 2: Run backend format/lint/mypy và unit theo guide; root `./scripts/check-secrets.sh`, `./scripts/run-ci.sh` sau audit không gọi DB migration thật. Mobile `bun run lint`, `bun run typecheck`, `bun run api:check-generated`, `bun run test`, `bun run test:integration` và focused E2E. Chỉ rerun rộng khi có thay đổi/failure mới.
- [ ] Step 3: Run explicit DB CRUD integration modules đã thêm/audit; không integration discovery hoặc `run-ci.sh --all` vì có lifecycle DDL. Giao danh sách DDL tests cho user chạy; ghi separate pending nếu user chưa chạy. Schema mismatch → DB-STOP, không tự repair.
- [ ] Step 4: Kiểm config bằng tên biến và tính sẵn sàng không lộ giá trị. Thiếu hoặc cần đổi model pin → ENV-STOP. Khi config sẵn, chạy root `apps/backend/.venv/bin/python scripts/run_eval.py --all` trên test isolation đã kiểm; audit adapters trước để không mutate shared data hoặc DDL. Có thể chạy theo `--uc` khi cần định vị lỗi. Provider thật phải pin model cụ thể từ config user, lưu version metadata; chưa có pin thì dừng yêu cầu user tự cấu hình, không dùng router dev làm evidence.
- [ ] Step 5: Ghi báo cáo chi tiết test passed/failed/blocked, model/data/config version an toàn, số route sai/citation sai/unauthorized attempts/mutation lỗi và trace đã redact. Bất kỳ regression bảo mật hoặc mutation safety chưa đạt thì chưa hoàn tất; không tick plan vì code đã viết.
- [ ] Step 6: Bàn giao runbook cho user: review nhóm → user chuẩn bị schema bằng migration main/test → user chặn admission legacy gây ghi trên runtime cũ qua maintenance hiện có → giữ worker cũ chạy để authorized jobs terminal/đối soát và xác nhận không còn kết quả commit chưa rõ → sau đó mới deploy/restart → code mới vô hiệu pending legacy approvals và chặn API cũ → bật new entry và smoke ba chat. Nếu không có admission control ngoài process, dừng và xin người dùng phương án bảo trì trước bất kỳ restart nào; không coi shutdown() là drain. Mọi bước `.env`/migration vẫn do user, không agent tự deploy/merge. Commit evidence/docs nếu được phép, dừng và báo trạng thái cuối.

## Self-review và review độc lập

Self-review đã đối chiếu: spec§1/3/4 → Tasks 1/2/5/7/10; §5 → 5/7/8/9/10/13; §6 → 6/10; §7 → 3/4/9/11; §8 → 3/4/12; §9 → 2/4–12; §10 → 13/14; §11/12 → từng Task và 14. Contract producers đứng trước consumer; foundation 2–4 dùng chung cả hai trợ lý. Năm Review Focus đều có test được gắn ở Task sở hữu code.

Đã có một subagent review độc lập ngày 2026-12-15, đối chiếu thiết kế và đọc code liên quan. Đã sửa toàn bộ góp ý quan trọng:

1. Cutover chặn admission trên runtime cũ và đối soát authorized jobs trước deploy/restart; shutdown không thay drain.
2. Public projection lọc cả API lịch sử/session-plan-state/hydration, không chỉ proposal response.
3. CandidatePreparationResult thống nhất trạng thái ready/no_change/needs_clarification cho mọi consumer.
4. Privacy preprocessing và regression có ngay trong Task 7, không hoãn tới UI memory Task 12.
5. Đường dẫn useMemorySuggestion đúng là MemorySuggestionDialog.tsx.

Reviewer không nêu vướng mắc quan trọng khác sau các chỉnh sửa trên. Self-review bổ sung signature/producer-consumer, run limits, ví dụ invariant test và các điểm dừng bắt buộc. Không Task nào đã chạy; chưa sửa implementation, `.env` hoặc database.

Cập nhật theo yêu cầu mới của người dùng sau review: Task 5 và Global Constraints bỏ nhánh xã giao của Cẩm nang; Hello/cảm ơn thuần túy chỉ nhận out_of_scope với lời nhắc cố định. Tests/DTO outcome/câu hỏi hỗn hợp đã đồng bộ với design. Không thay đổi Task 7/10 của hai trợ lý, không thay ENV-STOP/DB-STOP và chưa thực thi Task nào. Cập nhật này chưa có vòng review subagent mới.
