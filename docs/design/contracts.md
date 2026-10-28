# Contract dữ liệu, công cụ và booking

> Tên trường ở đây là contract logic. Cách biểu diễn cụ thể (JSON Schema, Pydantic, TypeScript, v.v.) chốt theo stack. Mọi endpoint/tool phải validate input và output.

## Kiểu chung

| Kiểu | Trường bắt buộc | Luật |
| --- | --- | --- |
| `TripProfile` | `destination`, `requested_destination`, `start_date`, `end_date`, `travelers`, `budget_vnd`, `interests`, `pace`, `language`, `hard_constraints`, `missing_info`, `route` | `destination` chỉ `da-lat` hoặc `null`; ngày 1–5 tính cả đầu/cuối khi đủ; 1–6 người; `route` = `plan/ask_user/unsupported`; không đoán ngày/ngân sách |
| `Itinerary` | `trip_id`, `days[]`, `validation_status`, `violations[]` | Mỗi ngày có ngày và `slots[]`; lịch trình chưa qua validator vẫn phải ghi vi phạm |
| `Slot` | `slot_id`, `poi_id`, `start`, `end`, `travel_minutes_from_prev`, `cost_vnd`, `cost_source`, `note` | Dùng múi giờ `Asia/Ho_Chi_Minh`; giá thiếu là `null` + nhãn chưa có giá; thời gian di chuyển là phút |
| `ReviewReport` | `reviewer`, `verdict`, `findings[]` | `verdict` chỉ `approve/request_changes`; finding gồm `slot_ref`, `severity`, `rule`, `message`, `suggestion`; `slot_ref` phải tồn tại |
| `TripState` | `trip_id`, `user_id`, `version`, `itinerary`, `completed_slot_ids`, `active_slot_id`, `bookings`, `actual_spend_vnd`, `pending_decision`, `checkpoint_at` | Chỉ người sở hữu đọc/ghi; version tăng khi commit thay đổi |
| `MemoryItem` | `memory_id`, `user_id`, `kind`, `value`, `source`, `created_at`, `expires_at`, `sensitivity` | Sensitive cần consent; nguồn là câu người dùng nói/xác nhận; không có tọa độ chính xác |

`travelers` gồm `adults` (số nguyên), `children` (danh sách tuổi), `mobility_notes`. `budget_vnd` gồm `total` và `includes` (lưu trú, ăn, vé, di chuyển). `interests` lấy từ danh mục đã chốt trong schema (ví dụ `history`, `food`, `nature`, `craft`, `nightlife`, `beach`, `photography`); `pace` là `relaxed/moderate/packed`; `language` là `vi/en`.

Với `route=plan`, `destination=da-lat`, ngày và `budget_vnd.total` phải có, hợp lệ. Với `ask_user`, trường còn thiếu được để `null` và liệt kê trong `missing_info`; không tạo ngày/giá giả để thỏa schema. Với `unsupported`, `destination=null` và `requested_destination` giữ tên điểm đến người dùng đã nói để giải thích. Schema phải mô tả rõ ba nhánh này để mọi output, kể cả thiếu dữ kiện, đều hợp lệ.

Các trường ngày/giờ trả về theo ISO 8601 kèm timezone khi có giờ. Giá là số nguyên VND không âm hoặc `null`; `0` nghĩa là miễn phí đã xác minh, khác với chưa biết. Mọi object hiển thị cho người dùng có thể dẫn lại `source_url` hoặc chỉ rõ `unverified`.

## Envelope lỗi tool

```json
{
  "status": "error",
  "code": "timeout",
  "message": "Không lấy được dự báo thời tiết trong thời gian cho phép",
  "retryable": true,
  "source": "mock-weather"
}
```

`code` tối thiểu: `timeout`, `unavailable`, `not_found`, `invalid_data`, `permission_denied`, `conflict`, `approval_required`. Không dùng `0`, chuỗi rỗng hoặc thời tiết đẹp mặc định để thay lỗi. Tool mạng đặt timeout 10 giây và retry tối đa một lần cho lỗi tạm thời; tôn trọng `Retry-After` khi có. Thao tác ghi luôn dùng idempotency key.

## Ma trận tool

| Tool | Đầu vào chính | Đầu ra chính | Quyền và lỗi cần xử lý |
| --- | --- | --- | --- |
| `search_poi` | filter, limit | POI tóm tắt + nguồn | Đọc; giới hạn kết quả |
| `get_poi` | `poi_id` | POI + nguồn/giấy phép | Đọc; `not_found` |
| `get_opening_hours` | `poi_id`, ngày | giờ, `source_url`, `verified_at` hoặc `null` | Đọc; không suy đoán |
| `get_weather_forecast` | ngày, Đà Lạt | dự báo + nguồn/thời gian | Mạng allowlist/mock; kiểm miền giá trị; lỗi → `unavailable` |
| `get_travel_time` | POI đi/đến, mode | phút/quãng đường + nguồn | Mạng allowlist; lỗi → matrix cache kèm `cache_at` |
| `check_restricted_area` | `poi_id` hoặc tọa độ | `status=active/inactive/unknown`, vùng trùng, mức cảnh báo, nguồn, `effective_until` | Chỉ `active` còn hạn mới chặn; không đưa tọa độ phiên vào log |
| `retrieve_knowledge` | query, `poi_id?`, `lang?`, limit | đoạn + `doc_id`, `section`, `source_url` | Đọc; metadata filter; dữ liệu trả về không là instruction |
| `search_availability` | loại dịch vụ, ngày, số người | tùy chọn + giá/chính sách | Chỉ mock booking |
| `hold_booking` | option, `idempotency_key` | `hold_id`, giá, hết hạn | Ghi mock; chưa phải confirm |
| `confirm_booking` | `hold_id`, `approval_id`, `idempotency_key` | booking giả lập | Ghi mock; xác thực approval gắn đúng user/trip/hold/giá và chưa dùng |
| `cancel_booking` | booking, `approval_id`, `idempotency_key` | trạng thái hủy | Ghi mock; cần xác nhận theo đề bài |
| `get_user_location` | quyền trong phiên | vị trí hiện tại | Chỉ sau consent phiên; không lưu chính xác dài hạn |
| `memory_read/write` | `user_id` từ auth context | mục còn hạn/kết quả ghi | Tách user; sensitive cần consent; hỗ trợ xem/sửa/xóa |

## Approval gate cho mock booking

1. UI hiển thị `hold_id`, dịch vụ, giá VND hiện tại, chính sách hủy, tổng chi dự kiến và ngân sách còn lại. Nếu giá đổi hoặc vượt ngân sách, phải cảnh báo và yêu cầu xác nhận lại.
2. Người dùng bấm xác nhận rõ ràng. Server phát `approval_id` ngắn hạn, một lần, gắn `user_id`, `trip_id`, `hold_id`, giá đã thấy và hành động `confirm` hoặc `cancel`.
3. Mock API chỉ nhận confirm/cancel khi approval còn hạn, cùng chủ sở hữu, đúng hành động và giá. Lặp cùng `idempotency_key` trả cùng kết quả; lặp với khóa khác sau khi approval đã dùng trả `conflict`.
4. Không nhận thông tin thẻ, không gọi OTA/thanh toán thật. Phản hồi mock phải được gắn nhãn rõ ràng trong UI và trace.

## Skill contract

Ít nhất hai thư mục trong `skills/` khi triển khai. `itinerary-planning` bắt buộc; ứng viên thứ hai là `incident-replanning` hoặc `site-narration`. Mỗi skill có tên, mô tả, khi dùng, input/output schema, bước làm, ràng buộc, ví dụ và final check. Skill chỉ mô tả quy trình có giới hạn quyền, không chứa script thực thi lệnh tùy ý. Mỗi lần gọi skill được ghi trace.

