# Contract dữ liệu, công cụ và booking

> Các kiểu trong file này được triển khai bằng Pydantic request/response DTO và sinh thành OpenAPI/TypeScript type. Chúng không phải database model. SQLAlchemy model chỉ dùng cho dữ liệu cần lưu; endpoint không trả database model trực tiếp.

## Contract API nền

### Trạng thái UC-06 và xác nhận itinerary

`ItineraryResponse` trả thêm `review_round`, `review_complete`, `requires_user_attention`, `has_high_findings`. Đủ reports không đồng nghĩa lịch an toàn. Chưa chạy review thì `review_complete=false`, `requires_user_attention=true`.

`ConfirmItineraryRequest` gồm `expected_version` và `acknowledge_high_findings` (boolean strict, mặc định false). Nếu còn finding high, thiếu acknowledgement trả 409 bằng error envelope chuẩn. Acknowledgement chỉ áp dụng cho state/version hiện tại, không xóa findings hoặc biến verdict thành approve; sai version vẫn trả 409. `confirmed/planned` diễn tả quyết định của người dùng, không phải nhãn chứng nhận an toàn. Chi tiết được quy định trong UC-06.

### Nguyên tắc bao phủ API application

Sáu UC là contract chấm/eval cho workflow agentic, không phải danh sách endpoint đầy đủ. Mọi chức năng đã được phê duyệt mà mobile hoặc operator sử dụng đều phải có FastAPI route, request/response DTO, auth/permission, error envelope, OpenAPI, generated TypeScript client và contract test. Không cho mobile gọi trực tiếp Supabase, LangGraph, model provider, Gemini Embedding, Qdrant hoặc tool; không dùng fixture/eval runner thay endpoint thật.

Danh mục endpoint, trạng thái hiện có/dự kiến, phase sở hữu và bằng chứng tương ứng nằm tại [ma trận API application](application-api-matrix.md); quyền/FK/retention của 18 bảng nằm tại [sổ cái schema](database.md#11-sổ-cái-18-bảng-và-phase-chịu-trách-nhiệm).

Các route deterministic như register/login/refresh/logout, profile/config CRUD, xem lịch sử, privacy/delete và audit/operation phù hợp đi thẳng từ router tới service. Các route cần agent/model gọi LangGraph qua workflow facade trong backend, rồi chuyển graph result thành response DTO; không trả raw graph state hoặc SQLAlchemy model ra HTTP.

Auth P1.3 dùng `POST /api/auth/register`, `/login`, `/refresh`, `/logout` và `GET /api/auth/session`. Auth là JWT stateless (D-18): register/login trả `access_token` (HS256, 15 phút, ký bằng `ACCESS_SECRET`, claim `sub`, `role`, `jti`, `type=access`, `iat`, `exp`) và `refresh_token` (HS256, 7 ngày, ký bằng `REFRESH_SECRET`, claim `sub`, `jti`, `type=refresh`, `iat`, `exp`). Không lưu session/refresh token phía server; chỉ hash scrypt của mật khẩu nằm trong PostgreSQL. `/refresh` xác thực refresh JWT, đọc user hiện tại (từ chối user không tồn tại hoặc không `active`) và chỉ trả `AccessTokenResponse` (`access_token`, `token_type`, `expires_at`) với role hiện tại; refresh token không được cấp lại, client giữ refresh token cũ tới khi hết hạn rồi đăng nhập lại. Logout yêu cầu Bearer access JWT và refresh JWT của chính user; client tự hủy token (thu hồi phía server cần denylist theo `jti`, chưa có trong schema). Mỗi route cần đăng nhập dùng dependency `auth_middleware` (`src/middlewares/auth_middleware.py`) — chỉ kiểm chữ ký/claim, không truy vấn database; route admin/operator/moderation dùng `role_middleware(UserRole.ADMIN, UserRole.OPERATOR, …)` và cho qua khi claim `role` thuộc ít nhất một role được phép, ngược lại `403`. Đổi role/khóa tài khoản có hiệu lực khi access token hết hạn (≤ 15 phút) vì refresh luôn đọc lại user. `ACCESS_SECRET` và `REFRESH_SECRET` (khác nhau, ≥ 32 byte) phải được cấu hình phía backend, thiếu thì trả `503`.

Login dùng advisory transaction lock và audit log để giới hạn 5 lần thất bại trong 15 phút cho mỗi email; lần bị chặn trả `429` theo error envelope D-17. Audit chỉ giữ fingerprint HMAC bằng `ACCESS_SECRET`, user ID nếu đã xác định và trạng thái `allowed`/`denied`; không giữ email, password hoặc token thô.

Mọi endpoint ứng dụng dùng prefix `/api`. Các DTO của từng UC được định nghĩa và khóa trong phase triển khai endpoint tương ứng; P1.1 chỉ khóa các contract nền dưới đây.

| Method và đường dẫn | Response | Quy tắc |
| --- | --- | --- |
| `GET /api/health/liveness` | `LivenessResponse { status: "ok", message: "Cloudian 💙 Cloud" }` | Không cần auth; chỉ chứng minh process API đang sống, không trả secret hoặc chi tiết kết nối dịch vụ ngoài |
| `GET /api/destinations` | `DestinationCatalogResponse { items: DestinationSummary[] }` | Chỉ trả manifest đang bật; mỗi item có `destination_id`, `name_vi`, `name_en`, `timezone`, `data_version` |

`DestinationManifest` tối thiểu gồm `destination_id`, `name_vi`, `name_en`, `enabled`, `timezone`, `bounds`, `schema_version`, `data_version`, `poi_path`, `restrictions_path`, `sources_path`, `corpus_path` và `travel_matrix_path`. `destination_id` dùng slug ổn định; lần đầu chỉ có `da-lat` và `nha-trang`. Workflow, tool, cache và API luôn nhận ID từ registry, không hard-code tên thành phố.

Registry P1 kiểm tra mọi đường dẫn manifest nằm trong `data/`. Khi nạp manifest đang bật, registry yêu cầu `poi_path`, `restrictions_path` và `sources_path` trỏ tới file hiện có, còn `corpus_path` trỏ tới thư mục hiện có. Catalog trả `503` theo envelope lỗi chung nếu bước nạp thất bại. `travel_matrix_path` được kiểm tra phạm vi đường dẫn ở P1, còn file ma trận thuộc P2.1.

## Envelope lỗi HTTP và trạng thái UI

Mọi lỗi HTTP trả cùng một cấu trúc:

```json
{
  "path": "/api/example",
  "timestamp": "2026-10-28T10:00:00Z",
  "detail": "Mô tả lỗi an toàn cho client"
}
```

`path` là đường dẫn request, `timestamp` là `datetime` ISO 8601 và `detail` không chứa secret hoặc dữ liệu nhạy cảm. Auth error `401`, validation error `422`, conflict `409` và dependency unavailable `503` đều dùng envelope này.

| HTTP/kết quả | Trạng thái UI |
| --- | --- |
| Đang chờ response | `loading` |
| Response thành công có dữ liệu | `success` |
| Response thành công nhưng danh sách/kết quả rỗng | `empty` |
| `422` | `validation_error` |
| `401` | `unauthorized` |
| `409` | `conflict` |
| `503`, timeout hoặc không kết nối được API | `unavailable` |

## DTO dùng chung

| Kiểu | Trường bắt buộc | Luật |
| --- | --- | --- |
| `TripProfile` | `destination_id`, `requested_destination`, `start_date`, `end_date`, `travelers`, `budget_vnd`, `interests`, `pace`, `language`, `hard_constraints`, `missing_info`, `route` | `destination_id` phải đang bật trong registry hoặc `null`; ngày 1–5 tính cả đầu/cuối khi đủ; 1–6 người; `route` = `plan/ask_user/unsupported`; không đoán ngày/ngân sách |
| `Itinerary` | `trip_id`, `destination_id`, `days[]`, `validation_status`, `violations[]` | Mỗi ngày có ngày và `slots[]`; mọi POI phải thuộc cùng địa điểm; lịch trình chưa qua validator vẫn phải ghi vi phạm |
| `Slot` | `slot_id`, `poi_id`, `start`, `end`, `travel_minutes_from_prev`, `cost_vnd`, `cost_source`, `note` | Dùng múi giờ `Asia/Ho_Chi_Minh`; giá thiếu là `null` + nhãn chưa có giá; thời gian di chuyển là phút |
| `ReviewReport` | `reviewer`, `verdict`, `findings[]` | `verdict` chỉ `approve/request_changes`; finding gồm `slot_ref`, `severity`, `rule`, `message`, `suggestion`; `slot_ref` phải tồn tại |
| `TripState` | `trip_id`, `destination_id?`, `version`, `profile`, `itinerary`, `review_reports`, `completed_slot_ids`, `active_slot_id`, `bookings`, `booking_holds`, `booking_operations`, `booking_approvals`, `actual_spend_vnd`, `pending_decision`, `checkpoint_at`, `compaction_summary?` | Owner lấy từ JWT, không nhận/trả `user_id`; `destination_id` có thể `null` khi `draft` (`ask_user`/`unsupported`) và không đổi sau khi chốt; version tăng khi commit thay đổi |
| `MemoryItem` | `memory_id`, `scope`, `destination_id?`, `kind`, `value`, `source`, `created_at`, `expires_at`, `sensitivity` | Owner lấy từ JWT, không nhận/trả `user_id`; `scope=destination` bắt buộc có địa điểm; sensitive cần consent; không có tọa độ chính xác |

Mỗi kiểu trong bảng là một payload DTO, không phải domain model. Tên class thể hiện hướng dữ liệu, ví dụ `CreateTripRequest`, `TripProfileResponse`, `ItineraryResponse`, `MemoryItemResponse`; structured output nội bộ cũng dùng Pydantic DTO. Request/response không có `user_id`: FastAPI lấy owner từ JWT rồi chỉ gắn vào database model khi truy vấn hoặc lưu dữ liệu.

## Lodging contract

`TripProfileInput.lodging` and `TripProfile.lodging` optionally carry `LodgingPreference(mode, accommodation_poi_id, drop_off_or_checkin_before_sightseeing)`.
Modes are `none`, `auto`, and `selected`; `selected` requires an accommodation POI belonging to the current destination catalog.
Missing lodging defaults to `auto` for multi-day deterministic planning and `none` for one-day trips.
Async creation first persists one catalog-backed `accommodation` clarification for multi-day profiles with no lodging selection and returns `needs_clarification` with the new `trip_version`.
Clarification answers are resolved without a model call, preserve `route=plan`, and reject stale or unknown values with HTTP 409.

`SlotDTO.slot_role`, manual `add_slot`/`update_slot.slot_role`, candidate validation stops, and `PlannerDraftStop.role` share `activity`, `meal`, `lodging_checkin`, `lodging_luggage_dropoff`, `lodging_departure`, `lodging_return`, and `lodging_checkout`.
Lodging logistics do not count toward activity-hour pace limits.
The validator enforces one accommodation, arrival before sightseeing when enabled, overnight returns, later-day departures, final check-out, and no return after check-out.
Missing verified hours and luggage storage remain explicit warnings; unavailable routing remains `null` with `travel_status=unverified`.

Replan requests optionally carry `lodging_mode`, `accommodation_poi_id`, and `drop_off_or_checkin_before_sightseeing`.
The server locks the existing accommodation unless explicitly overridden and persists approved changes with the itinerary through OCC.
Invalid catalog selections fail with HTTP 422 before model calls; conflicts with completed slots or untouched days fail with HTTP 409 without mutating saved state.

## Database model và session


| Database model | Bảng | Phần dữ liệu lưu |
| --- | --- | --- |
| `TripStateModel` | `trip_states` | owner, `destination_id?`, `requested_destination?`, status, version, `state_json`, thời điểm và expiry |
| `MemoryItemModel` | `memory_items` | owner, scope, `destination_id?`, `kind`, `value`, `source`, consent/sensitivity và expiry |
| `TraceEventModel` | `trace_events` | `run_id`, `trip_id?`, owner, `destination_id?`, `node`, `event_type`, `payload` đã che dữ liệu và expiry |
| `ApprovalRecordModel` | `approval_records` | owner, `trip_id`, `destination_id`, `action`, `hold_id?`, `booking_id?`, `displayed_price_vnd`, expiry, `used_at` và `idempotency_key` |

`db.py` tạo async engine, session factory và dependency `get_db()`. Mỗi request nhận một `AsyncSession`; endpoint truyền session vào service/workflow để đọc/ghi trực tiếp. Không dùng `AsyncSession` global và không để transaction kéo dài qua lúc chờ người dùng. Test integration override `get_db()` bằng session/database cô lập.

UC-01 dùng `POST /api/trips` với `CreateTripProfileRequest` (gồm `profile_input` có cấu trúc từ wizard và/hoặc `request_text` tự do; ít nhất một, trường cấu trúc thắng chữ, server tính `route`/`missing_info` — D-21) và `PATCH /api/trips/{trip_id}/profile` với `UpdateTripProfileRequest`. Cả hai yêu cầu JWT và trả `TripProfileResponse` gồm `run_id`, `trip_id`, `destination_id`, `status`, `version`, `profile` và tối đa ba câu hỏi bổ sung. `status` là `ready_for_plan`, `clarifying` hoặc `unsupported` tương ứng với `profile.route`; bản ghi `trip_states` vẫn ở `draft` cho tới bước lập lịch UC-02. Request update phải gửi lại `destination_id` (kể cả `null` khi draft) và `expected_version` từ response trước; version cũ nhận `409`, trip không thuộc JWT `sub` hoặc khác điểm đến nhận `404`. Input sai nhận `422`, model tạm không sẵn sàng nhận `503`, cùng error envelope chuẩn.

UC-01 còn cung cấp **API gợi ý địa điểm tùy chọn** `POST /api/trips/{trip_id}/suggestions`, JWT bắt buộc; body `CreateTripSuggestionsRequest { expected_version: integer >= 1 }` (không nhận owner/destination/POI từ client). Response `TripSuggestionsResponse` gồm `trip_id`, `run_id`, `profile_version`, `destination_id?`, `status`, `message`, `items` (tối đa ba `TripSuggestion { poi_id, name, reason, source_url? }`). `status` là `available`, `none`, `needs_clarification`, `unsupported` hoặc `temporarily_unavailable`; chỉ `available` có items. Backend đọc trip còn hạn theo JWT `sub`, kiểm version trước và sau model call, lọc POI cùng destination theo metadata và danh mục nguồn đã duyệt, chỉ cho LangGraph chọn ID từ danh sách hợp lệ và viết lý do ngắn (tối đa 240 ký tự); tên và URL nguồn lấy lại từ dữ liệu đã xác minh. Không có POI hợp lệ trả `none`, profile cần hỏi tiếp trả `needs_clarification`, ngoài phạm vi trả `unsupported`, destination bị tắt trả `temporarily_unavailable`; các nhánh này không gọi model. Model lỗi/đầu ra không hợp lệ sau tối đa hai lần sửa trả `503`, không trả POI suy đoán. `401` cho JWT lỗi, `404` cho trip không thuộc user/đã xóa/hết hạn, `409` cho version thay đổi, `422` cho input sai; tất cả dùng envelope D-17. Mỗi lần gọi sinh `run_id` và trace đã che dữ liệu; không sửa `trip_states`, không tăng version, không thay DB schema. Client mobile có phương thức `createTripSuggestions` với timeout agent và hỗ trợ hủy request. Theo cập nhật D-21 ngày 13/11/2026, TRIP-03 hiển thị câu hỏi intake khi còn thiếu thông tin, rồi gọi API gợi ý khi profile sẵn sàng. Thẻ POI hiển thị tên, lý do, nguồn; lựa chọn chỉ là mong muốn tùy chọn gửi qua PATCH, chưa phải lịch trình.

UC-02 dùng `POST /api/trips/{trip_id}/itinerary` với `CreateItineraryRequest{expected_version}` → `ItineraryResponse{trip_id, run_id, destination_id, version, status=planned, validation_status, planner_rounds, weather_status, itinerary, validation}`. Chỉ chạy khi profile `route=plan`; version cũ hoặc profile chưa sẵn sàng nhận `409`, planner không tạo được bản nháp hợp schema nhận `422`, model/provider lỗi nhận `503`. Client đóng request (nút "Hủy" trên mobile) thì server huỷ planner ngay, không lưu itinerary/không tăng version, chỉ giữ trace phần đã chạy; log ghi `499`. Slot có `travel_status`/`travel_mode`; chặng chưa xác minh để `travel_minutes_from_prev=null` và validator ghi `travel_time_unverified`. Giá/giờ luôn lấy từ dữ liệu POI (D-21).

Feature 3 và PS2.1.4 mở rộng vòng đời itinerary bằng `PATCH /api/trips/{trip_id}/itinerary` với union `NoteItineraryRequest | ReplacePoiItineraryRequest | RescheduleItineraryRequest | AddSlotItineraryRequest | RemoveSlotItineraryRequest` → `PatchItineraryResponse{candidate, validation, applied, version}`. Ghi chú chỉ cập nhật note và không gọi planner/reviewer; thêm, xóa, đổi POI hoặc đổi giờ dựng candidate, tính lại leg di chuyển và giá vé nhóm, chạy `ItineraryValidator` trước CAS, rồi chỉ lưu khi không `invalid`. Candidate lỗi trả findings mà không đổi itinerary/version; slot đã hoàn tất, POI khác destination, pending decision hoặc version cũ nhận `409`/`404` theo policy. `POST /api/trips/{trip_id}/completed-slots` nhận `UpdateCompletedSlotsRequest{expected_version, slot_id, completed}` → `CompletedSlotsResponse{trip_id, version, completed_slot_ids}` để khóa/mở khóa slot đã hoàn tất theo OCC và chặn sửa/xóa slot đã khóa (`409`). `POST /api/trips/{trip_id}/itinerary/replan` nhận `ReplanItineraryRequest{expected_version, preferences?, instruction?, target_days?, must_include_poi_ids?, must_exclude_poi_ids?}`; các tập `must_include_poi_ids` và `must_exclude_poi_ids` phải rời nhau và thuộc đúng `destination_id` (`422` trước khi gọi model). Khi `target_days` được chỉ định, ngày ngoài `target_days` và các `completed_slot_ids` được giữ nguyên, và bản replan luôn lưu ở trạng thái `draft`; `409` vẫn chặn replan không có `target_days` khi trip đã có `completed_slot_ids`.

`AgentToolRegistry` cấp thêm ba read tool server-scoped khi có session DB: `get_user_preferences` (qua `MemoryReader` lọc owner, hạn dùng, scope `global`/`destination`, và `consent_at` với mục `sensitive`), `get_trip_context` (trả snapshot `TripProfile`, `itinerary`, `validation`, `itinerary_confirmation`, `completed_slot_ids` không chứa `user_id`), và `validate_itinerary_candidate` (kiểm tra bảo toàn `completed_slot_ids` và chạy `ItineraryValidator`). Mọi schema argument của tool agent không bao giờ nhận `user_id`, `destination_id`, hay `trip_id`. Skill `skills/itinerary-planning` được nâng lên `1.2.0` cùng skill `skills/itinerary-adjustment` (`1.0.0`) dùng tối đa 10 read tools đã allowlist.

Create và update bằng `request_text` hỗ trợ thêm `start_date`/`end_date` tùy chọn, định dạng ISO `YYYY-MM-DD`, để truyền trực tiếp ngày người dùng chọn trên form/calendar. Phải gửi cả hai hoặc bỏ cả hai; ngày hợp lệ từ 1–5 ngày tính cả đầu/cuối, nếu sai trả `422` trước khi gọi model. Backend ưu tiên cặp ngày đã validate này thay cho ngày model trích xuất, rồi vẫn kiểm mâu thuẫn với số ngày người dùng nói rõ. Không suy ra `stated_duration_days` khi người dùng chỉ nêu cặp ngày. Update bằng `profile` trực tiếp không gửi thêm cặp ngày ngoài profile. Khi trả lời bổ sung bằng lời tự nhiên, mobile không gửi lại ngày form cũ để tránh ghi đè ngày mới trong câu trả lời. Client cũ bỏ hai field này vẫn dùng extraction như trước. Không thay database: lưu vào các field ngày hiện có của profile/trip; không thêm key vào `state_json`.

Khi create dùng `profile_input` có cấu trúc, ngày trong đó cũng là dữ liệu người dùng nhập trực tiếp và được giữ qua intake. Nếu đồng thời gửi cặp ngày ở cấp request, các ngày đã có trong `profile_input` phải khớp; mâu thuẫn trả `422` trước khi gọi model. Cặp ngày cấp request có thể bổ sung ngày còn thiếu cho create chỉ có `profile_input` mà không gọi model.

`travelers` gồm `adults` (số nguyên), `children` (danh sách tuổi), `mobility_notes`. `budget_vnd` gồm `total` và `includes` (lưu trú, ăn, vé, di chuyển). `interests` lấy từ danh mục đã chốt trong schema (ví dụ `history`, `food`, `nature`, `craft`, `nightlife`, `beach`, `photography`); `pace` là `relaxed/moderate/packed`; `language` là `vi/en`.

Với `route=plan`, `destination_id` phải khớp một manifest đang bật trong registry; lần đầu gồm `da-lat` và `nha-trang`. Ngày và `budget_vnd.total` phải có, hợp lệ. Với `ask_user`, trường còn thiếu được để `null` và liệt kê trong `missing_info`; không tạo ngày/giá giả để thỏa schema. Với `unsupported`, `destination_id=null` và `requested_destination` giữ tên điểm đến người dùng đã nói để giải thích. Schema phải mô tả rõ ba nhánh này để mọi output, kể cả thiếu dữ kiện, đều hợp lệ.

Các trường ngày/giờ trả về theo ISO 8601 kèm timezone khi có giờ. Giá là số nguyên VND không âm hoặc `null`; `0` nghĩa là miễn phí đã xác minh, khác với chưa biết. Mọi object hiển thị cho người dùng có thể dẫn lại `source_url` hoặc chỉ rõ `unverified`.

Với API gợi ý UC-01, backend kiểm toàn bộ catalog và danh mục nguồn đã duyệt **trước khi giới hạn 20 ứng viên**. `hard_constraints` chỉ được áp dụng bằng quy tắc xác minh được với POI duy nhất (loại trừ chính xác theo tên/ID); mọi ràng buộc không nhận diện được hoặc nhập nhằng trả `needs_clarification` mà không gọi model. Dữ liệu gửi model chỉ gồm giá trị enum từ profile và metadata POI công khai, không gửi chuỗi ràng buộc thô/nhạy cảm. Khi phát hiện thay đổi version hoặc destination **sau model call**, API trả `409` nhưng vẫn commit trace đã redaction; nếu destination đã đổi, các event của lượt cũ được lưu với `trip_id=null`, giữ `user_id`, `run_id` và destination gốc. Trip không bị thay đổi.

## Envelope lỗi tool nội bộ

```json
{
  "status": "error",
  "code": "timeout",
  "message": "Không lấy được dự báo thời tiết trong thời gian cho phép",
  "retryable": true,
  "source": "mock-weather"
}
```

Envelope này dùng giữa workflow và tool, không thay thế envelope lỗi HTTP trả cho mobile. `code` tối thiểu: `timeout`, `unavailable`, `not_found`, `invalid_data`, `permission_denied`, `conflict`, `approval_required`. Không dùng `0`, chuỗi rỗng hoặc thời tiết đẹp mặc định để thay lỗi. Tool mạng đặt timeout 10 giây và retry tối đa một lần cho lỗi tạm thời; tôn trọng `Retry-After` khi có. Thao tác ghi luôn dùng idempotency key.

Booking tools chuyển lỗi HTTP từ service thành `ToolError`: `401/403` → `permission_denied`, `404` → `not_found`, `409` → `conflict`, `422` → `invalid_data`, lỗi HTTP khác → `unavailable`. Registry ghi trace lỗi với code/source; không đưa HTTP detail từ service vào thông báo tool hoặc trace.

## Ma trận tool

| Tool | Đầu vào chính | Đầu ra chính | Quyền và lỗi cần xử lý |
| --- | --- | --- | --- |
| `search_poi` | `destination_id`, filter, limit | POI tóm tắt + nguồn | Đọc; chỉ trả POI cùng địa điểm; giới hạn kết quả |
| `get_poi` | `destination_id`, `poi_id` | POI + nguồn/giấy phép | Đọc; ID phải thuộc địa điểm; `not_found` |
| `get_opening_hours` | `destination_id`, `poi_id`, ngày | giờ, `source_url`, `verified_at` hoặc `null` | Đọc; không suy đoán |
| `get_weather_forecast` | `destination_id`, ngày, tọa độ công khai từ manifest/POI | dự báo + nguồn/thời gian | Mạng allowlist/mock; kiểm miền giá trị; lỗi → `unavailable` |
| `get_travel_time` | `destination_id`, POI đi/đến, mode | phút/quãng đường + nguồn | Hai POI phải cùng địa điểm; lỗi → matrix cache kèm `cache_at` |
| `check_restricted_area` | `destination_id`, `poi_id` hoặc tọa độ | `status=active/inactive/unknown`, vùng trùng, mức cảnh báo, nguồn, `effective_until` | Chỉ đọc vùng cùng địa điểm; chỉ `active` còn hạn mới chặn |
| `retrieve_knowledge` | `destination_id`, query, `poi_id?`, `lang?`, limit | đoạn + `doc_id`, `section`, `source_url` | Bắt buộc lọc địa điểm; dữ liệu trả về không là instruction |
| `search_availability` | loại dịch vụ, ngày, số người | tùy chọn + giá/chính sách | Chỉ mock booking |
| `hold_booking` | option, `idempotency_key` | `hold_id`, giá, hết hạn | Ghi mock; chưa phải confirm |
| `confirm_booking` | `hold_id`, `approval_id`, `idempotency_key` | booking giả lập | Ghi mock; xác thực approval gắn đúng user/trip/hold/giá và chưa dùng |
| `cancel_booking` | booking, `approval_id`, `idempotency_key` | trạng thái hủy | Ghi mock; cần xác nhận theo đề bài |
| `get_user_location` | quyền trong phiên | vị trí hiện tại | Chỉ sau consent phiên; không lưu chính xác dài hạn |
| `memory_read/write` | `user_id` từ auth context | mục còn hạn/kết quả ghi | Tách user; sensitive cần consent; hỗ trợ xem/sửa/xóa |

## Approval gate cho mock booking

1. UI hiển thị `hold_id`, dịch vụ, giá VND hiện tại, chính sách hủy, tổng chi dự kiến (itinerary + booking confirmed + hold đang xét) và ngân sách còn lại. Nếu giá đổi, gọi `POST /api/trips/{trip_id}/booking/refresh-hold` với `hold_id` để lấy lại `HoldBookingResponse` có giá/chính sách/tổng mới; người dùng phải xem và duyệt lại. Nếu vượt ngân sách, hiển thị cảnh báo trước khi duyệt.
2. Người dùng bấm xác nhận rõ ràng. Khi `confirm`, request approval phải có `displayed_price_vnd` và `displayed_total_planned_cost_vnd` đúng với báo giá đã hiển thị. Server phát `approval_id` ngắn hạn, một lần, gắn `user_id`, `trip_id`, `destination_id`, `hold_id` (khi `confirm`) hoặc `booking_id` (khi `cancel`), giá và tổng chi đã thấy.
3. Mock API chỉ nhận confirm/cancel khi approval còn hạn, cùng chủ sở hữu, đúng hành động, giá và tổng chi hiện tại. Lặp cùng `idempotency_key` trả cùng kết quả đã lưu trong trip state sau restart hoặc qua worker khác; lặp với khóa khác sau khi approval đã dùng trả `conflict`.
4. Không nhận thông tin thẻ, không gọi OTA/thanh toán thật. Phản hồi mock phải được gắn nhãn rõ ràng trong UI và trace.

## Skill contract

Harness P1 là graph LangGraph `load_skill → prepare_facts → generate_result` tại `apps/backend/src/agentic/workflows/harness/`; phía server nhận context, session theo request và JWT subject đã xác thực. Tool gateway cấp sáu tool đọc `search_poi`, `get_poi`, `get_opening_hours`, `check_restricted_area`, `get_weather_forecast` và `get_travel_time`; schema model không chứa `destination_id`, server inject từ run context. Workflow gọi `AgentToolRegistry.invoke` để ghi trace source, fetched/cache time, fallback và lỗi qua `TraceRecorder`; trace không chứa payload thô. Catalog dùng registry manifest ở `src/services/destination_registry.py`; registry fixture ở `src/modules/mocks/fixture_destination_registry.py` chỉ dành cho mock/eval. `check_restricted_area` chỉ trả `active` cho POI nằm trong vùng circle/polygon có nguồn chính thức và hình học đã duyệt, thời hạn còn hiệu lực; các pin địa danh hiện có vẫn trả `unknown`. `get_travel_time` dùng `ORS_API_KEY` tại backend, cache theo destination và data version 7 ngày; matrix fallback chỉ nhận bản ghi từ ORS còn hạn, cùng destination và data version. Không có khóa hoặc cache hợp lệ thì trả `unavailable`. Contract `skills/itinerary-planning/contract.json` phiên bản 1.0.0 vẫn chỉ gọi `search_poi` và `get_weather_forecast` để lấy POI IDs và trạng thái weather; planner lịch trình đầy đủ thuộc PS2.1.4. Chi tiết vận hành và giới hạn ở `apps/backend/README.md`.

Ít nhất hai thư mục trong `skills/` khi triển khai. `itinerary-planning` bắt buộc; ứng viên thứ hai là `incident-replanning` hoặc `site-narration`. Mỗi skill có tên, mô tả, khi dùng, input/output schema, bước làm, ràng buộc, ví dụ và final check. Skill chỉ mô tả quy trình có giới hạn quyền, không chứa script thực thi lệnh tùy ý. Mỗi lần gọi skill được ghi trace.

## API thuyết minh UC-03

`POST /api/narration` dùng `NarrationRequest`, `NarrationResponse`, `NarrationProgress` và `CitationResponse` từ OpenAPI. Mảng citation theo thứ tự các đoạn trong câu trả lời, mỗi mục giữ `chunk_id`, `doc_id`, `section`, `source_url` và `quote` đã kiểm. Xem [luồng trả lời và trạng thái](rag.md#câu-trả-lời).

