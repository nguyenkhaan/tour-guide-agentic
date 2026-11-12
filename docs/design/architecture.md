# Kiến trúc logic

> Đây là kiến trúc theo trách nhiệm. Các công nghệ và contract đã chốt nằm ở [danh sách quyết định](../product/decisions.md).

## Sơ đồ

```mermaid
flowchart TD
    UI[Ứng dụng điện thoại có bản đồ] --> API[API và xác thực phiên]
    API --> DTO[Pydantic request/response DTO]
    DTO --> WF[LangGraph workflow điều phối agentic]
    WF --> DR[DestinationRegistry / manifest]
    WF --> IN[Intake / TripProfile]
    WF --> PL[Planner / Itinerary]
    WF --> NA[Narration / RAG]
    WF --> AD[Incident / Replan]
    WF --> ME[Memory]
    PL --> VA[Validator bằng mã]
    PL --> RV[Local · Budget · Safety reviewers]
    PL --> TO[Tool gateway]
    NA --> TO
    NA --> GE[Gemini Embedding API]
    GE --> QC[Qdrant Cloud]
    WF --> GM[LangChain model provider]
    NA --> GM
    AD --> PL
    WF --> BK[Approval gate → mock booking]
    DR --> DA[Dữ liệu theo destination_id]
    TO --> DR
    TO --> EX[Open-Meteo / openrouteservice / mock HTTP]
    WF --> DB[AsyncSession theo request]
    DB --> ST[Supabase Postgres: trip state + checkpoint]
    DB --> TR[Trace đã che dữ liệu]
    ME --> DB
    DB --> MM[Memory tách theo user]
    EV[Eval runner] --> API
    EV --> TR
```

## Trách nhiệm của từng lớp

| Lớp | Làm gì | Không được làm |
| --- | --- | --- |
| UI | Xin quyền vị trí, hiển thị dữ kiện/nguồn, phương án, xác nhận và kết quả | Tự suy diễn giá/giờ hoặc tự gọi bước booking cuối |
| API/identity | Ràng request với `user_id` xác thực; kiểm quyền đọc/ghi | Tin `user_id` do client tự gửi làm nguồn quyền |
| DTO | Validate request/response, sinh OpenAPI và chỉ công khai trường mobile cần | Đóng vai trò bảng database hoặc trả trường nội bộ |
| Workflow | Chọn nhánh, giới hạn vòng, đợi người dùng, checkpoint, recovery | Bỏ qua validator/approval gate |
| FastAPI application services | Auth/session, CRUD, permission, transaction, retention và các thao tác deterministic | Đẩy mọi CRUD qua model/graph hoặc để mobile gọi database trực tiếp |
| LangGraph orchestration | Điều phối graph/state/node cho intake, planning, narration, incident và multi-agent; dừng/resume và human-in-the-loop | Thay thế FastAPI API contract, permission check, validator deterministic hoặc transaction boundary |
| Destination registry | Đọc manifest, xác nhận địa điểm được bật và cấp đường dẫn dữ liệu/cấu hình | Hard-code danh sách địa điểm trong từng workflow/tool |
| Tool gateway | Schema, timeout/retry, allowlist, chuẩn hóa nguồn và lỗi | Trả số ước đoán như dữ kiện xác minh |
| Validator | Kiểm ràng buộc deterministic của lịch trình và citation | Dùng nhận xét của model làm thay cho phép kiểm |
| Reviewers | Đánh giá theo chuyên môn, trả `ReviewReport` | Có tool ghi, memory_write hoặc booking |
| State/memory | Lưu tiến trình và sở thích theo quyền, expiry | Ghi tọa độ chính xác dài hạn |
| Database access | Database model ánh xạ bảng; service/workflow dùng session của request và transaction của use case | Dùng `AsyncSession` global hoặc trả database model trực tiếp ra API |
| Trace/eval | Ghi quyết định, đo metric, phát hiện regression | Cấp gold answers cho agent đang chạy |

## Ranh giới tin cậy

Đầu vào người dùng, văn bản POI, review, tài liệu tri thức và phản hồi API ngoài đều là dữ liệu không đáng tin. Chỉ workflow và rule đã định nghĩa mới quyết định quyền tool. Reviewers đọc bản sao lịch trình và dữ liệu cần thiết; không nhận capability ghi. Tool trả về nguồn, thời điểm kiểm và trạng thái dữ liệu. Trước khi đưa kết quả cho người dùng, các checker đối chiếu giờ, giá, vùng hạn chế và citation.

Model provider của lớp LangChain multi-provider, Gemini Embedding và Qdrant Cloud là dịch vụ managed phía ngoài ranh giới tin cậy. Chỉ FastAPI được giữ `AGENT_API_KEY`, `GEMINI_API_KEY` (chỉ dùng cho embedding), `QDRANT_URL` và `QDRANT_API_KEY` ở biến môi trường/secret manager, gọi chúng qua HTTPS và che secret khỏi trace. UI không được gọi trực tiếp; dữ liệu cá nhân, tọa độ chính xác và memory nhạy cảm bị lọc trước khi đi tới các API này. Xem quyết định triển khai tại [D-03/D-05](../product/decisions.md#d-03d-05--rag-đã-chốt-api-managed).

## Trạng thái và sự kiện

`TripState` là DTO/workflow state giữ `trip_id`, `destination_id`, phiên bản lịch trình, slot đã xong/đang làm, booking hold/confirm, chi tiêu thực, sự cố, phương án đang chờ chọn và checkpoint. `TripStateModel` ánh xạ phần cần lưu trong Supabase Postgres. FastAPI tạo một `AsyncSession` theo request, truyền vào service/workflow và đóng sau request; không dùng session global. Cập nhật trạng thái dùng version và transaction để tránh lặp sau resume. Lựa chọn của người dùng là một sự kiện có ID duy nhất; chạy lại sự kiện cùng ID không tạo slot hoặc booking trùng. Memory dài hạn chỉ lấy các mục còn hạn, đúng `user_id`, đúng phạm vi địa điểm nếu memory có scope `destination`, và đúng retention tại [D-08](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn).

## Ranh giới FastAPI và LangGraph

FastAPI là cổng duy nhất cho mobile và sở hữu contract HTTP, auth/session/JWT, permission, DTO, transaction, persistence và error mapping. Sáu UC chỉ xác định các graph agentic được chấm; các API application khác vẫn phải được thiết kế theo hành trình sản phẩm đã duyệt. Không dùng eval runner hoặc graph invocation làm API thay thế cho mobile.

LangGraph chạy như một module nội bộ của cùng backend tại `apps/backend/src/agentic/`. Graph nằm trong `workflows/`, state schema trong `state/`, tool trong `tools/`, skill trong `skills/`, trace trong `trace/` và lớp model LangChain trong `model/`. Node nhận context đã xác thực và các interface service/tool được cấp rõ; node không tự tạo database session global, không vượt permission và không commit một phần state trong lúc chờ người dùng.

Checkpoint của graph được lưu ở mức ứng dụng trong `trip_states.state_json` (DTO `TripState`), không dùng checkpointer Postgres của LangGraph. Graph điều phối trip (`agentic/workflows/trip/`) chỉ biết Protocol `CheckpointStore`; FastAPI cài đặt nó bằng `TripService.update_trip_state` (lọc owner/destination, compare-and-swap `version`, mỗi lần lưu là một transaction ngắn). Dừng chờ người dùng nghĩa là graph kết thúc với `pending_decision` đã lưu; resume đọc lại checkpoint và trả đúng quyết định đang chờ. Trace event của một run được buffer và ghi sau khi graph kết thúc để không giữ transaction qua model/tool call.

Không tạo top-level `ai/` hoặc deploy AI service riêng trong phạm vi hiện tại. Tách service sẽ tạo thêm trust boundary, xác thực service-to-service, distributed transaction, deployment và trace correlation mà dự án chưa cần. Chỉ xem xét tách sau một quyết định mới ghi rõ lý do vận hành và các contract này.

## Các luồng quan trọng

1. **Lập kế hoạch:** profile có `destination_id` hợp lệ trong registry → tool facts của cùng địa điểm → itinerary → validator → sửa tối đa bốn vòng → reviewers tối đa hai vòng → trình bày kết quả và vi phạm còn lại nếu có.
2. **Thuyết minh:** câu hỏi + `destination_id` + ngôn ngữ/POI → retrieval bắt buộc lọc địa điểm → câu trả lời dựa trên đoạn truy xuất → citation checker → trả lời hoặc từ chối khẳng định không có nguồn.
3. **Sự cố:** checkpoint lịch trình cũ → phân loại phạm vi → đề xuất 1–3 phương án → dừng chờ lựa chọn → kiểm lại → cập nhật atomically → checkpoint mới. Tool lỗi giữ state cũ.
4. **Booking:** tìm chỗ → hold bằng idempotency key → hiển thị giá/chính sách/ngân sách → người dùng xác nhận → phát `approval_id` gắn đúng hold và giá → confirm bằng mock. Không có approval thì không confirm.

## Tính sẵn sàng cho demo

Open-Meteo Forecast và openrouteservice là hai tool HTTP thực; weather cache 30 phút, routing cache 7 ngày và mọi cache key đều có `destination_id`. Khi API lỗi, workflow dùng cache còn hạn có nhãn hoặc trả lỗi `unavailable`; booking luôn dùng mock riêng. Eval khởi động các mock bắt buộc cho fault injection và bơm được timeout, quota/error, dữ liệu bất thường và cache stale. Chi tiết xem [D-06](../product/decisions.md#d-06--weather-routing-và-fallback).

