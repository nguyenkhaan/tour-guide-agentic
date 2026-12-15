# Trace, audit và khả năng giải thích

## Mục tiêu

Mỗi lần chạy có `run_id`, mỗi chuyến có `trip_id` và `destination_id`. Nhóm có thể mở trace để thấy agent đã dùng dữ kiện nào, chọn nhánh nào, bị validator/reviewer chặn ở đâu, người dùng đã xác nhận điều gì và một case eval vì sao pass/fail.

## Event tối thiểu

| Trường | Ý nghĩa |
| --- | --- |
| `run_id`, `feature`, `trip_id`, `event_id`, `parent_event_id?` | Ghép các bước, phân loại feature chính của run và tra cứu |
| `destination_id` | Xác định manifest và kiểm dữ liệu không đi chéo địa điểm |
| `timestamp`, `duration_ms`, `node`, `event_type` | Thứ tự, thời gian, bước workflow |
| `tool_name?`, `permission?`, `arguments_redacted?`, `result_summary?`, `status` | Tool call, quyền read/write, lỗi, retry và fallback; chỉ public POI IDs đã kiểm catalog/số lượng/trạng thái, không lưu input tự do |
| `skill_name?`, `skill_version?` | Skill được gọi |
| `provider?`, `model?`, `operation?`, `attempt?`, `retry_count?`, `input_tokens?`, `cached_input_tokens?`, `output_tokens?`, `token_source?`, `api_cost_usd?`, `cost_status?`, `billing_tier?`, `price_card_version?` | Một model_call cho mỗi attempt thực; không cộng lại logical call; parse lỗi vẫn giữ usage provider đã nhận |
| `decision?`, `rule?`, `violation_refs?` | Route, validator, reviewer, guardrail |
| `approval_ref?`, `action?` | Quyết định booking; chỉ lưu tham chiếu, không lưu token approval thô |
| `state_version?`, `checkpoint_ref?` | Resume và chống lặp |

Trace UC-02 phải đủ mỗi vòng: tool đã gọi → lịch trình/phiên bản → violation → sửa. Trace UC-06 có thông điệp giữa planner và từng reviewer, verdict và vòng. Trace UC-04 có checkpoint trước/sau, pending decision và resume. Với mọi model provider, lấy usage metadata provider trả về; response không có usage phải ghi `token_source=unavailable`, không tự ước lượng bằng số ký tự. Không ghi toàn bộ prompt hoặc knowledge text nếu chứa dữ liệu cá nhân; cần cấu hình lọc theo loại event.

Trace được lưu trong Supabase Postgres 14 ngày theo D-08, sau đó `pg_cron` xóa cứng. Mỗi event model phải có `model_config_version`; event compaction thêm `tokens_before`, `tokens_after`, `summary_ref`, `state_version`, `token_source` (`provider` hoặc `estimated`) và `data_status` (`summary_stored` hoặc `summary_from_checkpoint`). Số token trước khi gọi model chỉ dùng để quyết định compaction nên được phép ước lượng khi provider không có bộ đếm, và luôn mang nhãn `estimated`; usage sau khi gọi model vẫn theo quy tắc trên, không ước lượng. Event weather/routing ghi `destination_id`, `source`, `cache_at?`, `fallback_used` và `data_status`; không ghi API key hoặc tọa độ chính xác.

## Che dữ liệu và quyền xem

Tọa độ người dùng được che hoặc làm thô tới tên thành phố trước khi ghi; không log request body nguyên dạng nếu có vị trí, dị ứng, số điện thoại hay approval ID. Trace có thể ghi POI công khai. `user_id` có thể băm/pseudonymize trong báo cáo dùng chung; chỉ thành viên có quyền mới tra mapping. Tài khoản user A không xem trace của B. Theo bổ sung PS3.1.6 đã duyệt, admin/operator có thể yêu cầu `technical=true` trên summary API và phải được audit trước response; vẫn lọc destination/expiry/trip active và không có raw payload. Thời gian lưu trace theo [D-08](../product/decisions.md).

## Định dạng và tra cứu

Supabase Postgres là trace store đã chốt; FastAPI ghi `trace_events` theo schema version và tra theo `run_id`/`trip_id`/`user_id`/`destination_id`. Có thể export JSONL từ server cho eval, một event/line, nhưng không đưa JSONL raw cho UI. Xuất một trace thành công cho mỗi UC ở cả hai địa điểm và liên kết `case_id` eval tới `run_id`. UI chỉ hiển thị bản tóm tắt an toàn, không phát tán payload raw.

Dashboard quản trị giữ các tab UC hiện có. API `/api/admin/traces` phân loại từ cột `feature`: `trip_profile` → UC-01, `itinerary` → UC-02, `narration` → UC-03, `incident` → UC-04, `memory` → UC-07; các feature ứng dụng khác và `unknown` vào Khác. UC-06 là phần reviewer của `itinerary`, nên chỉ event review trong feature này được gắn thêm UC-06. Việc lọc theo UC trả toàn bộ event của run để giữ ngữ cảnh, nhưng chỉ đánh dấu event thực sự thuộc UC đang chọn. Không suy UC từ tên node, loại event hoặc payload khi feature là `unknown` hay thuộc feature khác.

## Kiểm tra trace

### Bằng chứng có điều kiện theo nhánh

| Luồng thực sự chạy | Event cần chứng minh |
| --- | --- |
| UC-01 intake | node/route, model khi thực sự gọi; skill/tool nếu nhánh có gọi; schema/tool failure có mã lỗi |
| UC-02 planning | skill, tool facts, draft/version, validator; violation và revision khi có lỗi; tối đa 4 vòng |
| UC-03 narration | retrieval; generation/citation check khi có bằng chứng; empty/foreign evidence không tạo model call giả |
| UC-04 checkpoint/resume | checkpoint/version và resume, giữ pending decision; không coi incident unavailable là workflow thành công |
| UC-06 review | từng reviewer, round/verdict, finding/rule; timeout ghi lỗi, không giả approve; tối đa 2 vòng |
| UC-07 memory | read/write/denied theo consent thực, owner/destination/expiry; không export nội dung memory |
| Mock booking | confirm/cancel có approval_decision đúng action; thiếu/quá hạn approval bị chặn, không token thô |

`ExecutionEvidence` đối chiếu yêu cầu độc lập với sink, correlation/destination và mã lỗi; thiếu một event thiết yếu làm bằng chứng incomplete và eval fail. Case mock/tool-only ghi evidence N/A, không giả trace workflow. Unsupported destination là null/N/A tường minh. Runner dùng cùng run_id với workflow và trả exit code khác 0 khi fail; gold chỉ được runner đọc sau execution. Các giới hạn của runner và workflow còn deferred phải ghi cùng kết quả.

Bộ điều phối planning-review ghi `validator_run` cho validate và `workflow_step` cho review/revise/finish, kèm round và duration. Revise thành công gắn round mới; lỗi giữ mã an toàn, cancellation không bị nuốt và không ghi exception text. Kiểm chứng hai vòng phải có ba reviewer mỗi vòng và các bước validate→revise→validate→finish; xóa từng bước bắt buộc làm evidence incomplete. Memory confirmed-write và lần đọc ở chuyến mới dùng run/trip riêng, cùng owner/destination; không xuất proposal/session ID hoặc nội dung memory.

Checker còn từ chối tool event thiếu permission/arguments/result summary và model event thiếu config/attempt/retry/usage/cost availability. Usage sau call không được mang nhãn estimated; cached input không vượt tổng input, retry_count phải bằng attempt−1. UC-01 fixture đi qua LangChainTripProfileGenerator và instrumentation thật với provider boundary có kịch bản; usage không có từ provider giữ unavailable, không gán số token fixture làm số đo.

Tên rule từ model phải thuộc allowlist mã nghiệp vụ trong trace payload filter; tên lạ bị bỏ cả khi ghi và khi chiếu trace cũ sang summary. Reference không phải mã rule đã duyệt hoặc slot dạng `slot-<1–6 chữ số>` được thay bằng `ref:` và 24 ký tự đầu SHA-256, giữ liên kết ổn định mà không lưu văn bản gốc. Đây là pseudonymization, không phải cam kết ẩn danh; JSONL dùng chung vẫn bỏ toàn bộ các field này. Không dùng reference che làm approval capability.

Price card tại `data/model-price-cards.json` là snapshot nguồn công khai `https://openrouter.ai/api/v1/models`, có ngày kiểm chứng và version; chỉ áp dụng cho concrete model khớp chính xác và đủ provider usage/cache count. Chi phí thực provider có ưu tiên; estimate tách input không cache/cache/output. Thiếu giá/usage hoặc router chưa resolve giữ null/unavailable; không dùng price card khác model hoặc suy free từ thiếu số liệu. Snapshot cần kiểm chứng lại khi thay model hoặc làm một bản đánh giá mới.

Summary API trả tối đa 500 event gần nhất, sắp lại theo thời gian tăng dần, báo truncated nếu còn event trước đó. Tổng phí null/incomplete khi thiếu cost của attempt hoặc bị cắt; không cộng số đã biết rồi trình bày như tổng đầy đủ. Metadata cũ thiếu/không hợp lệ được bỏ từng field, giữ trạng thái unknown.

Eval xác nhận mọi case có `run_id` và `destination_id`, các tool lỗi có mã lỗi, mọi confirm/cancel có event approval, các vòng lặp không vượt giới hạn, không có dữ liệu chéo địa điểm và không có tọa độ chính xác trong file xuất. Nếu trace thiếu bước thiết yếu, case không được xem là có đủ bằng chứng dù UI trông đúng.

Với trace cũ, cả API summary và API phân trang chỉ hiển thị node/tool trong allowlist và run_id đúng UUID; nhãn khác được che thành unknown/null. Timeline phân trang vẫn hiển thị khi request tổng chi phí phụ thất bại. duration_ms của event bao gồm bước lọc payload trước khi ghi.
