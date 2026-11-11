# Contract dữ liệu, công cụ và booking

> Các kiểu trong tài liệu này được triển khai bằng Pydantic request/response DTO (`apps/backend/src/api/dtos/` và `apps/backend/src/modules/*/*_dto.py`) và sinh tự động thành OpenAPI / TypeScript client cho ứng dụng di động (`cd apps/mobile && bun run api:generate`). Chúng hoàn toàn tách biệt với SQLAlchemy database model (`apps/backend/src/models/`); không một endpoint nào được trả trực tiếp database model ra HTTP response.

---

## 1. Contract API Nền và Quy tắc Bao phủ

1. **Nguyên tắc bao phủ API Application (D-18, D-19):**
   - Sáu UC (UC-01, 02, 03, 04, 06, 07) là lát cắt đánh giá năng lực tác tử (agentic workflows), không phải toàn bộ danh sách API của ứng dụng.
   - Mọi chức năng của ứng dụng di động và vận hành đều đi qua FastAPI dưới tiền tố `/api` (ngoại trừ các route giả lập nội bộ `/mock/*` chỉ phục vụ kiểm thử và fault injection).
   - Các luồng tất định (xác thực, phiên, danh sách/chi tiết/xóa chuyến đi, cảnh báo `trip_alerts`, tóm tắt `trip_summaries`, cấu hình và audit) đi thẳng từ Router tới Service. Các luồng cần suy luận ngôn ngữ hoặc điều phối nhiều bước gọi vào LangGraph (`apps/backend/src/agentic/workflows/`) rồi chuyển đổi kết quả sang Pydantic Response DTO.

2. **Các Endpoint Nền tảng Đã Khóa:**

| Method & Đường dẫn | Request DTO / Query | Response DTO | Quy tắc thực thi |
| --- | --- | --- | --- |
| `GET /api/health/liveness` | N/A | `LivenessResponse { status: "ok", message: "Cloudian 💙 Cloud" }` | Không cần auth; xác nhận tiến trình FastAPI đang sống. |
| `GET /api/health/readiness` | N/A | `ReadinessResponse { status, timestamp, version, environment, database, qdrant, auth }` | Kiểm tra kết nối thực tế tới PostgreSQL (`schema_migrations`), Qdrant Cloud và cấu hình `JWT_SECRET` (≥32 ký tự); trả `503` nếu bất kỳ thành phần cốt lõi nào `unavailable`. |
| `GET /api/destinations` | N/A | `DestinationCatalogResponse { items: DestinationSummary[] }` | Đọc từ `DestinationRegistry`; chỉ trả các manifest có `enabled: true` (`da-lat`, `nha-trang`). Trả `503` kèm `ErrorEnvelope` nếu manifest/tệp dữ liệu lỗi. |
| `GET /api/auth/session` | Header `Authorization: Bearer <jwt>` | `SessionResponse { user_id }` | Xác thực chữ ký JWT bằng `JWT_SECRET` và `JWT_ALGORITHM`, trích xuất `sub` làm `user_id` bất biến. |
| `POST /api/trips` | `CreateTripProfileRequest` | `TripProfileResponse` (`201 Created`) | Thực thi UC-01 intake, tạo bản ghi `trip_states` (`version = 1`) và ghi `trace_events`. |
| `PATCH /api/trips/{trip_id}/profile` | `UpdateTripProfileRequest` | `TripProfileResponse` (`200 OK`) | Kiểm tra chủ sở hữu (`user_id` từ JWT `sub`), `destination_id` và `expected_version` (OCC); cập nhật hồ sơ chuyến đi. |
| `GET /api/trips` | Query `limit` (`1..50`, mặc định `20`) | `TripListResponse { items: TripResponse[] }` | Chỉ trả các chuyến đi chưa xóa (`deleted_at IS NULL`) thuộc về `user_id` trong JWT. |
| `GET /api/trips/{trip_id}` | Path `trip_id` | `TripResponse` | Trả `404` nếu chuyến đi không tồn tại, đã xóa mềm hoặc thuộc về người dùng khác. |
| `DELETE /api/trips/{trip_id}` | Path `trip_id` | `204 No Content` | Đánh dấu `deleted_at = NOW()`, thu hồi mọi `approval_records` đang `pending` và xóa ngay các `trace_events` của chuyến đi đó. |
| `GET /api/trips/{trip_id}/alerts` | Query `status?` (`open\|resolved\|dismissed`) | `TripAlertListResponse { items: TripAlertResponse[] }` | Lọc cảnh báo theo đúng `user_id` và `trip_id`. |
| `POST /api/trips/{trip_id}/alerts/{trip_alert_id}/resolve` | `ResolveTripAlertRequest { status: "resolved" \| "dismissed" }` | `TripAlertResponse` | Đóng hoặc bỏ qua cảnh báo chuyến đi, cập nhật `resolved_at`. |
| `GET /api/trips/{trip_id}/summary` | Path `trip_id` | `TripSummaryResponse` | Trả bản tóm tắt kèm cờ `is_stale = (generated_from_version < current_version)`. |

---

## 2. Envelope Lỗi HTTP Chuẩn (D-17) và Quy tắc Cô lập

Mọi lỗi HTTP trên các route `/api/*` đều được xử lý thống nhất qua `src/error_models.py` (`ErrorEnvelope`) và các exception handler trong `src/app.py`:

```json
{
  "path": "/api/trips/550e8400-e29b-41d4-a716-446655440000",
  "timestamp": "2026-11-12T04:00:00+00:00",
  "detail": "Trip not found"
}
```

### Quy tắc Mã Trạng thái HTTP & Chống Rò rỉ Tồn tại (Not-Found Isolation)

| Mã HTTP | Tình huống áp dụng | Chi tiết xử lý & Bảo mật | Trạng thái UI tương ứng |
| --- | --- | --- | --- |
| `401 Unauthorized` | Thiếu header `Authorization: Bearer`, token hết hạn, sai chữ ký hoặc thiếu claim `sub` | Trả `ErrorEnvelope` kèm header `WWW-Authenticate: Bearer`. Không tiết lộ chi tiết cấu hình khóa mật. | `unauthorized` |
| `403 Forbidden` | Người dùng đã xác thực nhưng không đủ vai trò (`role` không phải `operator`/`admin`) hoặc thiếu `approval_id` hợp lệ | Ngăn chặn thao tác vượt quyền vai trò hoặc gọi xác nhận đặt chỗ khi chưa qua cổng phê duyệt. | `unauthorized` / `permission_denied` |
| `404 Not Found` | Không tìm thấy tài nguyên **HOẶC** tài nguyên thuộc về `user_id` khác / `destination_id` khác | **Cô lập chống dò quét (Not-Found Isolation):** Khi User A truy cập `trip_id`, `memory_id`, `agent_session_id` hoặc `trip_alert_id` của User B, truy vấn luôn lọc `WHERE id = :id AND user_id = :jwt_sub` và trả về `404 Not Found` (thay vì `403`), tuyệt đối không xác nhận sự tồn tại của bản ghi chéo người dùng. | `not_found` / `empty` |
| `409 Conflict` | Lệch `expected_version` khi cập nhật `trip_states` (OCC), trùng `idempotency_key` sau khi đã tiêu thụ approval, hoặc trạng thái chuyến đi không cho phép | Buộc client tải lại trạng thái mới nhất trước khi gửi lại yêu cầu. | `conflict` |
| `422 Unprocessable Entity` | Lỗi `RequestValidationError` của Pydantic (sai kiểu, chuỗi rỗng, trường lạ `extra="forbid"`, ngày đi >5 ngày, số người >6) | Handler `validation_exception_handler` trả về `{ "path": "...", "timestamp": "...", "detail": "Invalid request" }` (hoặc thông báo nghiệp vụ an toàn) mà không phơi bày cấu trúc stack trace nội bộ. | `validation_error` |
| `503 Service Unavailable` | Không kết nối được Supabase Postgres (`OperationalError`, `TimeoutError`), lỗi nạp `DestinationRegistry`, thiếu `JWT_SECRET`, hoặc model provider quá tải | Tuyệt đối không tự động fallback sang SQLite/database cục bộ hay dữ liệu bịa đặt. | `unavailable` |

---

## 3. Hợp đồng DTO Dùng chung

Tất cả các DTO yêu cầu/phản hồi đều bật `ConfigDict(extra="forbid", frozen=True)` để từ chối trường lạ và đảm bảo tính bất biến:

| Tên DTO | Tệp định nghĩa | Trường bắt buộc & Ràng buộc |
| --- | --- | --- |
| `TripProfile` | `src/api/dtos/trip_profile.py` | `destination_id` (`da-lat` \| `nha-trang` \| `null`), `requested_destination`, `start_date`, `end_date` (1–5 ngày tính cả ngày đầu/cuối khi có đủ), `travelers` (`adults >= 1`, `children[]`, tổng 1–6 người, `mobility_notes`), `budget_vnd` (`total >= 0`, `includes[]`), `interests[]`, `pace` (`relaxed` \| `moderate` \| `packed`), `language` (`vi` \| `en`), `hard_constraints[]`, `missing_info[]`, `route` (`plan` \| `ask_user` \| `unsupported`). |
| `CreateTripProfileRequest` | `src/api/dtos/trip_profile_request.py` | `request_text` (không rỗng), `destination_id?` (phải thuộc danh sách đang bật nếu truyền), `requested_destination?`, `language?`, `agent_session_id?`. Không chứa `user_id`. |
| `UpdateTripProfileRequest` | `src/api/dtos/trip_profile_request.py` | `destination_id` (bắt buộc khai báo, kể cả `null` khi đang `draft`), `expected_version` (`int >= 1`), ít nhất một trong hai trường `request_text` hoặc `profile`, `title?`, `agent_session_id?`. |
| `TripProfileResponse` | `src/api/dtos/trip_profile_response.py` | `trip_id`, `run_id`, `agent_session_id?`, `destination_id?`, `title?`, `status` (`draft`, `clarifying`, `ready_for_plan`, `unsupported`, `planned`, `in_progress`, `completed`, `cancelled`), `version >= 1`, `profile`, `clarification_questions` (`0..3` câu hỏi; bắt buộc rỗng khi `route="plan"` và có `1..3` câu khi `route="ask_user"`). |
| `TripResponse` | `src/modules/trip/trip_dto.py` | `trip_id`, `destination_id?`, `requested_destination?`, `title?`, `start_date?`, `end_date?`, `status`, `version`, `created_at`, `updated_at`, `expires_at`. Không trả `user_id` hoặc `state_json` thô. |
| `Itinerary` & `Slot` | `docs/design/database.md` (§4.1) | `trip_id`, `destination_id`, `days[]` (`day_index`, `date`, `activity_hours`, `walking_km`, `slots[]`), `validation_status` (`valid` \| `invalid`), `violations[]`. Mỗi `Slot` có `slot_id`, `poi_id` (cùng namespace `destination_id`), `start`, `end` (ISO 8601 `+07:00`), `travel_minutes_from_prev`, `cost_vnd` (`int >= 0` hoặc `null`), `cost_source` (`verified` \| `unverified`), `opening_hours_status`, `note`. |
| `ReviewReport` | `docs/use-cases/UC-06-review.md` | `reviewer` (`local_expert` \| `budget_checker` \| `safety_reviewer`), `verdict` (`approve` \| `request_changes`), `findings[]` (`{slot_ref, severity, rule, message, suggestion}`). |
| `MemoryItem` | `docs/use-cases/UC-07-memory.md` | `memory_id`, `scope` (`global` \| `destination`), `destination_id?`, `kind` (`dietary_allergy` \| `food_preference` \| `pace` \| `mobility` \| `visited_poi` \| `general_note`), `sensitivity` (`normal` \| `sensitive`), `value`, `source`, `consent_at?`, `created_at`, `expires_at`. |

---

## 4. Hợp đồng Công cụ Nội bộ (Agentic Tool Contracts)

Tầng công cụ trong `apps/backend/src/agentic/tools/` tách biệt rõ ràng giữa **Arguments mà Model nhìn thấy** (không có `destination_id` để tránh model tự đổi địa điểm) và **Request nội bộ** được `ToolRegistry` gắn `destination_id` từ `AuthenticatedRunContext`.

### 4.1. Envelope Lỗi Tool Nội bộ (`ToolError` — `src/agentic/tools/shared/contract.py`)

Khi một công cụ gặp sự cố (quá thời gian chờ, dữ liệu ngoài miền hợp lệ, không tìm thấy POI, hoặc dịch vụ ngoài lỗi), nó ném `ToolError` và xuất ra cấu trúc chuẩn:

```json
{
  "status": "error",
  "code": "timeout",
  "message": "The requested operation could not be completed",
  "retryable": true,
  "source": "open-meteo"
}
```
- `code` thuộc tập `ToolErrorCode`: `"timeout" | "unavailable" | "not_found" | "invalid_data" | "permission_denied" | "conflict" | "approval_required"`.
- Mọi lời gọi HTTP ra ngoài đều đặt timeout `10 giây` và retry tối đa `1 lần` cho lỗi tạm thời (`timeout`, `429`, `5xx`), tôn trọng header `Retry-After` nếu có.

### 4.2. Hợp đồng Công cụ Thời tiết (`get_weather_forecast`)

Định nghĩa tại `apps/backend/src/agentic/tools/get_weather_forecast/contract.py`:

- **Đầu vào từ Model (`WeatherForecastArguments`):**
  ```json
  {
    "date": "2026-11-20"
  }
  ```
- **Đầu vào Nội bộ sau khi gắn Context (`WeatherForecastRequest`):**
  - Bổ sung `destination_id: "da-lat" | "nha-trang"`. Tọa độ truy vấn được lấy từ tâm công khai của điểm đến trong `DestinationRegistry`, tuyệt đối không gửi tọa độ cá nhân của du khách.
- **Đầu ra Hợp lệ (`WeatherForecastOutput`):**
  - `destination_id`: `"da-lat" | "nha-trang"`
  - `date`: `date`
  - `status`: `"available"`
  - `source`: `"open-meteo"`
  - `source_url`: `"https://api.open-meteo.com/v1/forecast"`
  - `fetched_at`: `datetime`
  - `cache_at`: `datetime | None` (TTL bộ nhớ đệm 30 phút có khóa kèm `destination_id`)
  - `fallback_used`: `bool`
  - `hours`: Tuple gồm đúng **24 phần tử `WeatherHour`**, mỗi phần tử kiểm tra nghiêm ngặt miền giá trị vật lý:
    - `time`: `datetime`
    - `temperature_c`: `float` trong đoạn `[-30.0, 45.0]` (chặn các giá trị phi lý như `48°C` ở Đà Lạt)
    - `precipitation_mm`: `float` trong đoạn `[0.0, 500.0]` (chặn số âm như `-1`)
    - `weather_code`: `int` trong đoạn `[0, 99]` (chặn chuỗi lạ như `"unknown-storm"`)

### 4.3. Hợp đồng Công cụ Tìm kiếm Địa điểm (`search_poi`)

Định nghĩa tại `apps/backend/src/agentic/tools/search_poi/contract.py`:

- **Đầu vào từ Model (`SearchPoiArguments`):**
  ```json
  {
    "query": "cà phê thiên nhiên",
    "category": "sightseeing",
    "tags": ["nature", "photography"],
    "limit": 10
  }
  ```
  *(Ràng buộc: `query` tối đa 200 ký tự, `category` tối đa 50 ký tự, `tags` tối đa 20 thẻ, `limit` từ `1` đến `30`).*
- **Đầu vào Nội bộ (`SearchPoiRequest`):**
  - Bổ sung `destination_id` từ context. Chỉ tìm trong tệp `pois.yaml` của đúng `destination_id` đó.
- **Đầu ra Hợp lệ (`SearchPoiOutput`):**
  - `destination_id`: `"da-lat" | "nha-trang"`
  - `items`: Tuple các đối tượng `PoiSummary`, mỗi phần tử gồm:
    - `destination_id`: khớp tuyệt đối với điểm đến của phiên chạy
    - `poi_id`: chuỗi có tiền tố namespace (ví dụ `"da-lat:poi:thac-datanla"`)
    - `name_vi`, `name_en`, `category`
    - `opening_hours`: `str | None` và `opening_hours_status`: `"verified" | "unverified"`
    - `ticket_price_vnd`: `int >= 0 | None` và `price_status`: `"verified" | "unverified"` (giá `0` là miễn phí đã xác minh; `null` là chưa có dữ liệu giá)
    - `avg_visit_minutes`: `int >= 1 | None`
    - `tags`: `tuple[str, ...]`
    - `source_url`: `HttpUrl`
    - `license`: `str`
    - `verified_at`: `date | None`

### 4.4. Ma trận Tổng hợp Các Công cụ Tác tử

| Tên công cụ | Đầu vào chính | Đầu ra chính | Quyền & Xử lý lỗi |
| --- | --- | --- | --- |
| `search_poi` | `destination_id`, `query`, `category`, `tags`, `limit` | `SearchPoiOutput` (`PoiSummary[]`) | Chỉ đọc; lọc cứng theo `destination_id`; không trả POI khác địa điểm. |
| `get_poi` | `destination_id`, `poi_id` | Chi tiết POI + nguồn/giấy phép | Chỉ đọc; `poi_id` khác địa điểm trả `not_found`. |
| `get_opening_hours` | `destination_id`, `poi_id`, `date` | Khung giờ mở cửa, `opening_hours_status`, `source_url` | Chỉ đọc; thiếu giờ trả `null` + `unverified`. |
| `get_weather_forecast` | `destination_id`, `date` | `WeatherForecastOutput` (24 giờ) | Gọi Open-Meteo / mock; kiểm tra miền giá trị; lỗi trả `ToolError(code="unavailable"\|"timeout")`. |
| `get_travel_time` | `destination_id`, `from_poi_id`, `to_poi_id`, `mode` | `travel_minutes`, `distance_m`, `source`, `cache_at` | Gọi openrouteservice; lỗi dùng `travel_matrix.json` cache 7 ngày kèm nhãn `cache_at`. |
| `check_restricted_area` | `destination_id`, `poi_id` hoặc tọa độ POI | `status` (`active`\|`inactive`\|`unknown`), mức cảnh báo, `source_url`, `effective_until` | Chỉ chặn lịch khi `status="active"` và còn hạn; `candidate_hazard_fixture` trả `unknown`. |
| `retrieve_knowledge` | `destination_id`, `query`, `poi_id?`, `limit` | Danh sách đoạn `chunk_id`, `doc_id`, `section`, `source_url`, `text` | Nhúng bằng `gemini-embedding-2` (768d), lọc bắt buộc `destination_id` trên Qdrant Cloud. |
| `search_availability` | `destination_id`, loại dịch vụ, ngày, số khách | Danh sách `option_id`, `price_vnd`, chính sách hủy (`synthetic: true`) | Chỉ gọi dịch vụ mock (`/mock/booking/search`). |
| `hold_booking` | `destination_id`, `option_id`, `idempotency_key` | `hold_id` (`hold:<option_id>`), `status: "held"`, hạn giữ chỗ | Ghi vào mock (`/mock/booking/hold`); kiểm tra prefix `option_id` khớp `destination_id`. |
| `confirm_booking` | `hold_id`, `approval_id`, `idempotency_key` | `booking_id`, `status: "confirmed"`, `approval_id` | Bắt buộc kiểm tra và tiêu thụ nguyên tử `approval_records` trước khi gọi `/mock/booking/confirm`. |
| `cancel_booking` | `booking_id`, `approval_id`, `idempotency_key` | `booking_id`, `status: "cancelled"`, `approval_id` | Bắt buộc kiểm tra `approval_records` (`action="cancel"`) trước khi gọi `/mock/booking/cancel`. |
| `memory_read` / `memory_write` | `user_id` từ `AuthenticatedRunContext`, `destination_id?` | Danh sách `MemoryItem` còn hạn / kết quả lưu | Tách biệt tuyệt đối theo `user_id`; `sensitive` bắt buộc có `consent_at`; reviewers không có `memory_write`. |

---

## 5. Cổng Phê duyệt Đặt chỗ Giả lập (Human Approval Gate)

1. **Hiển thị & Yêu cầu Xác nhận:** UI hiển thị rõ `hold_id`, tên dịch vụ giả lập, `displayed_price_vnd`, chính sách hủy, tổng chi phí dự kiến và ngân sách còn lại.
2. **Phát hành Token Dùng một lần (`approval_records`):** Khi người dùng bấm nút xác nhận, backend tạo bản ghi `approval_records` ở trạng thái `pending` với thời hạn **10 phút**, gắn chặt vào `(trip_id, user_id, destination_id)`, `action` (`confirm` hoặc `cancel`), `hold_id`/`booking_id`, `displayed_price_vnd` và `idempotency_key`.
3. **Tiêu thụ Nguyên tử:** Khi thực thi `confirm_booking` hoặc `cancel_booking`, server chạy lệnh `UPDATE approval_records SET status = 'consumed', used_at = NOW() WHERE ...` kiểm tra đồng thời chủ sở hữu, hạn hiệu lực và mức giá. Nếu giá dịch vụ đã thay đổi hoặc token đã dùng/hết hạn, server trả lỗi `409 Conflict` / `403 Forbidden` và không gọi mock booking.

---

## 6. Hợp đồng Skill Khai báo (`skills/`)

- Mỗi skill là một gói khai báo gồm `SKILL.md` và `contract.json` nằm trong thư mục `skills/<skill_name>/` (hiện có `skills/itinerary-planning/contract.json` phiên bản `1.0.0`).
- `SkillRegistry` (`apps/backend/src/agentic/skills/registry.py`) chỉ nạp các skill nằm trong danh sách cho phép (allowlist), kiểm tra phiên bản, danh sách `allowed_tools` (`search_poi`, `get_weather_forecast`) và JSON Schema của đầu vào/đầu ra.
- Skill tuyệt đối không chứa mã thực thi tùy ý và không được phép yêu cầu bất kỳ tool nào nằm ngoài quyền của workflow đang gọi. Mọi lần kích hoạt skill đều được ghi vào `trace_events` với `event_type = "skill_call"`, `skill_name` và `skill_version`.
