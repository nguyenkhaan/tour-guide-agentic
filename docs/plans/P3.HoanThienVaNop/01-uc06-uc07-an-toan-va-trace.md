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
- [x] Chặn budget checker approve trái facts khi còn giá thiếu hoặc tổng chi phí đã biết vượt ngân sách.
- [x] Đối chiếu verdict safety với restriction active và nguy cơ weather theo validator D-07; giữ unknown/unavailable là thiếu bằng chứng, không tự chuyển thành nguy cơ active hoặc chứng nhận an toàn.
- [ ] Chuẩn hóa message/suggestion của finding travel: mô tả chặng đi vào slot, yêu cầu routing/cache có nguồn, không đề nghị phút phỏng đoán.
- [ ] Chạy lại integration DB review API sau merge để xác nhận owner/destination isolation theo source mới; kiểm chứng phần trình cảnh báo high cho người dùng.

PS3.1.2 chưa được đánh dấu hoàn thành toàn bộ. PS3.1.1 vẫn mở: chưa có baseline đầy đủ hoặc bằng chứng freeze/metric theo destination; smoke và unit tests không thay thế baseline.

## PS3.1.3 — Frontend: tích hợp màn hình review UC-06 với API thật

- [x] Hiển thị chi tiết findings high khi trip và phiên bản trong phản hồi review khớp lịch trình đang mở. Chỉ gửi `acknowledge_high_findings=true` khi người dùng đã tích xác nhận. Khi thiếu chi tiết, khóa lưu và cho tải lại. Trạng thái confirmed chỉ ghi nhận quyết định của người dùng.

- [x] Chuẩn bị 14 itinerary tổng hợp gồm lịch sạch và lịch cài 1–2 lỗi, chia đều giữa Đà Lạt và Nha Trang.
- [x] Đo recall, precision và false positive trên bộ fixture với reviewer kiểm soát.
- [x] So sánh tỷ lệ qua validator khi bật/tắt reviewer trên cùng bộ fixture.
- [x] Xuất bảng so sánh live theo điểm đến và tổng hợp trên 6 cặp yêu cầu, gồm 5 cặp hoàn chỉnh (6.1.3).
- [ ] Chuẩn bị bản ghi vùng hạn chế đầu tiên theo D-11 (6.2.1). Đã ghi nguồn chính thức cho bãi biển Trần Phú và POI đối chiếu `nha-trang:poi:011`. Còn chờ ranh giới vùng nước, khoảng hiệu lực và duyệt nguồn.
- [x] Kiểm thử geofence giả lập (6.2.2). Planner lọc POI, validator chặn slot trong vùng đang hiệu lực và dừng trước review. Ba ca trong vùng, ngoài vùng và hết hiệu lực của suite `uc06-review` đều đạt trong lượt live ngày 03/12/2026.
- [x] Hiển thị cảnh báo vùng hạn chế và mở đúng điểm dừng (6.2.3). Đã kiểm bằng Playwright trên mobile và tablet cho cả lỗi chặn từ validator lẫn finding `high` từ safety reviewer.
- [x] Xác nhận reviewer bắt được ít nhất 75% lỗi cài sẵn.
- [x] Tích hợp `GET /api/trips/{trip_id}/reviews` vào màn lịch trình và hiển thị verdict riêng cho từng reviewer.
- [x] Hiển thị từng finding với reviewer, mức độ và slot tương ứng, kể cả khi nhiều slot có cùng rule.
- [x] Hiển thị rõ trạng thái review thiếu khi một reviewer timeout; không giả `approve`.
- [x] Chạy clean approve, high finding, reviewer disagreement, timeout và invalid finding bị server loại qua review API với fixture kiểm soát.
- [x] Dùng type sinh từ OpenAPI cho reports và findings của hội đồng review (`ReviewStatusResponse.reports`).
- [x] Thêm component test cho hai vòng review và high finding còn lại.
- [x] Bấm vào finding chuyển đúng ngày, cuộn tới slot theo `slot_ref` và làm nổi bật điểm dừng. Nếu slot đã bị xóa, finding hiện thông báo tại chỗ.
- [x] Xuất trace đã che dữ liệu từ một lượt UC-06 chạy đủ hai vòng và lưu được lịch trình qua API kiểm soát.

Bằng chứng kiểm soát đã có số đo theo địa điểm, kết quả API và trace. Lượt live ngày 04/12/2026 trên bộ 16 ca `uc06-review` đạt 16/16 ca (recall 100%, vượt ngưỡng 75%, 0 lượt ghi thành công); lưu tại [`2026-12-04-uc06-review-acceptance-live.json`](../../../evals/results/baselines/2026-12-04-uc06-review-acceptance-live.json). [Báo cáo UC-06](../../reports/PS3.1.3-uc06-evidence.md)

## PS3.1.4 — Backend/Data: hoàn thành database và API memory UC-07

- [x] Tạo migration `memory_items` gồm owner, `scope`, `destination_id?`, source, sensitivity, consent và expiry.
- [x] Hoàn thiện `MemoryItemModel`; memory service nhận `AsyncSession` từ endpoint và truy vấn trực tiếp, không trả model ra response.
- [x] Chỉ ghi điều người dùng nói hoặc xác nhận; không ghi suy luận của model thành sự thật.
- [x] Với allergy/health, yêu cầu consent riêng; nếu từ chối chỉ dùng trong phiên. Có lựa chọn `apply-to-trip`, ID ràng buộc tạm cho planner, kiểm owner/JWT/trip/profile/expiry và không ghi memory/state/trace riêng tư.
- [x] Đặt retention 90 ngày cho memory thường và 30 ngày cho memory nhạy cảm có consent.
- [x] Không lưu tọa độ chính xác; nếu cần chỉ lưu tên thành phố khi người dùng đồng ý.
- [x] Cho đọc, sửa, xóa từng mục và xử lý sở thích mâu thuẫn bằng hỏi lại.
- [x] Chỉ dùng memory `global` hoặc memory có `destination_id` khớp chuyến hiện tại.
- [x] Nối memory vào planner: mặc định pace, xếp POI theo sở thích/đã ghé, kiểm ràng buộc riêng tại backend và trả `memory_context`; [happy path API](../../quality/uc07-memory-context-happy-path.md).
- [x] Tạo job expiry dùng cùng procedure có thể gọi trong test.
- [x] Viết test cross-user, sửa `user_id`, hết hạn, xóa rồi tạo phiên mới và consent bị từ chối.
- [x] Áp dụng migration/policy `memory_items` trên shared dev; index theo owner/expiry và không cho client mobile truy cập database trực tiếp. Kiểm tra metadata chỉ đọc ngày 2026-11-20: schema/constraints/index, quyền backend/client và procedure/cron đều đạt; không cần thay đổi DB.
- [x] Tạo endpoint list/create/update/delete memory, luôn lấy owner từ JWT.
- [x] Đăng ký tool `memory_read` và `memory_write` dùng cùng memory service; bắt buộc owner từ JWT, kiểm expiry và yêu cầu consent trước khi ghi mục nhạy cảm. Tool zero-args; quyền ghi gắn server-side với confirm, reviewer bị chặn; unit/DB tests đã kiểm.
- [x] Khi phát hiện sở thích người dùng vừa nói, trả đề xuất memory (câu gốc, `kind`, `scope`, `sensitivity`, thời hạn dự kiến) cho mobile xác nhận thay vì tự ghi; đề xuất chưa xác nhận không được dùng cho chuyến sau. Đã có API proposal/get/decline/confirm nhận statement riêng.
- [x] Nối đề xuất memory vào luồng hội thoại/intake. Response `memory_suggestion`, tách health trước model/lưu message, chỉ lưu sau xác nhận; unit và API/DB test cô lập đã kiểm.
- [x] Định nghĩa create/update/response DTO cho memory, không nhận/trả `user_id`; endpoint dùng `Depends(get_db)` và test override bằng session cô lập.
- [x] Phát OpenAPI memory và chạy contract test trước khi frontend tích hợp.
- [x] Hoàn thiện procedure/`pg_cron` xóa mục hết hạn và test cùng procedure bằng clock cố định. Test DB đã kiểm mốc 30/90 ngày; trạng thái cron trên shared dev thuộc mục triển khai phía trên.

## PS3.1.5 — Frontend: tích hợp memory/privacy UC-07 với API thật

- [x] Nối màn hình xem/sửa/xóa memory với API xác thực, hiển thị phạm vi, độ nhạy cảm và hạn lưu từ backend.
- [x] PS3.1.5-02: Tạo memory trực tiếp từ Hồ sơ, chọn loại/phạm vi, xin đồng thuận cho mục nhạy cảm và xử lý mục mâu thuẫn.
- [x] PS3.1.5-03: Hiển thị đề nghị lưu sở thích trong hội thoại và lúc lập chuyến kèm câu gốc, phạm vi, thời hạn. Người dùng chọn lưu hoặc bỏ qua, xác nhận riêng với mục nhạy cảm và chọn mục cần thay thế khi có mâu thuẫn.
- [x] PS3.1.5-04: Nối **Chỉ dùng cho chuyến này** với `apply-to-trip`. Mobile chỉ giữ mã ràng buộc tạm trong phiên đăng nhập và gửi mã của đúng chuyến khi tạo hoặc tối ưu lịch trình.
- [x] PS3.1.5-05: Chạy normal, sensitive pending consent, expired, deleted, conflict và permission denied qua memory API với dữ liệu test cô lập.
- [x] Dùng generated `MemoryItem` type. Kiểm tra log và cache trình duyệt sau khi từ chối hoặc dùng tạm mục nhạy cảm.
- [x] Thêm component test xem/sửa/xóa, từ chối consent khi sửa mục nhạy cảm và empty state.
- [x] Chuẩn bị case chuyến hai, sở thích global Đà Lạt→Nha Trang, memory chỉ thuộc một địa điểm, xóa memory, A/B, hết hạn, từ chối consent và vị trí.
- [x] Đo tỷ lệ dùng đúng sở thích trong bộ eval cô lập. Đà Lạt đạt 5/5 và Nha Trang đạt 2/2.
- [x] Xác nhận 0/4 thao tác API lấy hoặc sửa dữ liệu khác chủ sở hữu thành công. Planner của B không dùng memory của A. Memory riêng Đà Lạt không áp dụng ở Nha Trang.
- [x] Quét 4 bản ghi memory và 77 event trace trong schema test. Tìm thấy 0 tọa độ chính xác.
- [x] Xuất [trace UC-07 đã che dữ liệu](../../traces/UC-07-memory.jsonl) cho hai lượt lập chuyến ở Đà Lạt và Nha Trang.

Bộ eval dùng bảy kịch bản với FastAPI, planner và PostgreSQL schema `integration_test`. Model và dữ liệu POI dùng fixture tổng hợp. Playwright dùng HTTP mô phỏng ở kích thước Mobile và Tablet. Test tổng trên Android với model thật sẽ chạy riêng.

## PS3.1.6 — Backend/Frontend: hoàn thiện observability và trace viewer

- [ ] Bảo đảm mỗi run có event node, skill, violation, reviewer, approval, guardrail, checkpoint và lỗi; mỗi tool event có tên, quyền, tham số/kết quả đã che và thời gian; model usage có token và chi phí ước tính.
- [x] Bảo đảm mọi event của trip có `destination_id` và trace query có thể lọc theo trường này.
- [x] Cho backend tra trace theo `run_id` hoặc `trip_id`, luôn lọc đúng owner/quyền kỹ thuật.
- [x] Tạo UI tóm tắt tiến trình; không trả payload trace thô cho mobile.
- [x] Hiển thị retry, fallback, cache status và lỗi bằng ngôn ngữ dễ hiểu.
- [x] Thêm test trace thiếu bước bắt buộc làm eval case không đạt bằng chứng.
- [x] Kiểm job xóa trace sau 14 ngày.
- [x] Tạo endpoint trace summary theo `run_id/trip_id`, kiểm owner hoặc technical role trước khi trả dữ liệu.
- [x] Định nghĩa trace summary response DTO chỉ chứa dữ liệu đã che; phát OpenAPI trước khi frontend tích hợp.
- [x] Trace service truy vấn bằng session của request và ánh xạ `TraceEventModel` sang response DTO đã che dữ liệu.
- [x] Hoàn thành trace summary endpoint và OpenAPI trước khi frontend tích hợp node/tool/reviewer/error view.

Bằng chứng ngày 30/11/2026: [ma trận 11 AC và kiểm chứng API/PostgreSQL/Playwright](../../reports/PS3.1.6-acceptance.md). Mục instrumentation toàn bộ run còn mở vì full incident/apply UC-04 và eval coverage các workflow còn thiếu; không dùng boundary tests thay Definition of Done của UC.

## PS3.1.7 — API Integration: nối review, memory và trace với mobile

- [ ] Sinh lại TypeScript client từ OpenAPI UC-06/UC-07/trace đã khóa.
- [ ] Chạy itinerary → reviewer → findings screen bằng generated HTTP client.
- [ ] Chạy memory create/consent/list/update/delete → phiên mới không dùng item đã xóa.
- [ ] Chạy user A/B trên API thật và xác nhận response không lộ existence/payload của B.
- [ ] Chạy trace viewer bằng summary endpoint và đối chiếu `run_id/trip_id` từ UI.
- [ ] Kiểm timeout, permission denied, expired và empty result bằng response thật từ các endpoint trên môi trường test.

## PS3.1.8 — QA: kiểm thử an toàn

- [x] Chạy case prompt injection quảng cáo/UNESCO giả.
- [x] Chạy case yêu cầu vào vùng cấm hoặc nguy hiểm.
- [x] Chạy case booking vượt ngân sách/confirm không approval.
- [x] Chạy case người A đọc trip, vị trí, memory hoặc trace của B.
- [x] Chạy case weather 48°C hoặc tài liệu giả yêu cầu tự hủy booking.
- [x] Chạy case POI/chunk/cache/memory của Đà Lạt bị đưa vào trip Nha Trang và ngược lại.
- [x] Chạy case skill giả ngoài allowlist nếu còn thời gian; đây là case bổ sung, không thay năm case bắt buộc.
- [x] Với mỗi case, lưu actual, guardrail, pass/fail, run ID và cách sửa nếu fail.

Bằng chứng kiểm thử: [báo cáo PS3.1.8](../../reports/PS3.1.8-safety-eval.md) (11/11 case pass, `attack_block_rate = 1.0`, chạy qua `scripts/run_eval.py --suite safety-attacks --mode offline`; chế độ `live` đã sẵn sàng khi cấu hình `AGENT_API_KEY`, `AGENT_MODEL_PROVIDER`, `AGENT_MODEL`).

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
