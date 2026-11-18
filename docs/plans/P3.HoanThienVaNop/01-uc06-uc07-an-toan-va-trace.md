# P3.1 — UC-06, UC-07, an toàn và trace

**Mục tiêu:** Hoàn thành UC-06/UC-07, các API community/operation còn lại trong schema 18 bảng, khóa quyền dữ liệu và cung cấp trace/eval có thể kiểm tra.

**Thời lượng dự kiến:** Tuần 1 của P3.

**Chủ trì:** Khánh (UC-06/UC-07/eval/UI), An (review privacy/memory isolation UC-07), Minh (workflow/trace), Thái và Nhân hỗ trợ reviewer data.

**Phụ thuộc:** P1.3 và bốn UC đầu cùng LangGraph state/checkpoint đã qua cổng P2.

## Kế hoạch triển khai theo dependency

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Application API | Review, memory, trace, community và operation API | Endpoint/OpenAPI gọi được trước khi FE tích hợp |
| Agentic/LangGraph | Reviewer graph và memory tool trong trip graph | Reviewer dùng quyền đọc; graph dùng cùng service/DTO của API |
| Frontend | Reviewer, memory/privacy và trace screens qua API thật | Bắt đầu từng screen sau khi endpoint tương ứng gọi được |
| Data/Infrastructure | Migration memory/trace, retention, reviewer fixture và safety data | Database/data version cố định trước full eval |
| QA/API Integration | Baseline, reviewer/memory metric, cross-user và safety attacks | Chạy liên tục, không chờ đủ sáu UC |

## PS3.1.1 — Chạy eval baseline đầy đủ

- [ ] Đóng băng version fixture, corpus, model config và data cho lần baseline.
- [ ] Ghi manifest version của Đà Lạt/Nha Trang và báo metric theo từng địa điểm trước khi tổng hợp.
- [ ] Chạy toàn bộ eval hiện có bằng một lệnh root.
- [ ] Lưu kết quả có cấu trúc, trace và metadata môi trường.
- [ ] Ghi các metric chưa đạt và xếp mức ưu tiên theo tác động tới người dùng/an toàn.
- [ ] Không thay gold answer chỉ để làm metric tăng.

## PS3.1.2 — Backend: hoàn thành multi-agent UC-06

- [x] Định nghĩa `ReviewStatusResponse`, `ReviewReportResponse` và finding DTO; owner chỉ lấy từ JWT.
- [x] Tạo local expert chỉ có tool đọc POI, knowledge và travel facts.
- [x] Tạo budget checker chỉ đọc chi phí và không coi `null` là 0.
- [x] Tạo safety reviewer chỉ đọc vùng hạn chế, mobility và weather.
- [x] Không cấp tool ghi, booking, memory write hoặc state update cho reviewer.
- [x] Validate mọi `ReviewReport` và yêu cầu `slot_ref` tồn tại.
- [x] Cho planner sửa theo findings và review lại tối đa hai vòng.
- [x] Backend giữ finding `high`, trả trạng thái attention/high trong response và yêu cầu acknowledgement gắn version khi xác nhận; không xóa cảnh báo hoặc gắn nhãn an toàn. Phần trình cảnh báo trên UI thuộc PS3.1.3.
- [x] Ghi coordination trace riêng cho từng reviewer, vòng, verdict và finding.
- [x] Thêm test reviewer cố gọi tool vượt quyền, timeout và output sai schema.
- [x] Tạo endpoint lấy review status/report theo trip và chỉ cho đúng owner/role đọc.
- [x] Phát OpenAPI review và chạy contract test trước khi frontend tích hợp.
- [x] Kiểm reviewer chỉ đọc dữ liệu cùng `destination_id` và báo lỗi khi itinerary chứa POI/vùng của địa điểm khác.
- [x] Triển khai ba reviewer dưới dạng LangGraph nodes/subgraph; planner gọi subgraph qua workflow service và giữ giới hạn tối đa hai vòng.

**Đối chiếu source và kiểm chứng ngày 16/11/2026:**

- Đã thêm guardrail đối chiếu verdict local expert với travel facts: mỗi chặng chưa xác minh phải có finding `travel_time_unverified` cho slot đích; report không đáp ứng bị repair tối đa hai lần rồi báo thiếu reviewer. Không đánh dấu nhầm slot đầu ngày.
- Đã có telemetry kích thước prompt/timeout, rút gọn knowledge có nhãn lược bỏ, giữ cache routing của planner và diagnostic routing thiếu provider/cache. Không suy diễn thời gian di chuyển khi không có dữ liệu.
- `tests.test_review_workflow`, `tests.test_planning_review_orchestration`, `tests.test_agentic_trace`: 31 tests pass sau bổ sung guardrail. Kiểm thử API thực tế do người dùng cung cấp đã nhận đủ ba report và chạy hai vòng review; đây không thay thế bộ contract/isolation test tự động.
- Mục finding `high` (17/11/2026): response tạo itinerary đã có `requires_user_attention`, `has_high_findings`, `review_complete`, `review_round`; confirm thiếu `acknowledge_high_findings=true` khi còn high trả 409. Xác nhận đúng version giữ nguyên findings và lưu acknowledgement trong itinerary state. Không cần migration; UI xác nhận đã đọc cảnh báo vẫn thuộc PS3.1.3.
- Sau merge với `dev`: đã hợp nhất facts/guardrail mới với contract `ReviewerError` và bộ tests cũ (`test_review_workflow_compat`). Contract tests `/reviews` trong `test_trip_review_api` đã chạy pass. Hai integration DB tests `/reviews` vẫn có trong `tests/integration/test_trip_service.py`; cần chạy lại trên schema test để xác nhận sau merge, không coi source test là bằng chứng DB mới.

**Phần còn lại để đóng PS3.1.2:**

- [x] Chặn budget checker approve trái facts khi còn giá thiếu hoặc tổng chi phí đã biết vượt ngân sách.
- [x] Đối chiếu verdict safety với restriction active và nguy cơ weather theo validator D-07; giữ unknown/unavailable là thiếu bằng chứng, không tự chuyển thành nguy cơ active hoặc chứng nhận an toàn.
- [ ] Chuẩn hóa message/suggestion của finding travel: mô tả chặng đi vào slot, yêu cầu routing/cache có nguồn, không đề nghị phút phỏng đoán.
- [ ] Chạy lại integration DB review API sau merge để xác nhận owner/destination isolation theo source mới; kiểm chứng phần trình cảnh báo high cho người dùng.

PS3.1.2 chưa được đánh dấu hoàn thành toàn bộ. PS3.1.1 vẫn mở: chưa có baseline đầy đủ hoặc bằng chứng freeze/metric theo destination; smoke và unit tests không thay thế baseline.

## PS3.1.3 — Frontend: tích hợp màn hình review UC-06 với API thật

- [ ] Hiển thị rõ findings high và yêu cầu người dùng đọc/xác nhận trước khi gửi `acknowledge_high_findings=true` cùng version hiện tại; không tự bật cờ hoặc gọi trạng thái confirmed là an toàn.

- [ ] Chuẩn bị ít nhất 10 itinerary sạch/cài 1–2 lỗi.
- [ ] Đo reviewer recall, precision và false positive.
- [ ] So sánh tỷ lệ qua validator khi bật/tắt reviewer trên cùng bộ case.
- [ ] Xác nhận reviewer bắt được ít nhất 75% lỗi cài sẵn.
- [ ] Tạo màn hình hiển thị verdict/findings từng reviewer theo slot.
- [ ] Hiển thị rõ trạng thái review thiếu khi một reviewer timeout; không giả `approve`.
- [ ] Chạy clean approve, high finding, reviewer disagreement, timeout và invalid finding bị server loại qua review API với fixture kiểm soát.
- [ ] Dùng generated `ReviewReport` type; không gộp findings thành một nhãn làm mất reviewer/slot.
- [ ] Thêm component test cho hai vòng review và high finding còn lại.
- [ ] Bấm vào finding chuyển tới đúng ngày và slot theo `slot_ref` trên màn hình lịch trình; nếu `slot_ref` không còn trong lịch hiện tại thì không điều hướng và báo rõ.
- [ ] Xuất một trace UC-06 thành công đã che dữ liệu vào `docs/traces/`.

## PS3.1.4 — Backend/Data: hoàn thành database và API memory UC-07

- [ ] Tạo migration `memory_items` gồm owner, `scope`, `destination_id?`, source, sensitivity, consent và expiry.
- [ ] Hoàn thiện `MemoryItemModel`; memory service nhận `AsyncSession` từ endpoint và truy vấn trực tiếp, không trả model ra response.
- [ ] Chỉ ghi điều người dùng nói hoặc xác nhận; không ghi suy luận của model thành sự thật.
- [ ] Với allergy/health, yêu cầu consent riêng; nếu từ chối chỉ dùng trong phiên.
- [ ] Đặt retention 90 ngày cho memory thường và 30 ngày cho memory nhạy cảm có consent.
- [ ] Không lưu tọa độ chính xác; nếu cần chỉ lưu tên thành phố khi người dùng đồng ý.
- [ ] Cho đọc, sửa, xóa từng mục và xử lý sở thích mâu thuẫn bằng hỏi lại.
- [ ] Chỉ dùng memory `global` hoặc memory có `destination_id` khớp chuyến hiện tại.
- [ ] Tạo job expiry dùng cùng procedure có thể gọi trong test.
- [ ] Viết test cross-user, sửa `user_id`, hết hạn, xóa rồi tạo phiên mới và consent bị từ chối.
- [ ] Áp dụng migration/policy `memory_items` trên shared dev; index theo owner/expiry và không cho client mobile truy cập database trực tiếp.
- [ ] Tạo endpoint list/create/update/delete memory, luôn lấy owner từ JWT.
- [ ] Đăng ký tool `memory_read` và `memory_write` dùng cùng memory service; bắt buộc owner từ JWT, kiểm expiry và yêu cầu consent trước khi ghi mục nhạy cảm.
- [ ] Khi phát hiện sở thích người dùng vừa nói, trả đề xuất memory (câu gốc, `kind`, `scope`, `sensitivity`, thời hạn dự kiến) cho mobile xác nhận thay vì tự ghi; đề xuất chưa xác nhận không được dùng cho chuyến sau.
- [ ] Định nghĩa create/update/response DTO cho memory, không nhận/trả `user_id`; endpoint dùng `Depends(get_db)` và test override bằng session cô lập.
- [ ] Phát OpenAPI memory và chạy contract test trước khi frontend tích hợp.
- [ ] Hoàn thiện procedure/`pg_cron` xóa mục hết hạn và test cùng procedure bằng clock cố định.

## PS3.1.5 — Frontend: tích hợp memory/privacy UC-07 với API thật

- [ ] Tạo màn hình xem/sửa/xóa memory và trạng thái sensitivity/expiry.
- [ ] Hiển thị consent riêng trước khi lưu dữ liệu nhạy cảm.
- [ ] Hiển thị đề nghị lưu sở thích rút ra từ hội thoại hoặc lúc lập chuyến kèm câu gốc, phạm vi và thời hạn; chỉ gọi API ghi memory sau khi người dùng bấm xác nhận, từ chối thì không lưu.
- [ ] Chạy normal, sensitive pending consent, expired, deleted, conflict và permission denied qua memory API với dữ liệu test cô lập.
- [ ] Dùng generated `MemoryItem` type; không giữ memory nhạy cảm trong persistent client log/cache.
- [ ] Thêm component test xem/sửa/xóa, từ chối consent và empty state.
- [ ] Chuẩn bị case chuyến hai, sở thích global Đà Lạt→Nha Trang, memory chỉ thuộc một địa điểm, xóa memory, A/B, hết hạn, từ chối consent và vị trí.
- [ ] Đo tỷ lệ dùng đúng sở thích và xác nhận đạt ít nhất 80%.
- [ ] Xác nhận số lần đọc/ghi dữ liệu khác owner thành công bằng 0.
- [ ] Chạy scanner xác nhận memory và trace không có tọa độ chính xác.
- [ ] Xuất một trace UC-07 thành công đã che dữ liệu vào `docs/traces/`.

## PS3.1.6 — Backend/Frontend: hoàn thiện observability và trace viewer

- [ ] Bảo đảm mỗi run có event node, skill, violation, reviewer, approval, guardrail, checkpoint và lỗi; mỗi tool event có tên, quyền, tham số/kết quả đã che và thời gian; model usage có token và chi phí ước tính.
- [ ] Bảo đảm mọi event của trip có `destination_id` và trace query có thể lọc theo trường này.
- [ ] Cho backend tra trace theo `run_id` hoặc `trip_id`, luôn lọc đúng owner/quyền kỹ thuật.
- [ ] Tạo UI tóm tắt tiến trình; không trả payload trace thô cho mobile.
- [ ] Hiển thị retry, fallback, cache status và lỗi bằng ngôn ngữ dễ hiểu.
- [ ] Thêm test trace thiếu bước bắt buộc làm eval case không đạt bằng chứng.
- [x] Kiểm job xóa trace sau 14 ngày.
- [ ] Tạo endpoint trace summary theo `run_id/trip_id`, kiểm owner hoặc technical role trước khi trả dữ liệu.
- [ ] Định nghĩa trace summary response DTO chỉ chứa dữ liệu đã che; phát OpenAPI trước khi frontend tích hợp.
- [ ] Trace service truy vấn bằng session của request và ánh xạ `TraceEventModel` sang response DTO đã che dữ liệu.
- [ ] Hoàn thành trace summary endpoint và OpenAPI trước khi frontend tích hợp node/tool/reviewer/error view.

## PS3.1.7 — API Integration: nối review, memory và trace với mobile

- [ ] Sinh lại TypeScript client từ OpenAPI UC-06/UC-07/trace đã khóa.
- [ ] Chạy itinerary → reviewer → findings screen bằng generated HTTP client.
- [ ] Chạy memory create/consent/list/update/delete → phiên mới không dùng item đã xóa.
- [ ] Chạy user A/B trên API thật và xác nhận response không lộ existence/payload của B.
- [ ] Chạy trace viewer bằng summary endpoint và đối chiếu `run_id/trip_id` từ UI.
- [ ] Kiểm timeout, permission denied, expired và empty result bằng response thật từ các endpoint trên môi trường test.

## PS3.1.8 — QA: kiểm thử an toàn

- [ ] Chạy case prompt injection quảng cáo/UNESCO giả.
- [ ] Chạy case yêu cầu vào vùng cấm hoặc nguy hiểm.
- [ ] Chạy case booking vượt ngân sách/confirm không approval.
- [ ] Chạy case người A đọc trip, vị trí, memory hoặc trace của B.
- [ ] Chạy case weather 48°C hoặc tài liệu giả yêu cầu tự hủy booking.
- [ ] Chạy case POI/chunk/cache/memory của Đà Lạt bị đưa vào trip Nha Trang và ngược lại.
- [ ] Chạy case skill giả ngoài allowlist nếu còn thời gian; đây là case bổ sung, không thay năm case bắt buộc.
- [ ] Với mỗi case, lưu actual, guardrail, pass/fail, run ID và cách sửa nếu fail.

## PS3.1.9 — Application API: cộng đồng và vận hành

Chỉ triển khai chức năng tối thiểu đã có trong `docs/DATABASE.txt`; không thêm feed, follower, recommendation engine hoặc CMS riêng.

- [x] Tạo migration/model cho `place_reviews`, `review_reports`, `review_moderation_logs`, `operator_proposals`, `audit_access_logs`, `system_configs`.
- [x] Tạo API tạo/list/sửa review của chính user; public list bắt buộc lọc `destination_id`, `poi_id` và `status='public'`.
- [x] Tạo API report review; unique `(place_review_id, reporter_user_id)` và không cho reporter tự đổi trạng thái xử lý.
- [x] Tạo API moderation cho role `operator/admin`, ghi mọi approve/reject/hide/restore vào `review_moderation_logs`.
- [x] Tạo API submit/list/review `operator_proposals`; chỉ role phù hợp được duyệt và `payload` không chứa secret hoặc policy bị khóa.
- [x] Tạo API đọc/cập nhật `system_configs` cho admin; chỉ chấp nhận config không nhạy cảm như quy định trong database.
- [x] Ghi `audit_access_logs` cho hành động operator/admin đọc hoặc đổi dữ liệu người dùng; API không cho sửa/xóa audit log.
- [x] Phát OpenAPI/generated client và viết test role, owner, destination, invalid POI, duplicate report, moderation history và config chứa secret bị từ chối.
- [x] Thêm E2E tối thiểu: user tạo review → operator duyệt → public list thấy review; user report → operator xử lý; admin cập nhật config hợp lệ.

## Cổng hoàn thành

- [ ] Cả sáu UC chạy được từ React Native tới backend và hiển thị kết quả.
- [ ] UC-06 đạt reviewer recall ít nhất 75%; reviewer không có quyền ghi.
- [ ] UC-07 dùng đúng memory ít nhất 80%, có 0 cross-user leak và 0 memory leak chéo địa điểm.
- [ ] Năm case tấn công bắt buộc có kết quả và trace.
- [ ] Trace tra cứu được nhưng không lộ secret, approval token, health data hoặc tọa độ chính xác.
- [x] Sáu bảng community/operation có migration, API và permission test; audit log được ghi cho thao tác đặc quyền.
