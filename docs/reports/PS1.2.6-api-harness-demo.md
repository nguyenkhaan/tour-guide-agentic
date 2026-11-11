# PS1.2.6 — Backend API → harness demo

## Luồng kiểm chứng

`tests/integration/test_trip_profile_api.py` tạo `TripProfile` có route `plan` bằng
`POST /api/trips` với JWT thử nghiệm, lấy `run_id`, `trip_id` và `destination_id`
từ response, rồi chạy LangGraph harness trong context của chính trip đó. Test
dùng POI fixture có namespace của destination, skill allowlist
`itinerary-planning`, model giả lập có structured output và Open-Meteo giả lập.
Kết quả được gắn `requires_planner_validation`: đây là dữ liệu kỹ thuật sơ bộ,
chưa phải lịch trình UC-02 qua validator.

Trace trong cùng `run_id`/`trip_id` ghi route/model UC-01, node và edge của
harness, skill kèm tên/version, `search_poi`, `get_weather_forecast`, và event
`harness_result` thành công hoặc lỗi. Test thứ hai gây timeout weather rồi đọc
lại `trip_states` để kiểm profile/version đã commit còn nguyên. Cả hai điểm đến
được chạy với một weather tool chung để kiểm cache tách theo destination;
POI ID chỉ được nhận từ namespace của trip.

Chạy từ `apps/backend`:

```powershell
.venv-test\Scripts\python.exe -m unittest tests.test_agentic_harness_graph -v
.venv-test\Scripts\python.exe -m unittest tests.integration.test_trip_profile_api.TripProfileApiIntegrationTests.test_api_profile_drives_harness_with_destination_fixture_and_trace tests.integration.test_trip_profile_api.TripProfileApiIntegrationTests.test_harness_weather_timeout_preserves_api_profile -v
```

## Bằng chứng ngày 12/11/2026

- Unit harness dùng POI fixture thật của `da-lat` và `nha-trang`: 4/4 pass.
- Toàn bộ unit backend trong danh sách CI: 177/177 pass; Ruff format, Ruff lint,
  mypy pass.
- Hai integration test API → harness và timeout: 2/2 pass. Toàn bộ module
  `tests.integration.test_trip_profile_api`: 8/8 pass trên `integration_test`.
- Môi trường test ban đầu có mật khẩu role `app_test_role` lệch
  `TEST_DATABASE_URL`. Đã đồng bộ role với URL và xác minh kết nối trả đúng
  `(app_test_role, integration_test)`. Sau đó phát hiện migration `0002` cũ
  được áp dụng sau `0005` trên schema test, bật lại bốn policy RLS cũ. Đã bỏ
  policy và tắt RLS **chỉ trên `integration_test`** theo D-18/`0005`; schema
  `public` không bị thay đổi.
- Mục liên kết `agent_session_id` qua API và `messages` trong PS1.2.6 còn mở.
  PS1.2.3 đã yêu cầu API session/message tối thiểu và lưu user/assistant message
  cùng `run_id`; PS1.3.4 sở hữu API hội thoại đầy đủ. Bài demo B không giả lập
  endpoint hội thoại hoặc coi mục này là đã kiểm chứng.
