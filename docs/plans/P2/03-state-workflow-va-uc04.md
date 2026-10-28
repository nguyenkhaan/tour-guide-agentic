# P2.3 — LangGraph, state, human approval và UC-04

**Mục tiêu:** Chuyển luồng chính sang LangGraph có checkpoint, dừng/chạy tiếp, context compaction và bước người dùng duyệt; hoàn thành UC-04 và mock booking an toàn.

**Thời lượng dự kiến:** Tuần 3 của P2.

**Chủ trì:** An (state/UC-04), Minh (workflow/booking), Thái (validator), Khánh (UI/eval).

**Phụ thuộc:** UC-01, UC-02 và UC-03 đã chạy được; Supabase project/config đã sẵn sàng.

## Kế hoạch chạy song song

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Backend | LangGraph, checkpoint, incident replan, compaction và approval API | Khóa state/decision contract đầu tuần |
| Frontend | Incident options, resume, booking confirmation bằng mock | Tích hợp resume/decision giữa tuần |
| Data/Infrastructure | Hoàn thiện migration state/trace/approval, retention và test A/B | Migration version cố định trước E2E |
| QA/API Integration | Resume/fault/idempotency/compaction fixture và E2E | Chạy sau mỗi thay đổi state transition |

## Step 1 — Data/Infrastructure: hoàn thiện database state và checkpoint

- [ ] Tạo migration `trip_states` với `trip_id`, `user_id`, `version`, `state_json`, `updated_at` và `expires_at`.
- [ ] Tạo migration `trace_events` theo schema version và retention 14 ngày.
- [ ] Buộc mọi query state/trace lọc theo `user_id` lấy từ JWT.
- [ ] Dùng version hoặc transaction để ngăn hai lần resume ghi đè nhau.
- [ ] Tạo job xóa trip state sau 30 ngày và trace sau 14 ngày.
- [ ] Viết test create/read/update/delete, stale version, cross-user và expiry procedure.
- [ ] Khi Supabase unavailable, trả lỗi rõ và không chuyển sang database local.
- [ ] Hoàn thiện `approval_records` với owner, trip, hold, action, displayed price, expiry, used_at và idempotency key.
- [ ] Áp dụng migration trên database mới và shared dev; lưu log/version migration.
- [ ] Thêm policy/test bảo đảm service repository luôn lọc owner và user A không đọc state/trace/approval của B.

## Step 2 — Backend: dựng LangGraph workflow

- [ ] Định nghĩa node intake, route, plan, validate, review placeholder, narrate, incident, approval và response.
- [ ] Định nghĩa state dùng các contract hiện có, không tạo schema song song khác tên.
- [ ] Thêm giới hạn hai lần sửa schema, bốn vòng planner và hai vòng reviewer.
- [ ] Checkpoint trước/sau node có thể dừng hoặc tạo side effect.
- [ ] Ghi progress event cho node, tool, skill, validation, checkpoint và error.
- [ ] Thêm integration test cho route UC-01, UC-02, UC-03 và nhánh lỗi.
- [ ] Xác nhận cuối P2 có hơn ba UC chạy được từ ứng dụng: UC-01, UC-02, UC-03 và UC-04.

## Step 3 — Backend: xây incident replanning UC-04

- [ ] Tạo skill `incident-replanning` có input/output, tool cho phép, giới hạn quyền và final check.
- [ ] Ghi checkpoint trước khi xử lý mưa, đóng cửa, trễ giờ, mệt hoặc sự cố khác.
- [ ] Xác định slot bị ảnh hưởng và khóa slot đã hoàn thành.
- [ ] Giữ booking hiện có; thay đổi booking phải đi qua approval riêng.
- [ ] Tạo 1–3 phương án và chạy validator UC-02 cho từng phương án.
- [ ] Hiển thị tác động về thời gian, chi phí, booking và violation.
- [ ] Lưu `pending_decision`, dừng graph và chờ người dùng chọn.
- [ ] Khi người dùng chọn, kiểm decision ID và state version rồi commit atomically.
- [ ] Resume phải trả đúng phương án đang chờ, không sinh lại hoặc tạo slot trùng.
- [ ] Tool lỗi trước commit phải giữ nguyên lịch trình cũ.
- [ ] Tạo endpoint báo sự cố, lấy pending decision, chọn phương án và resume trip.
- [ ] Trả `409 conflict` cho decision ID/state version cũ thay vì commit lần hai.

## Step 4 — Backend: context compaction

- [ ] Lưu `context_window_tokens` theo model config, không hard-code vào business logic.
- [ ] Tính `effective_prompt_budget = min(12000, floor(context_window_tokens * 0.60))`.
- [ ] Compact khi input vượt 75% budget và luôn dành ít nhất 2.000 token cho output.
- [ ] Tóm tắt đủ năm phần: mục tiêu, ràng buộc, slot đã xong, trạng thái hiện tại, vấn đề mở/bước tiếp theo.
- [ ] Gắn `trip_id`, `state_version` và reference cần giữ vào summary.
- [ ] Nếu summary sai schema/version, bỏ summary và đọc checkpoint gốc.
- [ ] Ghi token trước/sau, model config và summary reference vào trace.

## Step 5 — Backend: human approval cho mock booking

- [ ] Triển khai search/hold với idempotency key và thời hạn hold.
- [ ] Trả response đủ giá, chính sách hủy, tổng chi và ngân sách còn lại để UI xác nhận.
- [ ] Cảnh báo và yêu cầu xác nhận lại nếu giá thay đổi hoặc vượt ngân sách.
- [ ] Chỉ phát `approval_id` sau thao tác xác nhận rõ ràng của đúng người dùng.
- [ ] Gắn approval với user, trip, hold, giá, action và thời hạn; chỉ dùng một lần.
- [ ] Mock confirm/cancel phải từ chối approval sai action, sai giá, sai owner, hết hạn hoặc đã dùng.
- [ ] Không ghi approval token thô vào trace.
- [ ] Viết test idempotency, replay, cross-user, changed price và missing approval.

## Step 6 — Frontend: incident, resume và booking bằng mock trước

- [ ] Tạo màn hình báo sự cố và chọn loại sự cố.
- [ ] Hiển thị 1–3 phương án, tác động và violation trước khi chọn.
- [ ] Khi mở lại app, tải đúng pending decision và trạng thái progress.
- [ ] Tạo màn hình booking hiển thị hold, giá, chính sách hủy, tổng chi và ngân sách còn lại.
- [ ] Chỉ bật hành động confirm sau thao tác rõ của người dùng; giá đổi phải quay lại bước xác nhận.
- [ ] Tạo mock state cho pending, resumed, stale decision, tool failure, approval expired và changed price.
- [ ] Dùng generated `TripState`, `PendingDecision`, `Approval` và tool error type.
- [ ] Thêm component test bảo đảm retry không mất lựa chọn đang xem và không tự confirm.

## Step 7 — API Integration: ghép workflow/state với mobile

- [ ] Sinh lại TypeScript client từ OpenAPI state/incident/booking đã khóa.
- [ ] Chạy incident screen bằng HTTP adapter, đóng app sau đề xuất và mở lại đúng pending decision.
- [ ] Chạy chọn phương án hai lần để xác nhận lần hai nhận conflict và không tạo slot trùng.
- [ ] Chạy hold → approval → confirm và changed-price → re-approval từ mobile tới mock booking HTTP.
- [ ] Đối chiếu progress UI với trace checkpoint/state version.
- [ ] Chạy fault E2E khi Supabase hoặc tool unavailable; lịch cũ phải còn nguyên.

## Step 8 — QA: eval UC-04, resume và compaction

- [ ] Chuẩn bị ít nhất 8 kịch bản sự cố, gồm ngắt một lần, ngắt hai lần và stale decision.
- [ ] Kiểm resume đúng bước, không lặp side effect và không tạo slot trùng.
- [ ] Kiểm ít nhất 85% phương án được chọn qua validator.
- [ ] Kiểm compaction đủ năm phần và recovery giữ state cũ khi tool lỗi.
- [ ] Xuất một trace UC-04 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] LangGraph điều phối ít nhất UC-01, UC-02, UC-03 và UC-04.
- [ ] Dừng/chạy tiếp đúng pending step trong mọi case resume bắt buộc.
- [ ] Không có side effect lặp khi retry/resume.
- [ ] Booking confirm/cancel thành công luôn có approval hợp lệ.
- [ ] Context compaction giữ đủ năm phần và đúng state version.
