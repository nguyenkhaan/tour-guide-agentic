# PS1.1.7 — Harness tối thiểu

Ngày kiểm chứng: 07-11-2026. Issue dùng mã PS1.1.7; cùng nội dung này nằm tại mục PS1.1.8 của plan P1.1 hiện hành. Không đổi số các task khác.

## Phạm vi bàn giao

- Gemini REST client D-03, timeout 10 giây, retry tối đa một lần, JSON Schema/Pydantic, usage provider và lỗi an toàn. Secret chỉ từ môi trường backend.
- Tool registry cố định hai tool đọc, input/output schema, actor permissions và kiểm destination theo run. Tool ngoài allowlist, booking/write và skill ngoài allowlist bị từ chối.
- DestinationRegistry đọc manifest thật; kiểm schema, timezone, bounds, namespace thư mục và đường dẫn nằm trong `data/`. Catalog chỉ trả manifest bật qua DTO công khai và envelope lỗi `503`.
- Search POI từ seed, lọc query/category/tags/limit, kiểm namespace từng record và giữ giá/giờ chưa xác minh là `null`.
- Open-Meteo HTTPS thật, tọa độ công khai từ manifest, kiểm đủ 24 giờ/ngày, đơn vị, mã WMO, miền giá trị, cache 30 phút theo destination/data version/ngày. Không có mock fallback trong client thật.
- Skill registry và contract `itinerary-planning` 1.0.0 có đủ các phần bắt buộc; checker từ chối nội dung thực thi và file ngoài contract.
- Harness ghi tool/skill/model events cùng run/trip/destination; chỉ ghi metadata có schema. Raw arguments, prompt, output, exception, health, approval và tọa độ không được đưa vào event.
- Trace sink dùng request session, ràng trip/owner/destination trong câu INSERT, retention 14 ngày và không tự commit. Không thêm bảng hoặc sửa schema storage.
- OpenAPI và TypeScript được sinh bằng generator hiện có; không sửa mobile UI hoặc generated files bằng tay.

## Bằng chứng kiểm thử

Backend: **42 tests pass**, gồm 15 test cũ và 27 test harness mới. Mobile: **5 component tests pass**, **1 integration test pass** với FastAPI local. Backend chạy bằng lệnh unittest trong D-12 với Python 3.12; mobile dùng Bun 1.3.14 và lockfile hiện có. Thêm duy nhất dependency `tzdata` để đọc IANA timezone trên Windows; các dependency cũ giữ phiên bản khóa.

Các nhóm kiểm thử mới: manifest bật/tắt/lỗi/path escape; catalog DTO/OpenAPI; search seed/nguồn/null/namespace; từ chối tool/skill ngoài allowlist và quyền reviewer; timeout/retry/429/Retry-After/redirect/host allowlist; cache hit/expiry/isolation; forecast bất thường/thiếu giờ; schema Gemini/secret header/usage; trace không chứa dữ liệu đầu vào nhạy cảm; câu ghi trace ràng owner/destination/retention.

Hai eval hiện có vẫn pass: `weather-da-lat-success-v1` và `weather-nha-trang-anomalous-v1`. Không sửa runner, fixture, gold answer hoặc mock service của task QA/Data.

OpenAPI/TypeScript sinh lại cho hash không đổi; `git diff --check` không báo lỗi whitespace. Secret scanner hiện có không phát hiện file thuộc thay đổi harness, nhưng toàn repo vẫn báo hai false positive có sẵn: `apps/backend/tests/test_app.py:59` (`token = jwt.encode(...)`) và `apps/mobile/src/api/client/http.ts:44` (`token = options.getAccessToken?.()`). Cả hai là biểu thức gọi hàm, không phải credential literal; các file này không được chỉnh sửa trong task harness.

Test smoke mới chạy cả `da-lat` và `nha-trang`: `search_poi → get_weather_forecast → itinerary-planning → model`, dùng HTTP transport synthetic. File `docs/traces/PS1.1.7-harness-synthetic.jsonl` là event được xuất từ chính lượt smoke; mỗi dòng có `synthetic=true`. Usage trong trace này là số liệu fixture, không phải usage/chi phí cloud thật.

## Giới hạn kiểm chứng

Smoke Open-Meteo live qua chính `WeatherForecast` và `ProviderHttpClient` đã thành công: `status=available`, `source=open-meteo`, đủ 24 giờ. Chỉ gửi tọa độ công khai trong manifest, chỉ in trạng thái/số giờ; không lưu tọa độ hoặc payload forecast vào báo cáo.

Chưa kiểm chứng Gemini hoặc Supabase live. Test database sink kiểm SQL/parameters và hành vi khi insert không được phép bằng session giả; không thay thế integration test trên database đã migration. Repo hiện chưa có schema/session implementation cho trace; factory sẵn sàng nối với phần infrastructure, lỗi persistence sẽ được truyền ra thay vì mất trace âm thầm.

Skill P1 chỉ chuẩn bị facts, không khẳng định lịch trình hợp lệ hoặc hoàn thành UC-02. Không thay ngưỡng eval, permissions đã chốt, model/provider, dữ liệu nguồn, schema storage, retention hoặc phạm vi sản phẩm. Catalog phản ánh cờ enabled có sẵn, không chứng nhận dữ liệu đã qua cổng công bố D-14. Booking approval/mock nằm ngoài thay đổi này.

Provider contract tham chiếu: [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output), [Open-Meteo forecast](https://open-meteo.com/en/docs).
