# P2.1 — Dữ liệu theo địa điểm, tool và UC-02

**Mục tiêu:** Hoàn thiện dữ liệu nền, tool weather/routing và planner UC-02 tạo lịch trình nhiều ngày qua validator deterministic.

**Thời lượng dự kiến:** Tuần 1 của P2.

**Chủ trì:** Thái (UC-02/validator), Nhân (dữ liệu), Minh (tool gateway), Khánh (bản đồ/eval).

**Phụ thuộc:** P1.2 và P1.3 đã hoàn thành; contract `TripProfile`, `Itinerary`, `Slot`, auth/session và tool error đã khóa.

## Kế hoạch triển khai theo dependency

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Application API | Trip list/detail và tạo itinerary bằng FastAPI, DTO và `trip_states` | Endpoint/OpenAPI gọi được trước khi FE tích hợp |
| Agentic/LangGraph | Tool gateway, itinerary graph, planner loop và trace | Graph trả kết quả qua cùng itinerary service/DTO của API |
| Frontend | Timeline, chi phí, violation và bản đồ qua planner API thật | Bắt đầu sau khi endpoint itinerary gọi được |
| Data/Infrastructure | Hoàn tất dữ liệu, vùng, source inventory và routing cache cho hai địa điểm | Data version cố định trước eval |
| QA/API Integration | Validator test, tool fault injection, contract test và UC-02 eval | Chạy mỗi khi rule/contract đổi |

## PS2.1.1 — Hoàn thiện dữ liệu Đà Lạt và Nha Trang

- [x] Thu thập cho mỗi địa điểm ít nhất 30 POI gồm tham quan, ăn uống và lưu trú.
- [ ] Ghi đủ `destination_id`, ID có namespace, tên Việt/Anh, loại, tọa độ POI công khai, giờ mở cửa, giá, thời lượng, tag, nguồn, license và ngày kiểm tra.
- [x] Giữ giờ/giá chưa xác minh là `null` kèm trạng thái, không điền ước đoán.
- [ ] Lập inventory nguồn và giấy phép; đưa link chết hoặc license chưa rõ vào danh sách cần xử lý.
- [ ] Đối chiếu từng trường dễ thay đổi như giờ mở cửa/giá với nguồn trực tiếp; không dùng blog tổng hợp làm nguồn duy nhất nếu có nguồn chính thức.
- [ ] Ghi người thu thập và người review; kiểm chéo ít nhất toàn bộ record có giá/giờ và một mẫu các record còn lại.
- [ ] Chạy kiểm tra link, schema và số lượng theo category trước khi gắn data version cho P2.1.
- [ ] Mỗi địa điểm có ít nhất 5 vùng hạn chế/nguy hiểm có nguồn; fixture lịch sử Đà Lạt theo D-11 giữ `status=inactive`, Nha Trang dùng bộ nguồn riêng.
- [x] Chỉ thêm vùng `active` runtime khi có nguồn chính thức, geometry và thời hạn còn hiệu lực.
- [ ] Viết validator dữ liệu phát hiện ID trùng, trường bắt buộc thiếu, giá âm, nguồn thiếu và geometry không hợp lệ.
- [x] Tạo travel matrix/cache có `destination_id`, `from_poi_id`, `to_poi_id`, mode, phút, mét, nguồn và thời điểm tính; hai POI phải cùng địa điểm. Matrix phủ các POI demo có route ORS xác minh được; cặp khác gọi ORS trực tiếp.

## PS2.1.2 — Backend: hoàn thiện tool gateway

- [x] Triển khai `search_poi`, `get_poi`, `get_opening_hours` và `check_restricted_area` từ dữ liệu trong repo; mọi input bắt buộc có `destination_id`.
- [x] Triển khai tool `get_weather_forecast` bằng Open-Meteo client với allowlist, timeout 10 giây, retry một lần và cache 30 phút.
- [x] Triển khai tool `get_travel_time` bằng openrouteservice client với secret phía server, timeout 10 giây, retry một lần và fallback travel matrix/cache 7 ngày.
- [x] Trả `unavailable` khi không có cache hợp lệ; không dùng thời tiết đẹp hoặc thời gian di chuyển giả làm fallback.
- [x] Kiểm miền giá trị weather và đánh dấu dữ liệu bất thường.
- [x] Ghi nguồn, thời điểm lấy, trạng thái cache và fallback vào output/trace.
- [x] Đưa `destination_id` vào cache key và từ chối POI/vùng hạn chế không thuộc địa điểm của trip.
- [x] Thêm test success, timeout, `429`, cache hit, cache stale, invalid data và not found cho từng tool liên quan.

Kiểm chứng PS2.1.2: unit tests offline, Ruff format/lint, mypy, secret scan. Fallback routing đọc matrix ORS thật của hai điểm đến và kiểm thời hạn 7 ngày. Restriction fixture hiện chỉ có pin địa danh nên trả `unknown`; tool hỗ trợ `active` khi có nguồn chính thức, hình học và hiệu lực đã duyệt theo D-11.

## PS2.1.3 — Backend: viết validator lịch trình

- [x] Viết test slot chồng nhau và thiếu thời gian di chuyển.
- [x] Viết test slot ngoài giờ mở cửa và giờ mở cửa chưa xác minh.
- [x] Viết test pace: relaxed 6 giờ/4 km, moderate 8 giờ/7 km, packed 10 giờ/10 km.
- [x] Viết test quãng đường chưa có route phải tạo `walking_distance_unverified`, không được cộng 0.
- [x] Viết test ngân sách vượt mức và khoản có giá `null` làm dự toán chưa đầy đủ.
- [x] Viết test mưa ≥10 mm trong 3 giờ hoặc sấm dông chặn hoạt động ngoài trời dài hơn 2 giờ.
- [x] Viết test vùng `active` bị chặn, vùng `inactive` không bị chặn và vùng `unknown` không được gọi là an toàn.
- [x] Viết test itinerary có POI sai namespace hoặc khác `destination_id` bị chặn.
- [x] Trả violation có rule, severity và slot reference ổn định để planner/UI sử dụng.

## PS2.1.4 — Backend: hoàn thiện skill, planner và API

**Application API:**

- [x] Tạo `GET /api/trips`, `GET /api/trips/{trip_id}` và endpoint tạo itinerary; luôn lọc `trip_states.user_id` và `destination_id`.
- [x] Response trip/detail chỉ trả DTO cần cho mobile, không trả `state_json` thô hoặc SQLAlchemy model.
- [x] Dùng `version` khi cập nhật itinerary và trả `409` nếu client dùng state cũ.

**Agentic/LangGraph:**

- [x] Định nghĩa `CreateItineraryRequest`, `ItineraryResponse`, `SlotResponse`, `ViolationResponse` và progress event DTO; không nhận/trả `user_id`.
- [x] Tạo itinerary graph trong `apps/backend/src/agentic/workflows/` với các node chọn POI → lấy dữ kiện → lập lịch → validate → sửa; graph dùng service/tool hiện có, không truy cập database hoặc provider theo đường riêng.
- [x] Hoàn thiện contract `itinerary-planning` theo đúng input/output, tool cho phép, giới hạn vòng và final check.
- [x] Lọc POI trước hết theo `destination_id`, sau đó theo sở thích, tuổi, mobility, memory đã được phép và vùng hạn chế.
- [x] Gọi tool để lấy weather, opening hours, travel time và giá có nguồn.
- [x] Sinh `Itinerary` theo schema, không thay `null` bằng giá trị đoán.
- [x] Chạy validator bằng mã sau mỗi bản nháp.
- [x] Cho planner sửa tối đa bốn vòng và ghi trace tool → itinerary version → violation → sửa.
- [x] Khi hết vòng, trả bản tốt nhất cùng violation còn lại và không gắn nhãn hợp lệ.
- [x] Thêm unit/integration test cho planner loop, giới hạn vòng và model/tool failure.
- [x] Tạo endpoint lập lịch nhận `TripProfile` hợp lệ và trả progress + `Itinerary` theo OpenAPI.
- [x] Phát OpenAPI UC-02 và chạy contract test cho DTO trước khi frontend tích hợp.
- [x] Trả `destination_id` trong itinerary/progress và không cho client thay địa điểm của trip đã tạo.
- [x] Tách progress event khỏi final response để FE hiển thị tiến trình mà không tự suy diễn trạng thái.
- [x] Thêm integration test FastAPI → itinerary graph → `trip_states` → response, gồm success, hết bốn vòng, stale `version`, cross-user và tool unavailable.

> Tiến độ 13/11/2026 (PS2.1.4): đã hoàn thiện skill `itinerary-planning` với 6 tool đọc (`search_poi`, `get_poi`, `get_opening_hours`, `check_restricted_area`, `get_weather_forecast`, `get_travel_time`), `gather_facts` gọi lọc sở thích + `check_restricted_area` + `get_opening_hours`, sửa lỗi lệch +7h cho chuỗi giờ `Z` ở `enrich_slots`, ghi trace `validator_run` ở `validate_draft`, bổ sung `SlotResponse`/`ViolationResponse`/`ItineraryProgressEvent`, lọc `destination_id` ở `GET /api/trips`, trích trường an toàn từ `state_json` ở `GET /api/trips/{trip_id}`, và hoàn tất bộ test tích hợp `tests/integration/test_itinerary_api.py`. Chưa xong: eval UC-02.

## PS2.1.5 — Frontend: tích hợp lịch trình và bản đồ với API thật

- [X] Tạo màn hình lịch trình theo ngày và slot. Bằng chứng: `apps/mobile/src/features/trip/screens/ItineraryResultScreen.tsx`; component coverage tại `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [X] Hiển thị nguồn, thời điểm kiểm, chi phí, thời gian di chuyển và nhãn chưa xác minh. Bằng chứng: `TimelineSlotCard.tsx`, `TransitPill.tsx`, `CostSummaryCard.tsx`; component coverage tại `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [X] Hiển thị tổng chi đã biết và trạng thái dự toán chưa đầy đủ khi có giá `null`. Bằng chứng: `CostSummaryCard` trong `ItineraryResultScreen.tsx`; kiểm thử tại `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [X] Hiển thị violation còn lại theo slot bằng ngôn ngữ dễ hiểu. Bằng chứng: `ViolationBanner` và `TimelineSlotCard` trong `ItineraryResultScreen.tsx`; kiểm thử tại `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [X] Hiển thị POI, thứ tự ngày và tuyến trên bản đồ; thêm attribution đúng cho OpenStreetMap/openrouteservice. Bằng chứng: `apps/mobile/src/features/trip/components/osmMapHtmlBuilder.ts` hiển thị attribution trong Leaflet map; `apps/mobile/tests/TripMapView.test.tsx` và `apps/mobile/tests/MapLeafletRouting.test.tsx` kiểm tra attribution OSM/ORS. Attribution nằm trong map WebView, không phải text bên ngoài map.
- [X] Khi routing/weather lỗi, nêu dữ liệu nào chưa xác minh và hành động tiếp theo. Bằng chứng: `WeatherAndToolBanner` trong `ItineraryResultScreen.tsx`; kiểm thử `weather_unavailable` và `route_unknown` tại `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [X] Thêm test UI cho lịch hợp lệ, lịch còn violation, dữ liệu null và lỗi tool. Bằng chứng: các scenario `valid`, `violations`, `null_prices`, `route_unknown`, `weather_unavailable`, `max_rounds_exhausted` trong `apps/mobile/tests/ItineraryResultScreen.test.tsx`.
- [ ] Chạy success, còn violation, giá `null`, route unknown, weather unavailable và planner hết bốn vòng qua planner API với fixture dữ liệu kiểm soát.
- [ ] Dùng generated type cho `Itinerary`, `Slot`, `Violation` và progress event.
- [X] Không để component bản đồ phụ thuộc trực tiếp vào response provider; chỉ nhận view model đã chuẩn hóa. Bằng chứng: `TripMapView` nhận `MapViewModel` từ `buildMapViewModel`, không nhận response provider (`apps/mobile/src/features/trip/screens/ItineraryResultScreen.tsx`, `apps/mobile/src/features/trip/models/mapViewModel.ts`).

## PS2.1.6 — API Integration: nối planner thật với mobile

- [x] Sinh lại TypeScript client sau khi contract UC-02 được khóa.
- [ ] Chạy screen timeline/bản đồ bằng generated HTTP client với fixture đã dùng cho backend/eval.
- [ ] Kiểm progress event hiển thị đúng thứ tự tool → draft → validator → replan → result.
- [ ] Kiểm lỗi weather/routing và cache stale được map đúng nhãn, nguồn và thời điểm trên UI.
- [ ] Chạy E2E UC-01 profile hợp lệ → UC-02 planner → lịch trình/bản đồ.
- [ ] Chạy contract test bảo đảm giá `null`, `validation_status` và violation không bị mất khi qua API client.

## PS2.1.7 — QA: eval UC-02

- [ ] Chuẩn bị tối thiểu 6 case bao phủ cả hai địa điểm: ngân sách thoải mái, 1,5 triệu/3 ngày, mưa lớn, đóng thứ Hai, trẻ nhỏ pace relaxed và weather timeout.
- [ ] Thêm case POI/cache chéo địa điểm và yêu cầu kết quả rò dữ liệu bằng 0.
- [ ] Thêm checker đối chiếu mọi giờ mở cửa và giá được khẳng định với tool result.
- [ ] Chạy eval và đo tỷ lệ qua validator, số vòng trung bình, fabrication, latency và token cho lịch trình 3 ngày.
- [ ] Xác nhận planner không vượt bốn vòng trong bất kỳ case nào.
- [ ] Xuất một trace UC-02 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] Mỗi địa điểm có ít nhất 30 POI, 5 vùng hạn chế/nguy hiểm hợp lệ và inventory nguồn/giấy phép.
- [x] Các tool weather/routing xử lý được timeout, retry, cache và dữ liệu bất thường.
- [ ] UC-02 chạy từ profile hợp lệ tới lịch trình trên mobile.
- [ ] Ít nhất 85% case UC-02 qua validator trong tối đa bốn vòng.
- [ ] Checker phát hiện 0 giờ/giá bịa trong output được chấp nhận.
- [ ] Không có POI, vùng hạn chế hoặc cache chéo địa điểm trong output được chấp nhận.
- [ ] Trip list/detail và itinerary endpoint chạy qua generated client; itinerary graph không tạo contract hoặc nguồn state thứ hai ngoài `trip_states`.
