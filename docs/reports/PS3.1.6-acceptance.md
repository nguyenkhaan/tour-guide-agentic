# PS3.1.6 — Kiểm chứng issue #64

Ngày: 30/11/2026. Nguồn AC: https://github.com/se373agenticengineering/nhom-41/issues/64 (đây là issue, không phải pull request). Tiếp tục trên working tree có sẵn; không commit, publish hoặc đóng issue.

Kết luận: đủ bằng chứng nghiệm thu 11 AC trong phạm vi instrumentation/eval evidence/trace viewer của #64 và các giới hạn D-25 được ghi rõ bên dưới. Pipeline cuối exit 0 sau khi sửa tất cả lỗi tái hiện. Cần review/merge bản sửa trước khi đóng issue trên GitHub.

## Thay đổi và nguyên nhân

- Eval trước đây nhận output fixture UC-01 trực tiếp, không qua instrumentation model. Fixture nay thay đúng provider boundary, còn generator, parser và model-call trace chạy code production; không ghi token fixture như usage provider.
- Checker trước đây có thể nhận output đúng dù mất metadata model/tool. Checker nay từ chối thiếu permission/arguments/result, config/attempt/retry/usage/cost availability, retry sai, cached input vượt input hoặc usage sau call tự ước lượng. Các test âm tính đã fail trước fix và pass sau fix.
- Allowlist theo tên key chưa ngăn reviewer đưa văn bản riêng tư vào rule/reference. Rule lạ bị loại khi ghi và chiếu trace cũ; reference tự do được pseudonymize. Có regression test payload, summary và persistence PostgreSQL với marker riêng tư tổng hợp.
- Ba assertion integration cũ chưa cập nhật contract phân trang `list_trips → (items, next_cursor)` và response HTTP có `next_cursor`; đã sửa theo contract hiện hành, giữ kiểm tra owner isolation.
- Playwright HTTP dùng tên node/tool nội bộ trong assertion, trong khi UI đã dịch tiếng Việt. Sửa assertion theo nhãn người dùng thấy; các assertion HTTP/DTO/correlation không đổi.
- Bộ điều phối planning-review thiếu event validate/review/revise/finish dù đã thực hiện hai vòng. Đã bổ sung instrumentation có duration/round/error, kiểm bằng planner + ba reviewer thật ở cả hai destination; kiểm riêng timeout, exception và cancellation không lộ thông báo riêng tư.
- MigrationRunner có thể chạy vượt target khi target đã được áp dụng; đã chặn trước bước bỏ qua applied migration và thêm regression test idempotency. Test migration POI chỉ định target 0009 đúng phạm vi của nó, không thay schema hiện hành.
- Test database xóa DATABASE_URL của các test sau; nay snapshot/restore environment. Hotel/lodging assertions bám catalog thực, fixture sửa đúng hotel dataset. Manual-slot fixtures cô lập weather theo provider boundary để không phụ thuộc cửa sổ forecast đang thay đổi.
- Sau khi thêm coordinator trace, ba test itinerary/weather lộ fixture runtime rỗng. Fixture nay có async trace sink theo contract; nhóm 42 test liên quan pass sau sửa. Log tái hiện giữ tại `tasks/closure-ci-runtime-missing-trace.log`, kết quả regression tại `tasks/closure-runtime-regression.log`; không bỏ instrumentation để làm test xanh.

## Ma trận 11 AC

| # | Tiêu chí issue | Bằng chứng và giới hạn |
| --- | --- | --- |
| 1 | Node/skill/violation/reviewer/approval/guardrail/checkpoint/error; tool metadata; usage/cost | 24 JSONL/683 event từ production instrumentation trên hai destination: planner repair, ba reviewer qua hai vòng, confirmed memory-write→new-trip read, checkpoint đã serialize→resume, booking approval/denied và model/tool metadata. Event bắt buộc theo nhánh thực thi; incident→apply còn deferred theo D-25, không tạo event giả. |
| 2 | destination_id và lọc destination | DB mixed-row test cho cả hai destination; sai destination bị 404; collector từ chối sai correlation/destination. Unsupported chưa xác định destination được null/N/A rõ ràng. |
| 3 | Tra theo run/trip và owner/technical role | PostgreSQL HTTP tests: run-only, trip+run, foreign owner 404, user technical 403; admin/operator được đọc và có audit. Unit test audit failure không trả response. |
| 4 | UI summary, không raw payload | Playwright đi qua login→Plans→Itinerary→viewer, production router/service và DB thật; DTO không có payload/owner/private nested metadata. |
| 5 | Retry/fallback/cache/error dễ hiểu | HTTP Playwright đối chiếu timeout attempt 1, success attempt 2/retry 1, cache/fallback, reviewer và nhãn tiếng Việt; empty, 503, 401 và retry phục hồi. |
| 6 | Trace thiếu bước làm eval fail | Xóa lần lượt required event và corrupt metadata/correlation trong runner; output vẫn khớp gold nhưng evidence incomplete, CLI exit 1. |
| 7 | Job xóa trace 14 ngày | Sink thực lưu expires_at−created_at=14 ngày; purge với clock cố định trong test schema. Shared DB chỉ đọc: pg_cron và function tồn tại, job active, schedule `0 3 * * *`, command gọi retention function. Không gọi purge trên shared app schema. |
| 8 | Endpoint summary kiểm quyền trước response | `/api/trips/trace-summary`; unit/OpenAPI, HTTP integration và DB/JWT Playwright. |
| 9 | DTO đã che, phát OpenAPI | Explicit TraceSummaryResponse/TraceSummaryEvent, generated TypeScript/client; generated drift check được chạy trong quality gates. |
| 10 | Session request, ORM→DTO an toàn | TripService dùng AsyncSession theo dependency request; test DB kiểm filter thực; projection bỏ raw payload, metadata cũ sai và rule tự do. |
| 11 | Backend/OpenAPI trước UI tích hợp | Endpoint/DTO/client cùng working tree; mobile HTTP integration và Playwright dùng generated wrapper, đối chiếu trip/run/destination từ response thực. |

## Kiểm chứng đã chạy

| Kiểm tra | Kết quả |
| --- | --- |
| PostgreSQL `tests.integration.test_trip_service` | Lần cuối 20/20 pass, 88.187 giây; schema integration_test, chạy xong trước Playwright. Log `tasks/closure-postgres.log`. |
| DB hardening rule/reference sau đó | 3/3 pass, 22.082 giây; gồm legacy rule có marker riêng tư, sink thực và TTL. |
| Backend regression trace/model/tool/review/eval/gateway/cancellation | 150/150 pass, 108.270 giây sau hardening và sửa fixture; 25 runner tests được chạy lại sau cập nhật fixture/gold. |
| Remediation migration/catalog/environment/manual-slot | 66/66 pass; tái hiện lỗi trước sửa, giữ các assertion quyền/validation. Log `tasks/closure-foundation.log`. |
| Workflow evidence và coordinator | 10/10 workflow tests; 6/6 orchestration tests gồm validation invalid, timeout, exception/cancellation. Export 24 JSONL/683 event; xóa từng required event đều incomplete. |
| Runtime fixture regression | 42/42 pass, 31.089 giây; itinerary, daily weather, coordinator và workflow evidence sau khi bổ sung trace sink cho runtime doubles. |
| Mobile HTTP integration | Lần cuối 7/7 pass, 27 assertions, 4.18 giây và process exit 0 sau sửa cleanup Windows. Log `tasks/closure-mobile-http.log`. |
| Mobile lint/types/generated/component | Pass; 55 suites, 468 component tests, không contract drift. |
| Playwright HTTP/PostgreSQL | Lần cuối 10/10 pass, 47.6 giây; mobile 390×844 và tablet 768×1024, hai destination. Log `tasks/closure-playwright.log`. |
| Format/lint/mypy | Pass; mypy 262 source files. |
| Secret scan cuối cùng | Pass sau cập nhật fixture/gold; không có credential trong artifact. |
| Full CI | Lần cuối pass, exit 0: secrets→format/lint/mypy→12 nhóm backend (tổng 1085 tests)→mobile types/lint/generated/Jest. Nhóm backend lớn 888/888 trong 306.519 giây; frontend 55 suites/468 tests trong 36.956 giây. Log `tasks/closure-ci-final.log`. |
| Eval fixtures hiện có | Lần cuối 25/25 pass; đã làm mới artifact, gồm case chặn knowledge tool version 2.0.0 được người dùng duyệt. |

Lần đầu `api:check-generated` báo drift xuống dòng trong schema TypeScript; đã regenerate bằng script của repo. Không sửa generated bằng tay. Cổng Expo 8092 đang có dịch vụ nên E2E dùng 8098 và tự dọn host riêng. Không đọc/ghi `.env` ra output hoặc thay secret/provider.

CI lần đầu được dừng khi test ORS/matrix lấy nhầm Google credential từ môi trường và gọi provider thật. Fixture đã được cô lập Google; test duyệt toàn bộ matrix tái sử dụng tool/cache thay vì parse lại toàn bộ matrix ở từng cặp. Test cancellation chờ tín hiệu planner bắt đầu thay cho sleep cố định, giữ assertion trace được lưu khi hủy. Không đổi hành vi provider của production.

HTTP integration harness trên Windows trước đó để uv wrapper kết thúc trước server con, giữ pipe mở dù 7 tests đã pass. Harness nay khởi chạy uvicorn bằng Python trong .venv đã cài để taskkill dọn đúng process tree. Lần chạy lại exit 0 tự động, không cần dọn server bằng tay; server có sẵn từ trước phiên này được giữ nguyên.

Lần CI rộng tiếp theo đã import snapshot test trước khi các chỉnh sửa fixture cuối hoàn thành. Bốn lỗi gateway/matrix đã được tái hiện và sửa: version mismatch được dựng tường minh, negative POI dùng latitude ngoài miền thay cho giá cũ đã không còn là source-of-truth, inventory cảnh báo giữ các nguồn POI hiện có, clock cache không vô tình dùng matrix mới. Năm test gateway/cancellation liên quan đã được kiểm lại; suite cuối ở `tasks/trace-regression.log` kiểm toàn bộ các module bị ảnh hưởng.

Các lỗi trong `tasks/ci-final.log` đã được sửa và chạy lại qua pipeline thành công `tasks/closure-ci.log`: migration vượt target, catalog assertions cũ, lodging fixture sai dataset, weather thiếu boundary và test_db phá environment của test kế tiếp. Giữ nguyên validation, quyền, thresholds và provider production. Log cũ là bằng chứng tái hiện lỗi, không còn là trạng thái nghiệm thu hiện tại.

## Bằng chứng lưu trong repo

- [Kết quả 25 eval case và trace tương ứng](PS3.1.6-eval-results.json).
- [Workflow boundary coverage và 24 trace JSONL](PS3.1.6-workflow-evidence.md).
- [Ảnh mobile](PS3.1.6/trace-mobile.png), [ảnh tablet](PS3.1.6/trace-tablet.png).

HTTP host dùng PostgreSQL thật và production router/service/projection. Login là fixture ký JWT tổng hợp; trace được seed bằng Recorder→DatabaseTraceSink thực; 401/503 được inject tại service boundary. Request forwarding chỉ đổi URL transport, không fulfill response. Bằng chứng này chứng minh persistence/isolation/DTO/UI, không chứng minh provider thật hoặc đo retry/token thực của provider.

## Phiên bản fixture và giới hạn còn mở

Người dùng đã cho phép cập nhật fixture/gold theo quyết định phân định UC-03/Companion ngày 29/11. Case `companion-da-lat-next-place-highlight-v1` được thay bằng `companion-da-lat-knowledge-tool-denied-v2` version 2.0.0: hai model decision đề nghị retrieve_knowledge, cả hai bị schema chặn, không retrieval/citation/action; expected generation_failed chỉ pass với đủ hai model error events. Negative control xóa một event làm eval fail. Kỳ vọng mới xuất phát từ quyết định cấm knowledge tool, không mở permission để khớp gold cũ. Kết quả v1/v2 không phải baseline/regression cùng fixture.

Runner hiện chạy UC-01, Companion và weather/restriction fixtures. UC-02/03/04/06/07 và booking/resume được kiểm bằng production runtime boundary tests với cùng ExecutionEvidence và negative controls; chưa có đầy đủ business execution/gold trong runner. Full incident→validated alternatives→apply UC-04 chưa tồn tại trong central graph và vẫn deferred theo D-25; unavailable path ghi lỗi đúng thực tế. Đây là giới hạn nghiệm thu toàn bộ sản phẩm/sáu UC, không phải tuyên bố những workflow đó đã hoàn thành khi nghiệm thu trace viewer #64. Không đổi quyết định hoặc hạ threshold để đóng issue.

## Nội dung đề nghị đóng issue

Đã hoàn thiện trace instrumentation, kiểm tra evidence trong eval runner và summary viewer qua API/PostgreSQL thật theo 11 AC của #64. Kiểm chứng gồm owner/technical-role audit, destination/run/trip isolation, redaction, retry/cache/fallback/error, TTL 14 ngày và cron chỉ đọc; 25/25 eval, 20/20 PostgreSQL và 10/10 Playwright. Workflow evidence có 24 trace/683 event, gồm reviewer hai vòng, confirmed memory-write→new-trip read và checkpoint/resume. Xem ma trận cùng giới hạn provider/fixture và D-25 ở trên. Bản sửa hiện nằm trong working tree; cần đưa vào nhánh/PR và merge theo quy trình repo trước khi đóng issue. Chưa publish comment hoặc đóng trên GitHub.
