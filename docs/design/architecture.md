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
    WF --> AD["Incident / Checkpoint / Compaction (UC-04, incident dự kiến)"]
    WF --> RV["Multi-Agent Review: Local · Budget · Safety (UC-06, dự kiến)"]
    WF --> ME["Memory Reader & Consent Filter (UC-07, dự kiến)"]
    PL --> VA["Deterministic Code Validator"]
    PL --> TO["ToolRegistry & Tool Gateway (src/agentic/tools/)"]
    NA --> TO
    NA --> GE["Gemini Embedding 2 API (768 chiều)"]
    GE --> QC["Qdrant Cloud Free Cluster"]
    WF --> GM["LangChain Multi-Provider Model Layer (AGENT_MODEL_PROVIDER: openrouter / openai / anthropic)"]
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
| **API Routers & Identity** | `apps/backend/src/api/routes/`, `src/modules/*/*_router.py` | Ánh xạ HTTP route (`/api/*`), xác thực Bearer JWT (`auth_middleware`, dependency `CurrentUser`), chuẩn hóa lỗi theo `ErrorEnvelope` (`{path, timestamp, detail}`) | Tin cậy `user_id` do client gửi trong request body/query hoặc trả trực tiếp SQLAlchemy ORM model ra HTTP |
| **Pydantic DTOs** | `apps/backend/src/api/dtos/`, `src/modules/*/*_dto.py` | Kiểm tra kiểu và miền giá trị đầu vào/đầu ra, sinh đặc tả OpenAPI và ẩn các trường nội bộ (`user_id`, `password_hash`, `refresh_token_hash`) | Kiêm nhiệm vai trò ORM model hoặc cho phép các trường không khai báo lọt qua (`extra="forbid"` cho contract nghiêm ngặt) |
| **FastAPI Application Services** | `apps/backend/src/services/`, `src/modules/*/*_service.py` | Xử lý nghiệp vụ tất định (auth/session, CRUD chuyến đi, cảnh báo, tóm tắt, kiểm tra quyền sở hữu, OCC version check, retention purge) trực tiếp qua `AsyncSession` | Đẩy các thao tác CRUD/auth thuần túy qua LLM hoặc tạo thêm lớp Repository / Domain trừu tượng dư thừa (theo D-15) |
| **LangGraph Orchestration** | `apps/backend/src/agentic/workflows/`, `src/agentic/state/` | Điều phối đồ thị trạng thái (`StateGraph`) cho các luồng tác tử: harness (`load_skill → prepare_facts → generate_result`), intake (UC-01), điều phối `trip` (lệnh intake/plan/resume, checkpoint), planning (UC-02), narration (UC-03). Incident (UC-04) và review (UC-06) chưa triển khai: lệnh tương ứng trả `unavailable` | Thay thế kiểm tra quyền của FastAPI, bỏ qua validator bằng mã, hoặc giữ mở database transaction trong lúc chờ người dùng (human-in-the-loop) |
| **Model Layer** | `apps/backend/src/agentic/model/` | Khởi tạo model qua `init_chat_model` theo biến môi trường (`AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, hỗ trợ `openrouter`, `openai`, `anthropic`; Gemini chỉ dùng cho embedding theo D-05) và ép kiểu đầu ra có cấu trúc (`structured_output.py`) | Hard-code tên model hoặc API key trong logic của node/workflow |
| **Destination Registry** | `apps/backend/src/services/destination_registry.py` | Đọc và kiểm tra tính toàn vẹn của `data/destinations/<destination_id>/manifest.yaml`, chỉ cung cấp các điểm đến đang bật (`da-lat`, `nha-trang`) | Hard-code danh sách thành phố hoặc cho phép đường dẫn trong manifest thoát ra ngoài thư mục `data/` |
| **Tool Gateway & Skills** | `apps/backend/src/agentic/tools/`, `src/agentic/skills/`, `skills/` | Kiểm tra schema đầu vào/đầu ra, ép buộc khớp `destination_id` từ `AuthenticatedRunContext`, giới hạn quyền đọc/ghi theo allowlist của từng skill (`itinerary-planning`) | Cho phép thực thi script tùy ý, mở rộng quyền ngoài allowlist, hoặc trả giá trị `0`/chuỗi rỗng khi dịch vụ ngoài gặp lỗi |
| **Deterministic Validator** | `apps/backend/src/services/itinerary_validator.py`, bước `check_citations` của `agentic/workflows/narration/` | Kiểm tra lịch trình bằng mã (giờ mở cửa, thời gian di chuyển, ngưỡng pace theo D-07, ngân sách, mưa lớn ≥10 mm/3h, vùng hạn chế `active`) và kiểm tra citation theo `chunk_id` của lần retrieval hiện tại | Dùng nhận xét chủ quan của LLM để thay thế cho phép kiểm tất định |
| **Reviewer Agents** (dự kiến, chưa triển khai) | `apps/backend/src/agentic/workflows/` (UC-06) | Ba tác tử độc lập (`local_expert`, `budget_checker`, `safety_reviewer`) đánh giá bản nháp lịch trình và trả về `ReviewReport` có `slot_ref` cụ thể | Có quyền gọi tool ghi trạng thái, ghi bộ nhớ (`memory_write`) hoặc thực hiện giữ/xác nhận đặt chỗ (`booking`) |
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
   - Sinh văn bản và trích xuất cấu trúc sử dụng lớp `src/agentic/model/` (cấu hình qua `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`, `AGENT_API_KEY`; provider hợp lệ là `openrouter`/`openai`/`anthropic` theo `SUPPORTED_PROVIDERS`).
   - Nhúng vector cho RAG (UC-03) cố định sử dụng `gemini-embedding-2` (768 chiều) qua `GEMINI_API_KEY` và lưu trữ trên **Qdrant Cloud Free**.

---

## 4. Ranh giới Tin cậy & Quản lý Trạng thái

- **Ranh giới Tin cậy (Trust Boundaries):**
  - Mọi dữ liệu từ văn bản người dùng nhập, mô tả POI, tài liệu trong `corpus/`, bài đánh giá cộng đồng (`place_reviews`) và phản hồi từ Open-Meteo / openrouteservice đều được coi là **dữ liệu không đáng tin cậy (untrusted data)**, tuyệt đối không được diễn giải thành chỉ dẫn hệ thống (instructions) hay dùng để nâng quyền gọi tool.
  - `user_id` chỉ được trích xuất duy nhất từ claim `sub` của JWT đã xác thực tại tầng FastAPI (`auth_middleware` → `CurrentUser`), sau đó đóng gói vào `AuthenticatedRunContext` bất biến.
- **Đồng bộ Trạng thái & Chống Ghi đè (OCC):**
  - Bảng `trip_states` lưu cột `version` (bắt đầu từ `1`) và toàn bộ trạng thái chi tiết trong `state_json`.
  - Khi cập nhật hồ sơ (`PATCH /api/trips/{trip_id}/profile`) hoặc khôi phục sau sự cố (UC-04), client phải gửi `expected_version`. Nếu phiên bản trong DB đã thay đổi bởi một yêu cầu đồng thời khác, hệ thống từ chối cập nhật và trả về `409 Conflict` kèm `ErrorEnvelope`.

---

Checkpoint của graph được lưu ở mức ứng dụng trong `trip_states.state_json` (DTO `TripState`), không dùng checkpointer Postgres của LangGraph. Graph điều phối trip (`agentic/workflows/trip/`) chỉ biết Protocol `CheckpointStore`; FastAPI cài đặt nó bằng `TripService.update_trip_state` (lọc owner/destination, compare-and-swap `version`, mỗi lần lưu là một transaction ngắn). Dừng chờ người dùng nghĩa là graph kết thúc với `pending_decision` đã lưu; resume đọc lại checkpoint và trả đúng quyết định đang chờ. Trace event của một run được buffer và ghi sau khi graph kết thúc để không giữ transaction qua model/tool call.

Không tạo top-level `ai/` hoặc deploy AI service riêng trong phạm vi hiện tại. Tách service sẽ tạo thêm trust boundary, xác thực service-to-service, distributed transaction, deployment và trace correlation mà dự án chưa cần. Chỉ xem xét tách sau một quyết định mới ghi rõ lý do vận hành và các contract này.

Danh mục endpoint → DTO → service/workflow → bảng → phase → test được duy trì duy nhất ở [ma trận API application](application-api-matrix.md); tài liệu này không lặp lại bảng đó.
