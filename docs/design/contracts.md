# Contract dữ liệu, công cụ và booking

> Các kiểu trong file này được triển khai bằng Pydantic request/response DTO và sinh thành OpenAPI/TypeScript type. Chúng không phải database model. SQLAlchemy model chỉ dùng cho dữ liệu cần lưu; endpoint không trả database model trực tiếp.

## Contract API nền

### Trace summary — PS3.1.6

Sau merge dev, `GET /api/trips/{trip_id}/traces` giữ contract phân trang `items`/`next_cursor` và các trường hiện có của `TraceSummaryItem`. Mỗi item bổ sung `summary?: TraceSummaryEvent | null`, dùng chung projection đã che với summary API để hiển thị tool/reviewer/retry/cache/token/chi phí trên mọi trang. Run ID cũ không hợp lệ không được đưa vào nested summary; node lạ được che và payload cũ không phải object được xem là thiếu metadata. Không trả payload thô. Viewer giữ chọn chuyến đi/lần chạy và tải thêm; truy vấn chỉ có run dùng summary API. Tổng chi phí lấy từ summary API, không suy tổng đầy đủ từ một trang.

`GET /api/trips/trace-summary` nhận `destination_id` hợp lệ từ manifest, `trip_id?`, `run_id?` (ít nhất một), `technical=false`. Hai ID cùng xuất hiện được lọc đồng thời. Route tĩnh đứng trước `/{trip_id}`. Run chưa có trip nhưng có destination được truy vấn qua run_id. Thiếu ID/destination sai trả 422; thiếu JWT trả 401; user thường yêu cầu technical trả 403; trip/run không thuộc quyền hoặc đã xóa/hết hạn trả 404, không lộ existence. Trip hợp lệ chưa có event trả danh sách rỗng.

`TraceSummaryResponse` gồm destination/trip/run, `items: TraceSummaryEvent[]`, `truncated`, `total_api_cost_usd?`, `cost_status=complete|incomplete|unavailable`. Mỗi item chỉ có correlation, timestamp, node/type/status, thời gian/mã lỗi, tool/skill/decision/round, attempt/retry, cache/fallback/data status và usage/cost có nguồn. Không có trường `payload`, owner, raw text, approval token hoặc tọa độ. Metadata cũ không hợp lệ được bỏ từng field và hiển thị unknown/unavailable. Khi bị cắt hoặc thiếu cost của một model attempt, tổng phí là null và trạng thái incomplete/unavailable.

Owner được lấy từ JWT; `technical=true` chỉ dành cho admin/operator đã xác thực và phải ghi `audit_access_logs` trước response. Service nhận session của request, không tạo session global; technical không bỏ lọc destination/expiry/trip active. Error envelope theo D-17.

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

Khi PATCH kèm cặp ngày và câu chỉ chứa sở thích, backend vẫn áp dụng cặp ngày đã kiểm tra vào hồ sơ được xử lý cục bộ.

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

`GET /api/trips/{trip_id}/booking` trả `BookingHistoryResponse {trip_id, destination_id, items: BookingRecordResponse[]}` cho owner của trip còn hạn/chưa xóa; người khác nhận 404, thiếu JWT nhận 401. Các tổng chi/ngân sách được tính lại từ trip hiện tại. Phản hồi không chứa approval, idempotency key hoặc raw state. API đọc không gọi provider và không thay đổi schema.

Màn hình booking mở từ lịch trình, tải lịch sử trước khi chọn chỗ. Giữ chỗ chưa phải đặt chỗ đã xác nhận. Dialog hiển thị giá, tổng chi và hành động; chỉ sau khi đồng ý mới xin approval. Khi kết quả confirm/cancel chưa rõ do mạng, retry giữ nguyên approval và idempotency key. Conflict làm mất hiệu lực thao tác đang chờ; phải tải báo giá/trạng thái và xác nhận lại, không tự chấp thuận giá mới.

1. UI hiển thị dịch vụ, giá VND hiện tại, chính sách hủy, tổng chi dự kiến (itinerary + booking confirmed + hold đang xét) và ngân sách còn lại. Nếu giá đổi, gọi `POST /api/trips/{trip_id}/booking/refresh-hold` với `hold_id` để lấy lại `HoldBookingResponse` có giá/chính sách/tổng mới; người dùng phải xem và duyệt lại. Nếu vượt ngân sách, hiển thị cảnh báo trước khi duyệt.
2. Người dùng bấm xác nhận rõ ràng. Khi `confirm`, request approval phải có `displayed_price_vnd` và `displayed_total_planned_cost_vnd` đúng với báo giá đã hiển thị. Server phát `approval_id` ngắn hạn, một lần, gắn `user_id`, `trip_id`, `destination_id`, `hold_id` (khi `confirm`) hoặc `booking_id` (khi `cancel`), giá và tổng chi đã thấy.
3. Mock API chỉ nhận confirm/cancel khi approval còn hạn, cùng chủ sở hữu, đúng hành động, giá và tổng chi hiện tại. Lặp cùng `idempotency_key` trả cùng kết quả đã lưu trong trip state sau restart hoặc qua worker khác; lặp với khóa khác sau khi approval đã dùng trả `conflict`.
4. Không nhận thông tin thẻ, không gọi OTA/thanh toán thật. Phản hồi mock phải được gắn nhãn rõ ràng trong UI và trace.

## Skill contract

Harness P1 là graph LangGraph `load_skill → prepare_facts → generate_result` tại `apps/backend/src/agentic/workflows/harness/`; phía server nhận context, session theo request và JWT subject đã xác thực. Tool gateway cấp sáu tool đọc `search_poi`, `get_poi`, `get_opening_hours`, `check_restricted_area`, `get_weather_forecast` và `get_travel_time`; schema model không chứa `destination_id`, server inject từ run context. Workflow gọi `AgentToolRegistry.invoke` để ghi trace source, fetched/cache time, fallback và lỗi qua `TraceRecorder`; trace không chứa payload thô. Catalog dùng registry manifest ở `src/services/destination_registry.py`; registry fixture ở `src/modules/mocks/fixture_destination_registry.py` chỉ dành cho mock/eval. `check_restricted_area` chỉ trả `active` cho POI nằm trong vùng circle/polygon có nguồn chính thức và hình học đã duyệt, thời hạn còn hiệu lực; các pin địa danh hiện có vẫn trả `unknown`. `get_travel_time` dùng `ORS_API_KEY` tại backend, cache theo destination và data version 7 ngày; matrix fallback chỉ nhận bản ghi từ ORS còn hạn, cùng destination và data version. Không có khóa hoặc cache hợp lệ thì trả `unavailable`. Contract `skills/itinerary-planning/contract.json` phiên bản 1.0.0 vẫn chỉ gọi `search_poi` và `get_weather_forecast` để lấy POI IDs và trạng thái weather; planner lịch trình đầy đủ thuộc PS2.1.4. Chi tiết vận hành và giới hạn ở `apps/backend/README.md`.

Ít nhất hai thư mục trong `skills/` khi triển khai. `itinerary-planning` bắt buộc; ứng viên thứ hai là `incident-replanning` hoặc `site-narration`. Mỗi skill có tên, mô tả, khi dùng, input/output schema, bước làm, ràng buộc, ví dụ và final check. Skill chỉ mô tả quy trình có giới hạn quyền, không chứa script thực thi lệnh tùy ý. Mỗi lần gọi skill được ghi trace.

## API thuyết minh UC-03

`POST /api/narration` dùng `NarrationRequest`, `NarrationResponse`, `NarrationProgress` và `CitationResponse` từ OpenAPI. Mobile bắt đầu lượt qua `POST /api/narration/runs` (202), đọc `NarrationRunResponse` qua `GET /api/narration/runs/{run_id}?destination_id=...`, bắt buộc JWT và owner/destination/session hợp lệ. Request hỗ trợ `language=auto|vi|en`, `preferred_language`, `poi_ids` tối đa ba, `intent=auto|knowledge` và `client_turn_id` để đọc lại cùng lượt khi response POST bị mất. Endpoint đồng bộ vẫn phục vụ caller cũ.

> **Cập nhật phạm vi theo [D-29](../product/decisions.md#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) (dự thảo ngày 15/12/2026, chờ review nhóm):** Các đoạn mô tả `intent="auto"` / tạo kế hoạch qua narration và `NarrationRunResponse.memory_suggestion` ngay dưới đây thuộc **luồng legacy trước cutover**. Theo D-29, Chat tổng tách sang module/endpoint `assistant_chat` riêng với cơ chế xem trước lịch trình trước khi lưu (`itinerary_proposal`), còn Cẩm nang (`place_qa`) chỉ hỏi đáp địa điểm có nguồn (không có nhánh xã giao `greeting`/`thanks`, không đọc trip/memory và không trả `memory_suggestion`). Xem contract dự thảo tại [Contract dự thảo ba chatbot du lịch (D-29)](#contract-dự-thảo-ba-chatbot-du-lịch-d-29--chưa-triển-khai-chờ-review-nhóm).

Khi tạo kế hoạch từ chat *(legacy — bị thay thế tại cutover bởi D-29)*, cả luồng đồng bộ và bất đồng bộ chỉ lưu bản nháp vượt qua validator, không thay đổi cơ chế dự phòng của biểu mẫu UC-02.
Trong phiên hội thoại chung (`intent="auto"`, có `agent_session_id` và không gắn trip), `poi_ids` giữ ngữ cảnh hỏi đáp nhưng không khóa phân loại ý định hoặc làm mặc định điểm đến cho kế hoạch.
Phiên chung phân loại theo ngữ nghĩa, không yêu cầu từ khóa lập kế hoạch, và kết quả lập kế hoạch trả `poi_ids` rỗng.
`intent="knowledge"`, `poi_id` chỉ định trực tiếp hoặc phiên gắn trip vẫn khóa luồng hỏi đáp và không chấp nhận action lập kế hoạch.
Lịch sử lưu `metadata_json.request_intent` cho mọi lượt người dùng được lưu: hỏi đáp, ghi nhận sở thích và lập kế hoạch.
Khi mở lại, mobile khóa phiên về `knowledge` nếu lịch sử không có dấu hiệu rõ ràng của hội thoại chung hoặc lập kế hoạch, kể cả lịch sử rỗng hoặc chưa có nhãn từ phiên bản cũ.
Backend áp dụng cùng nguyên tắc cho phiên đã có tin nhắn; phiên rỗng vẫn chấp nhận lượt `auto` đầu tiên.
Không suy ra chế độ từ POI hay tiêu đề.
Phản hồi lập kế hoạch cần làm rõ có `progress` chứa `stage: "clarifying"` và dùng `persisted` để báo lượt có được lưu vào lịch sử hay không; tiến độ không xác định việc lưu.
Phản hồi thuyết minh cần làm rõ có `progress` rỗng và `persisted` không được thiết lập.
Khi sửa một kế hoạch, thao tác thêm hoặc bỏ điểm ưu tiên áp dụng trên danh sách hiện tại và được ưu tiên nếu bộ trích xuất đồng thời trả danh sách thay thế.
Nếu sau khi đối chiếu catalog và loại bỏ điểm trùng mà một kế hoạch vẫn vượt giới hạn 20 điểm ưu tiên, cả hai luồng trả `needs_clarification` với `retryable=false` và `persisted=false`, giữ nguyên đề xuất hiện tại và lịch sử hội thoại, không lưu lượt bị từ chối.
Lượt bị từ chối làm gián đoạn xác nhận bằng văn bản không kèm mã đề xuất; người dùng vẫn có thể xác nhận hoặc hủy bằng nút trên thẻ đề xuất.
Sau phân loại, câu hỏi kiến thức chỉ được lưu vào phiên cùng điểm đến; yêu cầu lập kế hoạch vẫn có thể chọn điểm đến khác.
`created_plans` phân biệt bản nháp đã được đánh giá đầy đủ và bản nháp cần xem xét qua các trường nullable `validation_status`, `review_complete`, `requires_user_attention` và `error_message`.
Một đánh giá chỉ hoàn tất khi có báo cáo của đủ ba reviewer và không còn reviewer bị thiếu.
Nếu có ít nhất một bản nháp được lưu thì kết quả là `completed`, với số lượng từng nhóm trong câu trả lời; nếu không lưu được bản nháp nào thì kết quả là `generation_failed`.

`NarrationRunResponse.memory_suggestion` trả đề xuất UC-07 cho phiên đăng nhập đã gửi câu hỏi. Backend lọc phần riêng tư trước RAG và lịch sử. Lượt chỉ nêu sở thích xử lý cục bộ. Lưu memory thực hiện qua API xác nhận sau khi người dùng chọn.

Job `running|completed|failed|cancelled` chỉ chứa stage thực tế và kết quả khi có. Kết quả `needs_clarification` có lựa chọn POI hoặc điểm đến. `generation_failed` biểu thị lỗi kỹ thuật. `NarrationResponse.error_code` là trường tùy chọn `"timeout" | null`, chỉ đánh dấu timeout generation được xác định từ lỗi backend; client không suy ra hết quota từ `provider_unavailable`. Mảng citation giữ `chunk_id`, `doc_id`, `section`, `source_url`, `quote`, `source_type`. Narration chỉ chấp nhận nguồn `knowledge` có URL công khai đã kiểm và dùng quyền chỉ đọc. Giới hạn job trong process và chi tiết trạng thái tại [thiết kế RAG](rag.md#câu-trả-lời).

### Trợ lý hành trình (D-27, mở rộng dự thảo bởi D-29)

> **Cập nhật phạm vi theo [D-29](../product/decisions.md#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) (dự thảo chờ review nhóm):** Contract hiện có bên dưới vẫn giữ khóa cứng 1 phiên `trip_companion` active/trip, run + polling + cancel và tối đa 4 vòng tool. D-29 mở rộng companion để hỗ trợ thêm trích dẫn nguồn `knowledge` (RAG trong đúng chuyến/destination) và đề xuất sửa chuyến qua `itinerary_proposal` (xác nhận nguyên tử sau khi xem trước diff); model vẫn không có tool tự ghi trip/booking/memory.

Mỗi trip có tối đa một session `agent_sessions.kind='trip_companion'` đang active; session hỏi đáp địa điểm có `kind='place_qa'` và không đọc lẫn nhau. `POST /api/trips/{trip_id}/companion/runs` nhận `CompanionRunRequest {content 1..1000 đã trim, language auto|vi|en, client_turn_id 8..64}`, redact nội dung như endpoint trip assistant cũ, lưu tin nhắn user, trả `202 CompanionRunResponse` và chạy agent nền. Cùng `client_turn_id` + cùng nội dung trả lại run cũ, kể cả sau restart (server dựng lại từ tin nhắn đã lưu `metadata_json.client_turn_id`); khác nội dung → 409; đã có run đang chạy trong trip → 409; vượt 2 run/user hoặc 32 run toàn hệ thống → 503. `CompanionRunResponse.status ∈ running|completed|cancelled|failed`, `steps[≤12]` là các stage `queued|compacting|reading_trip|checking_weather|checking_route|looking_up_place|searching_places|writing` (label chỉ là tên POI từ catalog), `error.code ∈ provider_unavailable|insufficient_context|generation_failed|interrupted`, `actions` chỉ gồm điều hướng `open_itinerary_day|open_slot` đã kiểm thuộc trip/destination, `memory_suggestion` như UC-07. `cancel` idempotent: run đã xong trả nguyên kết quả; đang chạy thì hủy tác vụ, đánh dấu `metadata_json.run_status='cancelled'` và không lưu câu trả lời dở. Run giữ trong process 15 phút sau khi kết thúc; quá hạn, khác owner/trip, trip hết hạn hoặc session đã xóa → 404. `memory_suggestion` chỉ trả cho đúng phiên đăng nhập đã nhận và khi chưa hết hạn xác nhận. Ngữ cảnh chuyến đi do server nạp sẵn (`get_trip_context`, không phải tool model gọi); model chỉ gọi được tool đọc theo allowlist của companion (thời tiết, đường đi, POI, và mở rộng RAG theo phạm vi chuyến ở D-29), tối đa 4 vòng tool; run quá 150 giây bị dừng và báo `provider_unavailable`, citation chỉ lấy từ kết quả tool/evidence đã xác minh, và nén hội thoại vào `agent_sessions.summary` theo D-13 (không trả summary này ra API; `PATCH` session sửa `summary` của phiên companion → 422; khôi phục phiên companion thứ hai của cùng trip → 409).

### Trạng thái UC-06 và xác nhận itinerary

`ItineraryResponse` trả thêm `review_round`, `review_complete`, `requires_user_attention`, `has_high_findings`. Đủ reports không đồng nghĩa lịch an toàn. Chưa chạy review thì `review_complete=false`, `requires_user_attention=true`.

`ConfirmItineraryRequest` gồm `expected_version` và `acknowledge_high_findings` (boolean strict, mặc định false). Nếu còn finding high, thiếu acknowledgement trả 409 bằng error envelope chuẩn. Acknowledgement chỉ áp dụng cho state/version hiện tại, không xóa findings hoặc biến verdict thành approve; sai version vẫn trả 409. `confirmed/planned` diễn tả quyết định của người dùng, không phải nhãn chứng nhận an toàn. Chi tiết được quy định trong UC-06.

### UC-07 — Contract memory PS3.1.4

**Trạng thái:** CRUD và proposal/get/decline/confirm đã đăng ký qua `src/modules/memory/` và `src/modules/memory_proposal/`, có OpenAPI/generated client. Tool-write và tự gắn proposal vào response hội thoại/intake chưa triển khai. Chủ sở hữu duy nhất lấy từ JWT `sub`, không có `user_id` trong request, response hoặc tham số tool. Kịch bản kiểm thử ở [memory API](../quality/uc07-memory-api-test-scenarios.md).

| Method và đường dẫn | Request → response | Quy tắc |
| --- | --- | --- |
| `GET /api/memory` | Query `destination_id?`, `cursor?`, `limit` (1–100, mặc định 20) → `MemoryPageResponse` | Chỉ mục còn hạn của owner; có destination thì lấy global và đúng destination; không có destination thì lấy mọi scope của owner để quản lý |
| `GET /api/memory/{memory_id}` | → `MemoryItemResponse` | Mục khác owner, hết hạn hoặc đã xóa trả 404 |
| `POST /api/memory` | `CreateMemoryRequest` → `MemoryItemResponse` (201) | Hành động lưu trực tiếp do người dùng thực hiện; service kiểm source, trùng và mâu thuẫn |
| `PUT /api/memory/{memory_id}` | `UpdateMemoryRequest` → `MemoryItemResponse` | Thay thế toàn bộ nội dung, bắt buộc `expected_updated_at` từ response gần nhất; stale/mâu thuẫn chưa xác nhận trả 409 |
| `DELETE /api/memory/{memory_id}` | → 204, không body | Không dùng lại mục đã xóa ở lần đọc/chuyến mới; khác owner trả 404 |
| `POST /api/memory/proposals` | `CreateMemoryProposalRequest` → `MemoryProposalResultResponse` (200) | Nhận statement của authenticated user; đề xuất hoặc needs_clarification, chưa ghi memory |
| `GET /api/memory/proposals/{proposal_id}` | → `MemoryProposalResponse` | Đúng owner/phiên, còn hiệu lực; kiểm lại trip/memory phụ thuộc, stale trả 409/404 |
| `DELETE /api/memory/proposals/{proposal_id}` | → 204 | Từ chối và bỏ payload pending khỏi RAM; không tạo memory |
| `POST /api/memory/proposals/{proposal_id}/confirm` | `ConfirmMemoryProposalRequest` → `MemoryItemResponse` (201) | Kiểm owner/phiên, consent, nguồn và scope/version; client không thay content; proposal_id làm khóa replay nội bộ, không cần header thủ công |

`MemoryContent` gồm `kind`, `scope`, `destination_id?`, `sensitivity` và `value`, `source` (1–2000 ký tự sau trim). `scope=global` yêu cầu destination null; `scope=destination` yêu cầu destination slug hợp lệ. DTO kiểm cấu trúc; service phải kiểm destination đang bật qua `DestinationRegistry` và kiểm POI thực sự tồn tại. Sáu `kind` dùng cùng alias với snapshot nội bộ, nhưng snapshot cũ không thay thế public response DTO.

| `kind` | Schema `value` | Phân loại |
| --- | --- | --- |
| `dietary_allergy` | `{item, label_vi, severity?: low/medium/high, note?}` | Bắt buộc sensitive; không tự đoán severity khi người dùng chưa nói |
| `food_preference` | `{preference: like/dislike, cuisine_or_dish, note?}` | Thông thường normal |
| `pace` | `{preferred_pace: relaxed/moderate/packed, max_walking_km_per_day?}` | Thông thường normal; khoảng cách nếu có phải dương và hữu hạn |
| `mobility` | `{note, requires_step_free_access?: boolean, max_walking_km_per_day?}` | Ghi chú khả năng tiếp cận/sức khỏe cá nhân: sensitive; sở thích nhịp đi không liên quan sức khỏe dùng `pace` |
| `visited_poi` | `{poi_id, visited_date: YYYY-MM-DD, city_name?}` | Bắt buộc scope destination và namespace POI cùng destination |
| `general_note` | `{note}` | Service phải phân loại nội dung nhạy cảm trước khi lưu; không dùng loại này để lách consent |

Mọi DTO/value đều `extra=forbid`: chặn owner, tọa độ dạng trường JSON và các key ngoài schema. Trường văn bản còn chặn cặp tọa độ thập phân và tọa độ gắn nhãn lat/lon thông dụng; đây không phải bộ phân loại privacy hoàn chỉnh. Service vẫn phải chặn thông tin vị trí/nhạy cảm bị giấu trong free text, xác minh source là lời nói/hành động của user, và lọc dữ liệu trước provider/trace. Public DTO chứa thông tin riêng chỉ để trả đúng owner, **không phải payload an toàn để gửi model**.

Create/update nhận `consent_to_sensitive_storage` là boolean strict, mặc định false. Mọi lưu sensitive phải có consent riêng bằng true; update sensitive cũng cần xác nhận lại rõ ràng, không tự kéo dài TTL từ một consent cũ. Request không nhận `memory_id`, `consent_at`, `created_at`, `updated_at` hay `expires_at`; UUID của mục cần sửa nằm trong path. Server ghi consent tại thời điểm hành động đã xác thực, đặt normal expiry = thời điểm tạo/sửa + 90 ngày, sensitive expiry = consent_at + 30 ngày. `MemoryItemResponse` bổ sung UUID, consent nullable và các timestamp có timezone; validator kiểm thứ tự thời gian và không vượt TTL. Không so với đồng hồ thực trong DTO; service lọc hết hạn bằng clock của nó.

`MemoryPageResponse` gồm `items`, `next_cursor?`, `has_more`; có trang sau thì bắt buộc cursor. Cursor phải được service xác thực theo owner và bộ lọc, không làm nguồn danh tính.

`MemoryProposalResponse` chứa content/source, `proposal_id`, `created_at`, `retention_days` (30 hoặc 90), `proposed_expires_at`, `confirmation_expires_at`, `requires_sensitive_consent`, `conflicting_memory_ids` và `conflicting_memories` (snapshot đầy đủ để user xem trước khi thay), `trip_id?/trip_version?`. Đề xuất sensitive hợp lệ khi **chưa consent**: không có consent_at/memory_id và chưa được ghi vào `memory_items` hoặc dùng cho chuyến sau. Câu nêu rõ điểm đến có thể tạo đề xuất `scope=destination` cho mọi loại memory. Đối chiếu xung đột theo cùng loại, phạm vi và điểm đến. Expiry memory hiển thị là preview, tính lại từ hành động xác nhận thực tế. Không cho model tự ghi memory; khi từ chối, payload pending bị xóa khỏi RAM, không ghi xuống DB.

`CreateMemoryProposalRequest` nhận `statement` (1–2000 ký tự), `scope=global` mặc định, `destination_id?`, `trip_id?`. Destination scope cần destination hoặc trip; nếu có trip, backend đọc trip theo owner, lấy destination/version thật và từ chối destination không khớp. Không nhận memory content, sensitivity, source, consent hoặc owner do model điền. Bộ trích xuất hiện là rule deterministic cục bộ cho các phát biểu rõ ràng (pace, thích/không thích ăn món, ăn chay, dị ứng, cần lối đi không bậc, POI đã ghé kèm ngày, yêu cầu "Hãy ghi nhớ ..."). Source là đoạn nguyên văn của user; câu nhập nhằng, mâu thuẫn hoặc không khớp trả 200 `needs_clarification`, không đoán sở thích hay suy từ rating trip. Tối đa 5 đề xuất mỗi request. Không gọi model/provider với statement, đặc biệt dữ liệu sức khỏe. Intake create/update, message thường và trip assistant cũng trả `memory_suggestion` nullable: `proposed`/`needs_clarification`/`unavailable`. Proposal gắn version trip sau khi intake commit; không lưu proposal vào lịch sử. Backend tách câu sức khỏe/mobility trước model và persistence; lượt thuần sở thích có thể xử lý cục bộ. Lỗi tạo đề xuất không hủy thao tác đã commit và không ngầm áp dụng lưu ý riêng. Client chỉ gọi confirm/apply-to-trip/DELETE sau lựa chọn rõ ràng; không cache bền response chứa proposal riêng tư.

Pending store chỉ RAM theo worker, gắn owner từ JWT và fingerprint `jti` server đã xác thực; không trả fingerprint ra client. Proposal có hiệu lực tối đa 15 phút và không vượt expiry của trip/memory phụ thuộc, nên snapshot conflict không sống lâu hơn retention gốc. Production có một daemon cleanup theo deadline, không cần request mới để xóa entry hết hạn. Giới hạn 512 entries/worker, 20 entries/owner, đầy trả 503. Restart/đổi worker/đổi access JWT thì pending không dùng được (404), client đề xuất lại, không có DB fallback. Đây là thời hạn cache xác nhận, không đổi retention memory D-08. Không ghi raw proposal vào trace, trip state, message, cache bền hoặc database. Sau confirm chỉ giữ metadata replay tới deadline, bỏ raw pending content.

Confirm chỉ nhận `consent_to_sensitive_storage` và tùy chọn cặp `replace_memory_id`/`expected_updated_at` để người dùng chủ động thay mục mâu thuẫn. Service phải kiểm mục thay thế cùng owner/scope/destination/kind và đúng conflict được trình bày, không tin ID hay boolean do model tự tạo. Với proposal sensitive, consent false thì không ghi. Đối với scope/nguồn/owner đã đổi hoặc proposal không còn hợp lệ, không áp dụng xác nhận cũ.

Proposal luôn có `save` và `discard`. Nếu đề xuất toàn cục hoặc cùng điểm đến với chuyến gắn kèm thì có thêm `trip_only`. `POST /api/memory/proposals/{proposal_id}/apply-to-trip` nhận `{expected_version}` để chọn chỉ dùng cho chuyến này; trả `{constraint_id, trip_id, destination_id, expires_at, storage:"session_only"}`, không tạo memory/consent hay ghi trip state. ID được gửi trong `session_constraint_ids` của create/replan itinerary (cả sync và runs). Backend kiểm owner/JWT `jti`, trip/destination/profile; version chỉ đổi do sinh lịch vẫn dùng lại được, đổi profile phải đề xuất lại. RAM không gia hạn quá deadline proposal 15 phút, JWT hoặc trip; request mang ID mất/hết hạn/khác worker/phiên trả 404, profile đổi trả 409. DELETE proposal cũng thu hồi lựa chọn trip-only; không thể đổi ID đã áp dụng thành consent lưu, cần proposal mới. Chỉ snapshot private trong RAM đi vào policy backend, không gửi nội dung/ID cho model hay lưu vào state/trace; response `memory_context.session_constraint_count` chỉ trả số ràng buộc tạm. Planner bị hủy ở deadline và kiểm lại trước khi lưu; chưa đủ facts thì vẫn cảnh báo unverified.

Kết quả tạo và tối ưu lịch trình cùng API đọc chuyến đã lưu có `planning_profile` để hiển thị hồ sơ đã dùng khi lập lịch. `memory_context` bổ sung nhịp độ áp dụng và số liệu cá nhân hóa. Giá trị nhịp độ và hạn mức suy ra riêng từ lựa chọn tạm chỉ có trong kết quả của phiên chạy.

`GET /api/trips/{trip_id}/planning-memories` trả `trip_version`, `trip_pace`, `candidates`, `applied`, `overridden` và `unavailable_applied_count` cho chủ chuyến. `candidates` lấy từ memory còn hiệu lực, có đồng thuận khi cần và đúng phạm vi. `status=trip_override` cho biết nhịp độ của chuyến ưu tiên hơn mục đã lưu. Hai API tạo itinerary đồng bộ và bất đồng bộ nhận `excluded_memory_ids` để bỏ mục cho lần lập lịch đó; ID ngoài tập hợp lệ trả `409`. `memory_context.applied_memories` và `overridden_memories` chỉ giữ ID và phiên bản `updated_at` của memory đã lưu. API đọc chỉ trả nhãn khi bản ghi hiện tại còn hiệu lực và khớp phiên bản; lựa chọn tạm vẫn chỉ có số lượng.

Confirm chiếm quyền xử lý entry một lần, khóa write theo owner và khóa trip khi gắn trip, kiểm version/destination và các memory phụ thuộc trước khi dùng cùng service CRUD để commit. Mâu thuẫn chưa chọn thay trả 409; ID không thuộc conflict đã hiển thị trả 422; timestamp stale trả 409; xóa/hết hạn/khác owner/phiên trả 404. Write thất bại rollback và nhả claim để thử lại; request xác nhận đồng thời trả 409. Replay cùng quyết định chỉ trả memory hiện tại nếu timestamp còn khớp, không gia hạn TTL hoặc trả snapshot đã bị xóa. API không yêu cầu thêm Idempotency-Key cho confirm; key nội bộ gắn proposal_id. Pending/replay không durable qua worker/restart.

Lỗi dùng envelope D-17: 401 JWT lỗi; 404 không tìm thấy tài nguyên của owner; 409 stale hoặc cần xác nhận mâu thuẫn; 422 dữ liệu/scope/consent sai; 503 dependency unavailable. POST/PUT/confirm phải tuân thủ quy tắc idempotency chung khi service được triển khai. Reviewer không có memory-write. `memory_read` (zero args) dùng cùng `MemoryService`/reader, trả pace default, budget/locale bounded, số item và cờ cần xác nhận/private; không trả raw value/source/ID/health/history. `get_user_preferences` giữ snapshot private cho backend. `memory_write` (zero args) chỉ xuất hiện khi có quyết định confirm do FastAPI gắn sẵn; model không nhận/truyền owner, jti, proposal, trip, consent hoặc nội dung. Dùng cùng `MemoryProposalService.confirm`; tool chỉ trả `saved`, còn API confirm trả DTO riêng cho owner như cũ. Registry trace tool/guardrail không ghi payload riêng; clone registry giữ ràng buộc quyền gốc.

CRUD hiện yêu cầu header `Idempotency-Key` cho POST/PUT, 8–128 ký tự thuộc `[A-Za-z0-9._:-]`. Receipt chỉ lưu fingerprint/ID/timestamp trong cache bounded theo worker, không giữ nội dung riêng; replay còn receipt kiểm lại resource hiện tại, không trả dữ liệu đã xóa/hết hạn hoặc snapshot cũ. Create dùng ID xác định từ owner và key để chống trùng mục gốc sau restart; receipt của update chưa durable qua worker/restart, stale update khi đó trả 409. Chưa bảo đảm durable replay sau xóa. API và tool chỉ ghi từ quyết định xác nhận của authenticated user. Với memory `normal`, service yêu cầu `source` là câu sở thích nhận diện được hoặc mô tả thao tác xác nhận, ví dụ `Tôi xác nhận sở thích này.`. Nguồn hoặc ghi chú tự do chưa đủ căn cứ để phân loại cần đồng thuận riêng. Intake và chat giữ lại phần yêu cầu du lịch đã lọc, loại phần sức khỏe hoặc khai báo cá nhân chưa phân loại trước khi ghi lịch sử hay gọi provider. Bộ lọc chạy cục bộ và có giới hạn ngôn ngữ.

So sánh mâu thuẫn chỉ dựa vào những fact có giá trị ở cả hai phía của cùng đối tượng (pace/mobility, cùng món ăn/allergen/POI/note). Thiếu trường tùy chọn không tự tạo mâu thuẫn. POST chỉ lặp lại một tập con của memory đã biết, cùng sensitivity, trả nguyên memory đó (201), giữ thông tin bổ sung, source, timestamps và TTL; không tạo thêm hoặc xóa chi tiết đã xác minh. Thêm fact nhưng đồng thời bỏ fact khác, đổi classification khi thiếu chi tiết, hoặc khác giá trị đã biết vẫn cần xác nhận qua PUT/proposal. Confirm proposal chỉ lặp một tập con cũng có thể trả mục cũ mà không gia hạn TTL; sensitivity/consent vẫn được kiểm tra. Xóa thành công đúng mục rồi POST với key mới được tạo lại, trừ khi còn mục khác thực sự mâu thuẫn của cùng owner/scope/destination/kind. Không xóa dữ liệu còn lại tự động để né 409.

## Contract dự thảo ba chatbot du lịch (D-29 — chưa triển khai, chờ review nhóm)

> **Trạng thái:** Dự thảo contract từ [`docs/design.md`](../design.md) và [D-29](../product/decisions.md#d-29--tách-ba-chatbot-du-lịch-xem-trước-lịch-trình-trước-khi-lưu-và-đề-nghị-bộ-nhớ-sau-câu-trả-lời) (15/12/2026). Các endpoint, DTO, actor và schema mới bên dưới **chưa được đăng ký** trong FastAPI và **đang chờ review nhóm** trước khi triển khai lên môi trường dùng chung. Mọi route đều dùng prefix `/api`, envelope lỗi D-17 (`{path, timestamp, detail}`), `extra="forbid"` và lấy `user_id`/`jti` từ JWT đã xác thực.

### 1. Bảng năng lực và phân quyền ba actor (dự thảo chờ review nhóm)

| Actor | Phiên / Scope context | Tool / Năng lực được cấp | Không được phép |
| --- | --- | --- | --- |
| `assistant_chat` *(mới)* | `kind='assistant_chat'`, `trip_id=NULL`, `destination_id=NULL` ở tầng phiên; mọi tool scoped bắt buộc `destination_id` đã xác minh qua `DestinationRegistry` | Tư vấn du lịch chung; tìm/chọn trip của owner trong tập destination bật (`destination_id IN enabled_destinations`); đọc chi tiết đúng trip đã chọn; hỏi đáp có nguồn qua shared RAG/catalog; `prepare_candidate` + phát `itinerary_proposal`; tối đa 4 vòng tool/lượt | Không gọi tool scoped khi `destination_id=NULL`; không trả lời ngoài du lịch; không tự chọn trip khi nhiều kết quả; không có tool commit trip, xác nhận booking hay `memory_write` |
| `place_qa` *(Cẩm nang)* | `kind='place_qa'` gắn `destination_id` xác minh | `PlaceQaGraph` scope gate (`knowledge`/`clarification`/`out_of_scope`); resolver POI; shared `NarrationGraph`/RAG và catalog facts có provenance đúng field | Không có nhánh/outcome `greeting`/`thanks` (`Hello`/`Cảm ơn` thuần túy → `out_of_scope` nhắc phạm vi cố định, không retrieval); không đọc trip, hồ sơ hay memory (`MemoryReader`/`MemoryProposalService`); không phát proposal ghi |
| `trip_companion` *(mở rộng)* | `kind='trip_companion'`, khóa `trip_id` + `destination_id` từ route server | Context chuyến do server nạp (`get_trip_context`); tool đọc thời tiết, đường đi, POI, giờ mở cửa; **mở rộng** `retrieve_knowledge` bị ràng buộc cho POI trong lịch trình hoặc POI ứng viên thay đổi cùng destination; `prepare_candidate` + phát `itinerary_proposal`; tối đa 4 vòng tool/lượt | Không nhận `trip_id` trong tool args để chuyển chuyến; không đọc chuyến khác; không có tool commit trip, xác nhận booking hay `memory_write` |
| `local_reviewer`, `budget_reviewer`, `safety_reviewer` | Giữ nguyên UC-06 | Giữ nguyên allowlist đọc UC-06 | Giữ nguyên chỉ đọc (read-only) |

### 2. Endpoint và DTO dự thảo (chưa đăng ký)

| Endpoint dự thảo | Request → Response DTO dự thảo | Quy tắc bắt buộc |
| --- | --- | --- |
| `POST /api/assistant-chat/sessions` | `{title?}` → `AgentSessionResponse` | Server gán cứng `kind='assistant_chat'`, `trip_id=NULL`, `destination_id=NULL`; client `PATCH` không đổi được `kind` hay binding |
| `GET /api/assistant-chat/sessions/{session_id}` | Path ID → `AssistantSessionStateResponse {agent_session_id, selected_trip?, active_run?}` | Chỉ owner của phiên active; xác minh lại trip/destination/expiry trước khi trả selection; trả run đang chạy để nối polling, không tạo/replay POST và không trả summary/dependency nội bộ |
| `POST /api/assistant-chat/sessions/{session_id}/runs` | `AssistantRunRequest {content 1..1000, language auto\|vi\|en, client_turn_id 8..64}` → `AssistantRunResponse` (202) | Lọc health/private input trước classifier, model, trace và lưu message; dedup `client_turn_id`; giới hạn registry trong process (TTL 900s, 256 records, 2 active/user, 32 toàn process, 12 steps, 1 active run/session) |
| `GET /api/assistant-chat/sessions/{session_id}/runs/{run_id}`, `POST .../cancel` | Path IDs → `AssistantRunResponse` | Owner-bound; `cancel` idempotent; run status `running\|completed\|failed\|cancelled` tách khỏi outcome `greeting\|answer\|clarification\|out_of_scope\|insufficient_evidence` |
| `POST /api/assistant-chat/sessions/{session_id}/trip-selection` | `{selection_turn_id, trip_id}` → `AgentSessionResponse` | Chỉ chấp nhận `trip_id` từ `TripChoicePage` do server phát hành cho đúng `selection_turn_id`, owner và destination bật; lưu trong server metadata, không ghi `trip_id` lên row `assistant_chat` |
| `GET /api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}` | Path IDs → `ItineraryProposalResponse` | Dùng chung cho Chat tổng và Companion; public projection loại bỏ hoàn toàn dependency refs, JWT và dữ liệu riêng tư (áp dụng cả ở mọi API đọc lịch sử tin nhắn) |
| `POST /api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm` | `ConfirmItineraryProposalRequest {revision, digest, idempotency_key}` → `ItineraryProposalResult` | Khóa theo thứ tự cố định (`session → proposal message → trip → memory dependencies`), kiểm owner/destination/expiry (30 phút)/OCC/validator và giải lại toàn bộ dependency memory/trip-only theo JWT hiện tại (không gia hạn binding 15 phút); áp dụng đúng snapshot đã xem trong 1 transaction ngắn, **không chạy planner lại** |
| `POST /api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/cancel` | Path IDs → `ItineraryProposalResponse` | Không tạo/sửa trip; đua với confirm trả trạng thái cuối cùng (`applied` không bị báo hủy thành công) |

### 3. Quy tắc ánh xạ spec §1/4/7/8 sang contract dự thảo

- **Tách chuẩn bị khỏi áp dụng (spec §7):** `TripPlanningService.prepare_candidate` (nội bộ, không có endpoint cho client nộp candidate) trả `CandidatePreparationResult {status: ready|no_change|needs_clarification, candidate?, reason?, message?}` và không ghi `trip_states` hay booking. Tạo mới không tạo stub trip; trace preview dùng `trip_id=None` và `destination_id` thực. Khi chuyến đang có `pending_decision` incident (UC-04), từ chối tạo/áp dụng proposal sửa bằng `409`. Completed slots và confirmed bookings luôn được giữ nguyên; booking giữ luồng approval riêng (D-25).
- **Cẩm nang (`place_qa`) & Provenance (spec §4/5/6):** `NarrationResponse` bổ sung `outcome` tùy chọn (`answer | clarification | out_of_scope | insufficient_evidence`, **không phát `greeting`**). `Hello`/`Cảm ơn`/ngoài phạm vi trả `outcome="out_of_scope"` với lời nhắc phạm vi cố định, `citations=()`, không gọi RAG/memory. Facts địa điểm từ catalog/RAG chỉ công bố khi server gắn được evidence/provenance đúng field (`source_urls` chung của POI không tự chứng minh giá/giờ).
- **Bộ nhớ sau câu trả lời (spec §8):** Chỉ `assistant_chat` và `trip_companion` phát `memory_suggestion` tùy chọn sau câu trả lời hoàn tất bằng `MemoryProposalResultResponse` hiện có (bỏ hoãn gợi ý ở luồng mới); Cẩm nang tuyệt đối không gọi `MemoryReader`/`MemoryProposalService`. Nút **Lưu / Hủy** sở thích tách biệt hoàn toàn với nút xác nhận lịch trình; mục nhạy cảm tiếp tục đi qua consent riêng (TTL 30 ngày) và mục thường giữ 90 ngày (D-08).
- **Tương thích legacy & Cutover (spec §10):** Phiên `place_qa` cũ có metadata `request_intent=auto`/`plan_chat_state` được gắn cờ `legacy_general_chat` ở server (không dựa vào title); sau cutover chỉ đọc lịch sử, gửi/duyệt legacy trả `409` kèm hướng dẫn mở phiên `assistant_chat` mới. `CompanionAction` giữ `open_itinerary_day` và `open_slot`, không tự sinh action mở Cẩm nang hay vượt phạm vi chuyến.


### D-29 — Companion knowledge (Task 10, 15/12/2026)

Companion giữ binding owner/trip/destination từ server và tối đa bốn vòng tool. `CompanionRunResponse` bổ sung `citations: CompanionCitation[]` tương thích ngược (mặc định rỗng); nguồn vẫn lưu trong `assistant_message.citations_json` và lịch sử. `CompanionCitation.source_type` thêm `knowledge`, stage thêm `retrieving_knowledge`. Mobile dùng generated type, không duy trì shape citation riêng.

POI tri thức phải thuộc `itinerary_poi_ids` được server dựng từ các slot, không phải toàn `poi_names` catalog. Ứng viên thay thế phải được xác minh bằng `search_poi` trong cùng lượt, đúng destination và mục đích thay điểm cho chuyến. Lệnh tri thức model chỉ có `poi_id`; các trường owner/trip/destination/actor tự thêm bị từ chối. Raw retrieval không được cấp cho graph; callback server gọi `NarrationGraph` và citation checker rồi trả thẳng đáp án đã kiểm, không qua model viết lại.

Input Companion vẫn tối đa 1.000 ký tự; câu hỏi đi nhánh knowledge quá 500 ký tự được yêu cầu rút gọn trước retrieval (giới hạn query hiện có), không bị cắt âm thầm. Citation quote là excerpt tối đa 2.000 ký tự. Lỗi provider và generation giữ mã riêng; thiếu bằng chứng không được điền dữ kiện hoặc citation giả. Xã giao/tư vấn chuẩn bị chỉ trong bối cảnh chuyến; không thêm quyền ghi lịch, booking hoặc memory trong Task 10.


### Sửa lỗi chatbot ngày 15/12/2026

- Lời khuyên chuẩn bị hành lý không cần chọn destination. Bộ lọc riêng tư nhận diện yêu cầu chuẩn bị và chưa chọn điểm đến, nhưng vẫn che health/identifiers trước model và persistence.
- Chat tổng phân loại yêu cầu địa điểm bằng action nội bộ `answer_place`, server giải POI từ registry và chuyển qua `PlaceQaGraph.answer` + `NarrationGraph` dùng chung. Không dùng kết quả search/tag làm mô tả lịch sử. Pipeline chung kiểm từng claim và chỉ trả các claim có nguồn; kết quả đã kiểm không bị viết lại hoặc kiểm toàn câu lần hai ở Chat tổng. Tool vận hành vẫn dùng allowlist, schema thật từ `StructuredTool` và kiểm riêng từng statement.
- Catalog chưa xác minh giá vé/giờ mở cửa được diễn đạt bằng trạng thái do server dựng, không thêm giá/giờ giả hoặc gắn nguồn không hỗ trợ field đó. Lỗi tham số tool là generation error; lỗi provider là unavailable, không đổi thành insufficient evidence. JSON bị cắt vì trần output có diagnostic `structured_output_truncated`.
- Hai trợ lý nhận schema tham số tool trong payload model, loại bỏ identity/destination đã bind khỏi schema. Chat tổng giữ tham chiếu POI do server xác minh qua lịch sử và bỏ các câu NO_ANSWER cũ khỏi prompt; không dùng câu trả lời cũ làm evidence.
- Khi Chat tổng đổi sang một chuyến được tìm thấy trong cùng lượt, loại lịch sử và tool evidence của chuyến trước khỏi prompt tiếp theo.
- Kết quả tool mang trạng thái unavailable/no_evidence/not_found/out_of_window/invalid_data không được tạo citation trong hai trợ lý.
