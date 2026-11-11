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
- Integration trên schema shared-dev **chưa chạy qua setup**: kết nối tới
  PostgreSQL bị từ chối xác thực cho role test. Cần sửa cấu hình
  `TEST_DATABASE_URL` của môi trường test rồi chạy lại lệnh integration trên.
  Chưa đánh dấu checklist PS1.2.6 hoàn thành khi chưa có kết quả DB.
- Mục liên kết `agent_session_id` qua API và `messages` trong kế hoạch còn chờ
  API hội thoại thuộc P1.3. Bài demo B không giả lập một endpoint hội thoại.
