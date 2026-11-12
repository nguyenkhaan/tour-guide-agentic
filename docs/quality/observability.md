# Trace, audit và khả năng giải thích

## Mục tiêu

Mỗi lần chạy có `run_id`, mỗi chuyến có `trip_id` và `destination_id`. Nhóm có thể mở trace để thấy agent đã dùng dữ kiện nào, chọn nhánh nào, bị validator/reviewer chặn ở đâu, người dùng đã xác nhận điều gì và một case eval vì sao pass/fail.

## Event tối thiểu

| Trường | Ý nghĩa |
| --- | --- |
| `run_id`, `trip_id`, `event_id`, `parent_event_id?` | Ghép các bước và tra cứu |
| `destination_id` | Xác định manifest và kiểm dữ liệu không đi chéo địa điểm |
| `timestamp`, `duration_ms`, `node`, `event_type` | Thứ tự, thời gian, bước workflow |
| `tool_name?`, `arguments_redacted?`, `result_summary?`, `status` | Tool call, lỗi, retry và fallback |
| `skill_name?`, `skill_version?` | Skill được gọi |
| `provider?`, `model?`, `operation?`, `input_tokens?`, `cached_input_tokens?`, `output_tokens?`, `token_source?`, `api_cost_usd?`, `billing_tier?`, `price_card_version?` | Đo usage/chi phí theo từng API call |
| `decision?`, `rule?`, `violation_refs?` | Route, validator, reviewer, guardrail |
| `approval_ref?`, `action?` | Quyết định booking; chỉ lưu tham chiếu, không lưu token approval thô |
| `state_version?`, `checkpoint_ref?` | Resume và chống lặp |

Trace UC-02 phải đủ mỗi vòng: tool đã gọi → lịch trình/phiên bản → violation → sửa. Trace UC-06 có thông điệp giữa planner và từng reviewer, verdict và vòng. Trace UC-04 có checkpoint trước/sau, pending decision và resume. Với mọi model provider, lấy usage metadata provider trả về; response không có usage phải ghi `token_source=unavailable`, không tự ước lượng bằng số ký tự. Không ghi toàn bộ prompt hoặc knowledge text nếu chứa dữ liệu cá nhân; cần cấu hình lọc theo loại event.

Trace được lưu trong Supabase Postgres 14 ngày theo D-08, sau đó `pg_cron` xóa cứng. Mỗi event model phải có `model_config_version`; event compaction thêm `tokens_before`, `tokens_after`, `summary_ref`, `state_version`, `token_source` (`provider` hoặc `estimated`) và `data_status` (`summary_stored` hoặc `summary_from_checkpoint`). Số token trước khi gọi model chỉ dùng để quyết định compaction nên được phép ước lượng khi provider không có bộ đếm, và luôn mang nhãn `estimated`; usage sau khi gọi model vẫn theo quy tắc trên, không ước lượng. Event weather/routing ghi `destination_id`, `source`, `cache_at?`, `fallback_used` và `data_status`; không ghi API key hoặc tọa độ chính xác.

## Che dữ liệu và quyền xem

Tọa độ người dùng được che hoặc làm thô tới tên thành phố trước khi ghi; không log request body nguyên dạng nếu có vị trí, dị ứng, số điện thoại hay approval ID. Trace có thể ghi POI công khai. `user_id` có thể băm/pseudonymize trong báo cáo dùng chung; chỉ thành viên có quyền mới tra mapping. Tài khoản A không xem trace của B. Thời gian lưu trace theo [D-08](../product/decisions.md).

## Định dạng và tra cứu

Supabase Postgres là trace store đã chốt; FastAPI ghi `trace_events` theo schema version và tra theo `run_id`/`trip_id`/`user_id`/`destination_id`. Có thể export JSONL từ server cho eval, một event/line, nhưng không đưa JSONL raw cho UI. Xuất một trace thành công cho mỗi UC ở cả hai địa điểm và liên kết `case_id` eval tới `run_id`. UI chỉ hiển thị bản tóm tắt an toàn, không phát tán payload raw.

## Kiểm tra trace

Eval xác nhận mọi case có `run_id` và `destination_id`, các tool lỗi có mã lỗi, mọi confirm/cancel có event approval, các vòng lặp không vượt giới hạn, không có dữ liệu chéo địa điểm và không có tọa độ chính xác trong file xuất. Nếu trace thiếu bước thiết yếu, case không được xem là có đủ bằng chứng dù UI trông đúng.

