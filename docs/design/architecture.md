# Kiến trúc logic và Ma trận Truy vết API

> Tài liệu này mô tả kiến trúc phân lớp, ranh giới tin cậy, mô hình quản lý trạng thái và ma trận truy vết đầu-cuối (End-to-End API Traceability Matrix) đối chiếu trực tiếp với mã nguồn thực tế trong `apps/backend/` và `apps/mobile/`. Các quyết định công nghệ và hợp đồng gốc nằm tại [danh sách quyết định](../product/decisions.md).

---

## 1. Sơ đồ Kiến trúc Tổng thể

```mermaid
flowchart TD
    UI["Ứng dụng Mobile (Expo + React Native + Generated OpenAPI Client)"] --> API["FastAPI Routers (/api/*) & JWT Auth Guard"]
    API --> DTO["Pydantic Request/Response DTOs (src/api/dtos & src/modules/*/dto)"]
    DTO --> SVC["Application Services (AuthService, TripService, TripProfileService, RetentionService)"]
    SVC --> WF["LangGraph Agentic Orchestration (src/agentic/workflows/)"]
    SVC --> DR["DestinationRegistry (src/services/destination_registry.py)"]
    WF --> DR
    WF --> IN["Intake Workflow / IntakeAgent (UC-01)"]
    WF --> PL["Planner & Skill Runner (UC-02)"]
    WF --> NA["Narration / RAG Workflow (UC-03)"]
    WF --> AD["Incident / Checkpoint / Compaction (UC-04)"]
    WF --> RV["Multi-Agent Review: Local · Budget · Safety (UC-06)"]
    WF --> ME["Memory Reader & Consent Filter (UC-07)"]
    PL --> VA["Deterministic Code Validator"]
    PL --> TO["ToolRegistry & Tool Gateway (src/agentic/tools/)"]
    NA --> TO
    NA --> GE["Gemini Embedding 2 API (768 chiều)"]
    GE --> QC["Qdrant Cloud Free Cluster"]
    WF --> GM["LangChain Multi-Provider Model Layer (AGENT_MODEL_PROVIDER / Gemini 3.1 Flash-Lite)"]
    NA --> GM
    AD --> PL
    SVC --> BK["Human Approval Gate (approval_records) → Mock Booking"]
    DR --> DA["Dữ liệu Versioned theo destination_id (data/destinations/*)"]
    TO --> DR
    TO --> EX["Open-Meteo Forecast API / openrouteservice API / Local Mock (/mock/*)"]
    SVC --> DB["Request-scoped AsyncSession (src/db.py: get_db)"]
    WF --> DB
    DB --> ST["Supabase PostgreSQL (18 bảng: trip_states, users, memory_items, ...)"]
    DB --> TR["DatabaseTraceSink → trace_events (đã che mờ PII/secret/tọa độ)"]
    EV["Eval Runner (scripts/run_eval.py)"] --> API
    EV --> TR
```

---

## 2. Trách nhiệm của từng Lớp (Layer Responsibilities)

| Lớp kiến trúc | Vị trí trong mã nguồn | Trách nhiệm chính | Điều tuyệt đối không được làm |
| --- | --- | --- | --- |
| **Mobile UI & Generated Client** | `apps/mobile/src/` | Xin quyền vị trí theo phiên, hiển thị dữ kiện kèm nguồn/trạng thái, trình bày phương án sự cố, nhận xác nhận người dùng qua generated OpenAPI client | Tự suy diễn giá/giờ mở cửa, tự gọi bước booking cuối, hoặc kết nối trực tiếp tới Supabase, Qdrant, LLM hay API bên thứ ba |
| **API Routers & Identity** | `apps/backend/src/api/routes/`, `src/modules/*/*_router.py` | Ánh xạ HTTP route (`/api/*`), xác thực Bearer JWT (`get_authenticated_subject`), chuẩn hóa lỗi theo `ErrorEnvelope` (`{path, timestamp, detail}`) | Tin cậy `user_id` do client gửi trong request body/query hoặc trả trực tiếp SQLAlchemy ORM model ra HTTP |
| **Pydantic DTOs** | `apps/backend/src/api/dtos/`, `src/modules/*/*_dto.py` | Kiểm tra kiểu và miền giá trị đầu vào/đầu ra, sinh đặc tả OpenAPI và ẩn các trường nội bộ (`user_id`, `password_hash`, `refresh_token_hash`) | Kiêm nhiệm vai trò ORM model hoặc cho phép các trường không khai báo lọt qua (`extra="forbid"` cho contract nghiêm ngặt) |
| **FastAPI Application Services** | `apps/backend/src/services/`, `src/modules/*/*_service.py` | Xử lý nghiệp vụ tất định (auth/session, CRUD chuyến đi, cảnh báo, tóm tắt, kiểm tra quyền sở hữu, OCC version check, retention purge) trực tiếp qua `AsyncSession` | Đẩy các thao tác CRUD/auth thuần túy qua LLM hoặc tạo thêm lớp Repository / Domain trừu tượng dư thừa (theo D-15) |
| **LangGraph Orchestration** | `apps/backend/src/agentic/workflows/`, `src/agentic/state/` | Điều phối đồ thị trạng thái (`StateGraph`) cho các luồng tác tử: harness (`load_skill → prepare_facts → generate_result`), intake (UC-01), planning (UC-02), narration (UC-03), incident/resume (UC-04), review (UC-06) | Thay thế kiểm tra quyền của FastAPI, bỏ qua validator bằng mã, hoặc giữ mở database transaction trong lúc chờ người dùng (human-in-the-loop) |
| **Model Layer** | `apps/backend/src/agentic/model/` | Khởi tạo model qua `init_chat_model` theo biến môi trường (`AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, hỗ trợ `openrouter`, `openai`, `anthropic` hoặc cấu hình Gemini 3.1 Flash-Lite) và ép kiểu đầu ra có cấu trúc (`structured_output.py`) | Hard-code tên model hoặc API key trong logic của node/workflow |
| **Destination Registry** | `apps/backend/src/services/destination_registry.py` | Đọc và kiểm tra tính toàn vẹn của `data/destinations/<destination_id>/manifest.yaml`, chỉ cung cấp các điểm đến đang bật (`da-lat`, `nha-trang`) | Hard-code danh sách thành phố hoặc cho phép đường dẫn trong manifest thoát ra ngoài thư mục `data/` |
| **Tool Gateway & Skills** | `apps/backend/src/agentic/tools/`, `src/agentic/skills/`, `skills/` | Kiểm tra schema đầu vào/đầu ra, ép buộc khớp `destination_id` từ `AuthenticatedRunContext`, giới hạn quyền đọc/ghi theo allowlist của từng skill (`itinerary-planning`) | Cho phép thực thi script tùy ý, mở rộng quyền ngoài allowlist, hoặc trả giá trị `0`/chuỗi rỗng khi dịch vụ ngoài gặp lỗi |
| **Deterministic Validator** | `apps/backend/src/agentic/` | Kiểm tra lịch trình bằng mã (giờ mở cửa, thời gian di chuyển, ngưỡng pace theo D-07, ngân sách, mưa lớn ≥10 mm/3h, vùng hạn chế `active`) và kiểm tra citation `[doc_id §section]` | Dùng nhận xét chủ quan của LLM để thay thế cho phép kiểm tất định |
| **Reviewer Agents** | `apps/backend/src/agentic/workflows/` (UC-06) | Ba tác tử độc lập (`local_expert`, `budget_checker`, `safety_reviewer`) đánh giá bản nháp lịch trình và trả về `ReviewReport` có `slot_ref` cụ thể | Có quyền gọi tool ghi trạng thái, ghi bộ nhớ (`memory_write`) hoặc thực hiện giữ/xác nhận đặt chỗ (`booking`) |
| **Database Access & Models** | `apps/backend/src/db.py`, `src/models/` | Cung cấp dependency `get_db()` tạo `AsyncSession` riêng cho từng request; ánh xạ 18 bảng SQLAlchemy (`TripStateModel`, `MemoryItemModel`, `ApprovalRecordModel`, `TraceEventModel`, `UserModel`, ...) | Dùng một `AsyncSession` toàn cục (global) dùng chung giữa các request hoặc dùng Supabase Auth / `auth.uid()` (theo D-15, D-18) |
| **Trace & Eval** | `apps/backend/src/agentic/trace/`, `scripts/run_eval.py` | Lọc bỏ PII/secret/tọa độ qua `payload_filter.py`, ghi nhận sự kiện vào `trace_events` qua `DatabaseTraceSink`, đo lường latency/token/cost và đối chiếu với `evals/gold/` | Đưa đáp án chuẩn (`evals/gold/`) vào ngữ cảnh của agent hoặc ghi prompt thô chứa dữ liệu cá nhân vào trace |

---

## 3. Làm rõ Ranh giới Kiến trúc Hiện hành (Clarifications & Pruned Legacy Concepts)

1. **Không có Lớp Repository hoặc Domain Riêng biệt (D-15):**
   - Backend truy vấn cơ sở dữ liệu trực tiếp trong các lớp Service (`TripService`, `TripProfileService`, `RetentionService`) thông qua `AsyncSession` được tiêm (inject) từ `Depends(get_db)`.
   - Mọi mô tả cũ về `Repository Pattern` hay `Domain Entities` tách rời khỏi `SQLAlchemy Declarative Models` đã được loại bỏ để giữ kiến trúc tinh gọn, minh bạch.
2. **LangGraph Nội bộ trong FastAPI thay vì Microservice `ai/` Riêng (D-19):**
   - Toàn bộ mã nguồn tác tử nằm tại `apps/backend/src/agentic/` và chạy trong cùng tiến trình với FastAPI. Không tồn tại dịch vụ `ai/` độc lập ở cấp thư mục gốc.
   - Các thao tác tất định (xác thực JWT, quản lý phiên, đọc/ghi CRUD chuyến đi, giải quyết cảnh báo `trip_alerts`, xem tóm tắt `trip_summaries`, thu hồi quyền và dọn dẹp dữ liệu hết hạn) đi thẳng từ Router xuống Service mà không đi vòng qua đồ thị LangGraph.
3. **Lớp Model Đa Nhà cung cấp & Embedding Tách biệt (D-03, D-05):**
   - Sinh văn bản và trích xuất cấu trúc sử dụng lớp `src/agentic/model/` (cấu hình qua `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`; tương thích cả cấu hình chuẩn `gemini-3.1-flash-lite` trong trace tổng hợp lẫn `openrouter`/`openai`/`anthropic`).
   - Nhúng vector cho RAG (UC-03) cố định sử dụng `gemini-embedding-2` (768 chiều) qua `GEMINI_API_KEY` và lưu trữ trên **Qdrant Cloud Free**.

---

## 4. Ranh giới Tin cậy & Quản lý Trạng thái

- **Ranh giới Tin cậy (Trust Boundaries):**
  - Mọi dữ liệu từ văn bản người dùng nhập, mô tả POI, tài liệu trong `corpus/`, bài đánh giá cộng đồng (`place_reviews`) và phản hồi từ Open-Meteo / openrouteservice đều được coi là **dữ liệu không đáng tin cậy (untrusted data)**, tuyệt đối không được diễn giải thành chỉ dẫn hệ thống (instructions) hay dùng để nâng quyền gọi tool.
  - `user_id` chỉ được trích xuất duy nhất từ claim `sub` của JWT đã xác thực tại tầng FastAPI (`get_authenticated_subject`), sau đó đóng gói vào `AuthenticatedRunContext` bất biến.
- **Đồng bộ Trạng thái & Chống Ghi đè (OCC):**
  - Bảng `trip_states` lưu cột `version` (bắt đầu từ `1`) và toàn bộ trạng thái chi tiết trong `state_json`.
  - Khi cập nhật hồ sơ (`PATCH /api/trips/{trip_id}/profile`) hoặc khôi phục sau sự cố (UC-04), client phải gửi `expected_version`. Nếu phiên bản trong DB đã thay đổi bởi một yêu cầu đồng thời khác, hệ thống từ chối cập nhật và trả về `409 Conflict` kèm `ErrorEnvelope`.

---

## 5. Ma trận Truy vết API Đầu-Cuối (End-to-End API Traceability Matrix)

Bảng dưới đây ánh xạ toàn diện các endpoint trong hệ thống (bao gồm cả các route đã mount trực tiếp trong `src/app.py` và các route nghiệp vụ thuộc phạm vi 18 bảng của kiến trúc ứng dụng theo D-18/D-19) từ tầng giao thức HTTP xuống DTO, Service/Workflow, Bảng lưu trữ và Bộ kiểm thử:

| API Method & Path | Pydantic Request DTO | Pydantic Response DTO | Service / Workflow | Database Table / Store | Test Suite |
| --- | --- | --- | --- | --- | --- |
| `GET /api/health/liveness` | N/A | `LivenessResponse` | `health.get_liveness` | None | `test_health_endpoint.py`, `test_app.py` |
| `GET /api/health/readiness` | N/A | `ReadinessResponse` (`DatabaseHealth`, `ComponentHealth`) | `health.get_readiness` (`check_database_connection`, `check_qdrant_connection`) | `schema_migrations`, Qdrant Cloud | `test_health_endpoint.py`, `test_qdrant.py` |
| `GET /api/destinations` | N/A | `DestinationCatalogResponse` (`DestinationSummary[]`) | `DestinationRegistry.catalog` | `data/destinations/*/manifest.yaml` | `test_destination_registry.py`, `test_app.py` |
| `GET /api/auth/session` | N/A (Bearer JWT Header) | `SessionResponse` | `auth_service.get_authenticated_subject` | Stateless JWT (`users` / `user_sessions`) | `test_app.py`, `test_auth_conversation_hardening_migration.py` |
| `POST /api/auth/register` | `RegisterRequest` (contract P1.3) | `AuthTokenResponse` / `UserResponse` | `AuthService` (deterministic) | `users`, `user_profiles`, `user_sessions`, `audit_access_logs` | `test_application_schema_migration.py`, `test_auth_conversation_schema.py` |
| `POST /api/auth/login` | `LoginRequest` (contract P1.3) | `AuthTokenResponse` | `AuthService` (deterministic) | `users`, `user_sessions`, `audit_access_logs` | `test_auth_conversation_hardening_migration.py`, `test_auth_conversation_schema.py` |
| `POST /api/auth/refresh` | `RefreshTokenRequest` (contract P1.3) | `AuthTokenResponse` | `AuthService` (token rotation) | `user_sessions`, `audit_access_logs` | `test_auth_conversation_hardening_migration.py`, `test_retention.py` |
| `POST /api/auth/logout` | `LogoutRequest` (contract P1.3) | `204 No Content` | `AuthService` (session revoke) | `user_sessions`, `audit_access_logs` | `test_auth_conversation_hardening_migration.py`, `test_auth_conversation_schema.py` |
| `GET /api/profile` | N/A (Bearer JWT) | `UserProfileResponse` | `UserProfileService` (deterministic) | `user_profiles`, `users` | `test_models.py`, `test_application_schema_migration.py` |
| `PATCH /api/profile` | `UpdateUserProfileRequest` | `UserProfileResponse` | `UserProfileService` (deterministic) | `user_profiles` | `test_models.py`, `test_application_schema_migration.py` |
| `POST /api/trips` | `CreateTripProfileRequest` | `TripProfileResponse` | `TripProfileService.create` → `IntakeAgent` / LangGraph UC-01 | `trip_states`, `trace_events` | `test_trip_profile.py`, `test_trip_profile_dtos.py`, `test_trip_profile_api_contract.py`, `test_intake_agent.py` |
| `PATCH /api/trips/{trip_id}/profile` | `UpdateTripProfileRequest` | `TripProfileResponse` | `TripProfileService.update` → `IntakeAgent` / LangGraph UC-01 | `trip_states`, `trace_events` | `test_trip_profile.py`, `test_trip_profile_dtos.py`, `test_trip_profile_api_contract.py`, `test_intake_agent.py` |
| `GET /api/trips` | Query `limit` (`1..50`) | `TripListResponse` (`TripResponse[]`) | `TripService.list_trips` | `trip_states` | `test_models.py`, `test_db.py` |
| `GET /api/trips/{trip_id}` | Path `trip_id` | `TripResponse` | `TripService.get_trip` | `trip_states` | `test_models.py`, `test_db.py` |
| `DELETE /api/trips/{trip_id}` | Path `trip_id` | `204 No Content` | `TripService.delete_trip` (soft-delete + revoke approvals + purge traces) | `trip_states`, `approval_records`, `trace_events` | `test_retention.py`, `test_models.py` |
| `GET /api/trips/{trip_id}/alerts` | Path `trip_id`, Query `status?` | `TripAlertListResponse` (`TripAlertResponse[]`) | `TripService.list_alerts` | `trip_alerts`, `trip_states` | `test_models.py`, `test_migrations.py` |
| `POST /api/trips/{trip_id}/alerts/{trip_alert_id}/resolve` | `ResolveTripAlertRequest` | `TripAlertResponse` | `TripService.resolve_alert` | `trip_alerts`, `trip_states` | `test_models.py`, `test_migrations.py` |
| `GET /api/trips/{trip_id}/summary` | Path `trip_id` | `TripSummaryResponse` | `TripService.get_summary` | `trip_summaries`, `trip_states` | `test_models.py`, `test_migrations.py` |
| `POST /api/trips/{trip_id}/plan` | `GenerateItineraryRequest` (UC-02/UC-06) | `ItineraryResponse` (`Itinerary`, `ReviewReport[]`) | `HarnessWorkflow` / `PlannerWorkflow` + `ReviewerWorkflow` | `trip_states`, `trace_events` | `test_agentic_harness_graph.py`, `test_agentic_skills.py`, `test_agentic_tools.py` |
| `POST /api/trips/{trip_id}/narrate` | `NarrationRequest` (UC-03) | `NarrationResponse` (answer + `citations[]`) | `NarrationWorkflow` + `retrieve_knowledge` | Qdrant Cloud, `trace_events` | `test_qdrant.py`, `test_agentic_trace.py` |
| `POST /api/trips/{trip_id}/incidents` | `IncidentReportRequest` (UC-04) | `IncidentOptionsResponse` (`pending_decision`) | `IncidentWorkflow` (checkpoint + compaction) | `trip_states`, `trace_events` | `test_migrations.py`, `test_agentic_trace.py` |
| `POST /api/trips/{trip_id}/approval` | `CreateApprovalRequest` | `ApprovalRecordResponse` (`approval_id`) | `ApprovalGateService` (Human Approval Gate) | `approval_records`, `trip_states`, `trace_events` | `test_models.py`, `test_mock_services_and_eval.py` |
| `GET /api/memories` · `POST /api/memories` · `DELETE /api/memories/{memory_id}` | `CreateMemoryItemRequest` / `UpdateMemoryItemRequest` (UC-07) | `MemoryItemResponse` / `MemoryListResponse` | `MemoryReader` / `MemoryService` | `memory_items`, `trace_events` | `test_models.py`, `test_retention.py` |
| `GET /api/agent-sessions` · `POST /api/agent-sessions` | `CreateAgentSessionRequest` | `AgentSessionListResponse` / `AgentSessionResponse` | `ConversationService` | `agent_sessions` | `test_models.py`, `test_auth_conversation_schema.py` |
| `GET /api/agent-sessions/{agent_session_id}/messages` · `POST /api/agent-sessions/{agent_session_id}/messages` | `MessageCreateRequest` | `MessageListResponse` / `MessageResponse` | `ConversationService` | `messages`, `agent_sessions` | `test_models.py`, `test_auth_conversation_schema.py` |
| `POST /api/media` *(capability gated)* | `MediaMetadataRequest` | `ErrorEnvelope` (`503` khi chưa bật object storage) / `MediaFileResponse` | `MediaService` | `media_files` | `test_models.py`, `test_application_schema_migration.py` |
| `GET /api/reviews` · `POST /api/reviews` · `POST /api/reviews/{place_review_id}/reports` | `CreatePlaceReviewRequest` / `CreateReviewReportRequest` | `PlaceReviewResponse` / `ReviewReportResponse` | `CommunityReviewService` | `place_reviews`, `review_reports` | `test_models.py`, `test_application_schema_migration.py` |
| `POST /api/moderation/reviews/{place_review_id}` | `ReviewModerationRequest` | `ReviewModerationLogResponse` | `ModerationService` (`operator`/`admin`) | `review_moderation_logs`, `place_reviews`, `audit_access_logs` | `test_models.py`, `test_application_schema_migration.py` |
| `GET /api/operator/proposals` · `POST /api/operator/proposals` | `OperatorProposalRequest` | `OperatorProposalResponse` | `OperatorProposalService` (`operator`/`admin`) | `operator_proposals`, `audit_access_logs` | `test_models.py`, `test_application_schema_migration.py` |
| `GET /api/admin/configs` · `PATCH /api/admin/configs/{config_key}` | `UpdateSystemConfigRequest` | `SystemConfigResponse` | `SystemConfigService` (`admin`) | `system_configs`, `audit_access_logs` | `test_models.py`, `test_application_schema_migration.py` |
| `GET /api/admin/audit-logs` | Query filter (`actor_user_id`, `resource_type`) | `AuditAccessLogListResponse` | `AuditService` (`admin`) | `audit_access_logs` | `test_models.py`, `test_application_schema_migration.py` |
| `GET /mock/weather/forecast` | Query `destination_id`, `scenario`, `delay_ms` | Synthetic Weather JSON | `mock_router.weather_forecast` + `MockWeatherInterpreter` | `FixtureDestinationRegistry` (in-memory) | `test_mock_services_and_eval.py` |
| `GET /mock/booking/search` | Query `destination_id` | Synthetic Booking Options JSON | `mock_router.booking_search` | `FixtureDestinationRegistry` (in-memory) | `test_mock_services_and_eval.py` |
| `POST /mock/booking/hold` | `HoldRequest` | Synthetic Hold JSON (`201 Created`) | `mock_router.booking_hold` | `FixtureDestinationRegistry` (in-memory) | `test_mock_services_and_eval.py` |
| `POST /mock/booking/confirm` | `ConfirmRequest` (`hold_id`, `approval_id`) | Synthetic Confirmed Booking JSON | `mock_router.booking_confirm` | `FixtureDestinationRegistry` (in-memory) | `test_mock_services_and_eval.py` |
| `POST /mock/booking/cancel` | `CancelRequest` (`booking_id`, `approval_id`) | Synthetic Cancelled Booking JSON | `mock_router.booking_cancel` | `FixtureDestinationRegistry` (in-memory) | `test_mock_services_and_eval.py` |
