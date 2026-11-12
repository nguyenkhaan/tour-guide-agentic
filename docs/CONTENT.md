# Mục lục và quy tắc đọc tài liệu

File này là điểm bắt đầu khi đọc `docs/`. Tài liệu mô tả sản phẩm Tour Guide Agent có thể mở rộng theo địa điểm; lần triển khai đầu hỗ trợ Đà Lạt (`da-lat`) và Nha Trang (`nha-trang`).

> **Quy tắc phạm vi bắt buộc cho AI Agent:** UC-01, 02, 03, 04, 06 và 07 là bộ lát cắt dùng để chấm/eval phần agentic, không phải toàn bộ application. Khi lập kế hoạch hoặc triển khai, phải đọc cả `product/spec.md`, contract API, thiết kế dữ liệu/giao diện và kế hoạch phase để bao phủ các năng lực ứng dụng đã duyệt. Mọi chức năng mobile đi qua FastAPI; workflow agentic chạy bằng LangGraph trong `apps/backend/src/agentic/`, không nằm trong một top-level `ai/` riêng.

> Cập nhật lần cuối: 28/10/2026. Checklist trong các file kế hoạch mô tả việc cần làm, không có nghĩa là chức năng đã được triển khai.

## Bắt đầu từ đâu

| Nhu cầu | Thứ tự đọc đề xuất |
| --- | --- |
| Nắm đề bài và phạm vi | [Đề bài gốc](requirement.md) → [quyết định](product/decisions.md) → [đặc tả tổng thể](product/spec.md) |
| Hiểu kiến trúc và dữ liệu | [Kiến trúc](design/architecture.md) → [CSDL](design/database.md) → [ma trận API application](design/application-api-matrix.md) → [contract](design/contracts.md) → [dữ liệu và nguồn](design/data-and-sources.md) |
| Triển khai một chức năng | [Danh sách use case](use-cases/README.md) → file UC tương ứng → [kế hoạch triển khai](plans/README.md) |
| Làm mobile | [Đặc tả giao diện](design/interface.md) → contract của UC → endpoint/OpenAPI trong plan tương ứng |
| Làm backend/agent | [Kiến trúc](design/architecture.md) → [contract](design/contracts.md) → file UC → plan tương ứng |
| Làm QA/eval | [Kế hoạch đánh giá](quality/evaluation.md) → [trace và audit](quality/observability.md) → cổng hoàn thành trong plan |

## Thứ tự nguồn sự thật

Khi hai tài liệu khác nhau, xử lý theo thứ tự sau:

1. [Đề bài gốc](requirement.md) là yêu cầu đầu vào bất biến. Không sửa file này để hợp thức hóa lựa chọn triển khai.
2. [Quyết định](product/decisions.md) ghi các lựa chọn kỹ thuật và nghiệp vụ đã chốt, nhưng không được trái đề bài.
3. [Đặc tả tổng thể](product/spec.md) tổng hợp phạm vi sản phẩm và phải phản ánh các quyết định đã chốt.
4. Tài liệu `design/` và `use-cases/` cụ thể hóa đặc tả thành kiến trúc, contract và hành vi.
5. Tài liệu `quality/` quy định cách đo và bằng chứng cần có.
6. `phase-plan.md` và `plans/` chia thứ tự triển khai; không được tự tạo thêm yêu cầu trái các lớp trên.
7. `meetings/` là biên bản hỗ trợ truy vết quyết định, không phải nguồn thay thế tài liệu đã chốt.

Nếu phát hiện xung đột, sửa tài liệu nguồn trước rồi cập nhật các tài liệu phụ thuộc; xóa nội dung cũ không còn đúng thay vì giữ hai phương án song song.

## Mục lục đầy đủ

### Tổng quan và sản phẩm

- [Đề bài gốc](requirement.md) — yêu cầu đầu vào của môn học; giữ nguyên nội dung.
- [Ý tưởng sản phẩm](product/concept.md) — vấn đề, giá trị và phạm vi sản phẩm đã chọn.
- [Quyết định và giả định](product/decisions.md) — stack, dịch vụ, ngưỡng, quyền dữ liệu và các lựa chọn đã chốt.
- [Đặc tả tổng thể](product/spec.md) — mục tiêu, phạm vi, luồng chính, công nghệ và điều kiện hoàn thành.
- [Vai trò nhóm](product/ownership.md) — trách nhiệm của năm thành viên và vùng cần review chéo.
- [Lộ trình ba phase](phase-plan.md) — khung tiến độ 8 tuần ở mức tổng quan.
- [User stories](user-story.md) — nhu cầu người dùng theo UC; UC-09 chỉ là backlog mở rộng, không thuộc sáu UC nộp chính.

### Thiết kế

- [Kiến trúc logic](design/architecture.md) — ranh giới mobile, FastAPI, workflow, database và dịch vụ ngoài.
- [Thiết kế cơ sở dữ liệu](design/database.md) — schema các bảng lưu trữ, ràng buộc, index, RLS và chính sách dọn dẹp.
- [Ma trận API application](design/application-api-matrix.md) — endpoint → DTO → service/workflow → bảng → phase → test; phân biệt route đã đăng ký, dự kiến và media unavailable.
- [Contract dữ liệu, công cụ và booking](design/contracts.md) — cấu trúc dữ liệu, tool error và approval gate.
- [Dữ liệu theo địa điểm và nguồn](design/data-and-sources.md) — manifest, namespace ID, nguồn, license và cổng thêm địa điểm.
- [Đặc tả trải nghiệm và màn hình](design/interface.md) — navigation, màn hình, trạng thái UI và quyền vị trí.
- [Thiết kế RAG có trích dẫn](design/rag.md) — ingest, retrieval, citation và no-answer.
- [An toàn, riêng tư và trường hợp lỗi](design/safety-and-privacy.md) — trust boundary, retention, consent và fallback.

### Use case

- [Danh sách sáu use case](use-cases/README.md) — phạm vi UC-01, 02, 03, 04, 06 và 07.
- [UC-01 — Thu thập nhu cầu](use-cases/UC-01-trip-profile.md) — tạo hồ sơ chuyến đi và hỏi lại khi thiếu dữ liệu.
- [UC-02 — Lịch trình nhiều ngày](use-cases/UC-02-itinerary.md) — planner, validator, thời tiết, routing và bản đồ.
- [UC-03 — Thuyết minh song ngữ](use-cases/UC-03-narration.md) — RAG, citation và thiếu bằng chứng.
- [UC-04 — Điều chỉnh lịch trình](use-cases/UC-04-incident.md) — checkpoint, pending decision và resume.
- [UC-06 — Planner và ba agent review](use-cases/UC-06-review.md) — reviewer độc lập, findings và quyền tool.
- [UC-07 — Ghi nhớ sở thích](use-cases/UC-07-memory.md) — consent, isolation, sửa/xóa và expiry.

### Chất lượng

- [Kế hoạch đánh giá](quality/evaluation.md) — fixture, metric, baseline/regression và cổng theo địa điểm.
- [Trace, audit và khả năng giải thích](quality/observability.md) — event, redaction, correlation ID và trace viewer.

### Kế hoạch triển khai

- [README kế hoạch](plans/README.md) — dependency, nguyên tắc backend-first, cấu trúc repo và ma trận độ phủ.

| Thời gian | Phase con | Kết quả chính |
| --- | --- | --- |
| Tuần 1 | [P1.1 — Khởi tạo nền tảng](plans/P1/01-khoi-tao-nen-tang.md) | Repo, CI, scaffold, cloud/database nền và harness tối thiểu |
| Tuần 2 | [P1.2 — Luồng dọc UC-01](plans/P1/02-luong-doc-uc01.md) | UC-01 từ mobile tới API thật và eval ban đầu |
| Tuần 3 | [P2.1 — Dữ liệu và UC-02](plans/P2/01-du-lieu-va-uc02.md) | Tool thật, planner/validator, lịch trình và bản đồ |
| Tuần 4 | [P2.2 — RAG và UC-03](plans/P2/02-rag-va-uc03.md) | Corpus, Qdrant, narration và citation |
| Tuần 5 | [P2.3 — Workflow, state và UC-04](plans/P2/03-state-workflow-va-uc04.md) | Checkpoint/resume, incident, compaction và booking approval |
| Tuần 6 | [P3.1 — UC-06, UC-07, an toàn và trace](plans/P3/01-uc06-uc07-an-toan-va-trace.md) | Multi-agent review, memory, safety eval và trace viewer |
| Tuần 7–8 | [P3.2 — Regression, báo cáo và demo](plans/P3/02-regression-bao-cao-va-demo.md) | Regression, build, PDF, video và hồ sơ nộp |

Mã bước dùng định dạng `PSPhaseNumber.StepNumber`, ví dụ `PS2.3.4`. Trong P1.1, mã `PS1.1.7` được chủ động bỏ; các bước sau giữ `PS1.1.8`–`PS1.1.10` để không làm thay đổi tham chiếu đã có.

### Biên bản

- [Buổi họp 1](meetings/meeting-buoi-1.md) — lịch sử thảo luận, quyết định ban đầu và các việc còn chờ triển khai.

## Trạng thái và quy ước triển khai

- Kiến trúc cho phép thêm địa điểm bằng manifest và dữ liệu có namespace; lần đầu chỉ bật Đà Lạt và Nha Trang.
- Mobile là React Native + TypeScript scaffold bằng Expo, dùng Bun 1.3.14 và `bun.lock`; backend là Python 3.12 + FastAPI. API dùng Pydantic request/response DTO, bảng lưu trữ dùng SQLAlchemy database model.
- Service/workflow nhận `AsyncSession` theo từng request và truy vấn trực tiếp; không có domain layer hoặc repository layer riêng.
- FastAPI tự quản lý account/session/JWT; Supabase chỉ là PostgreSQL managed, không dùng Supabase Auth.
- LangGraph là lớp điều phối bắt buộc cho các workflow agentic trong backend. Auth, CRUD, validator, permission, approval và retention deterministic vẫn nằm ở router/service/code thông thường.
- Backend phải có endpoint hoạt động và OpenAPI trước khi mobile tích hợp. Mobile gọi API thật bằng generated client; không duy trì mock response riêng cho frontend/backend.
- Mock chỉ dùng ở ranh giới được yêu cầu: mock booking của đề bài và fault injection cho dịch vụ ngoài. Luồng thời tiết/routing bình thường phải gọi API thật qua backend.
- DTO được thêm dần theo endpoint/UC, không khóa toàn bộ contract trong một bước tập trung.
- D-12 đã ghi các lệnh cài/test backend-mobile, kiểm contract và integration test đã chạy thành công; dev/lint/eval/build chỉ được thêm sau khi có phần triển khai và được kiểm chứng.

## Quy tắc cập nhật tài liệu

- Thay đổi phạm vi hoặc công nghệ: cập nhật `product/decisions.md`, sau đó `product/spec.md`, rồi mới cập nhật design, UC, quality và plan liên quan.
- Thay đổi API: cập nhật DTO/backend, OpenAPI, generated type/client mobile và contract test trong cùng phase.
- Thêm địa điểm: thêm manifest/dataset có `destination_id`, chạy cổng dữ liệu và eval riêng; không sửa workflow theo tên địa điểm.
- Thay đổi metric hoặc fixture: ghi version và bảo đảm kết quả baseline/regression vẫn so sánh được.
- Không ghi secret, dữ liệu cá nhân, approval token thô hoặc tọa độ chính xác vào tài liệu, fixture hay trace mẫu.
- Khi nội dung cũ không còn đúng, xóa hoặc thay thế trực tiếp để tránh tồn tại hai hướng triển khai.
