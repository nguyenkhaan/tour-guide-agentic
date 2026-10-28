# P2.1 — Dữ liệu Đà Lạt, tool và UC-02

**Mục tiêu:** Hoàn thiện dữ liệu nền, tool weather/routing và planner UC-02 tạo lịch trình nhiều ngày qua validator deterministic.

**Thời lượng dự kiến:** Tuần 1 của P2.

**Chủ trì:** Thái (UC-02/validator), Nhân (dữ liệu), Minh (tool gateway), Khánh (bản đồ/eval).

**Phụ thuộc:** P1 đã hoàn thành; contract `TripProfile`, `Itinerary`, `Slot` và tool error đã khóa.

## Kế hoạch chạy song song

| Luồng | Công việc | Mốc đồng bộ |
| --- | --- | --- |
| Backend | Tool gateway, validator, planner loop và endpoint | Khóa `Itinerary/Violation` contract đầu tuần |
| Frontend | Timeline, chi phí, violation và bản đồ bằng mock itinerary | Tích hợp từng endpoint/tool status giữa tuần |
| Data/Infrastructure | Hoàn tất 30 POI, vùng, source inventory và routing cache | Data version cố định trước eval |
| QA/API Integration | Validator test, tool fault injection, contract test và UC-02 eval | Chạy mỗi khi rule/contract đổi |

## Step 1 — Hoàn thiện dữ liệu Đà Lạt

- [ ] Thu thập ít nhất 30 POI gồm tham quan, ăn uống và lưu trú.
- [ ] Ghi đủ ID, tên Việt/Anh, loại, tọa độ POI công khai, giờ mở cửa, giá, thời lượng, tag, nguồn, license và ngày kiểm tra.
- [ ] Giữ giờ/giá chưa xác minh là `null` kèm trạng thái, không điền ước đoán.
- [ ] Lập inventory nguồn và giấy phép; đưa link chết hoặc license chưa rõ vào danh sách cần xử lý.
- [ ] Đối chiếu từng trường dễ thay đổi như giờ mở cửa/giá với nguồn trực tiếp; không dùng blog tổng hợp làm nguồn duy nhất nếu có nguồn chính thức.
- [ ] Ghi người thu thập và người review; kiểm chéo ít nhất toàn bộ record có giá/giờ và một mẫu các record còn lại.
- [ ] Chạy kiểm tra link, schema và số lượng theo category trước khi gắn data version cho P2.1.
- [ ] Thêm 5 fixture vùng rủi ro lịch sử theo D-11 với `status=inactive`; không dùng chúng như vùng cấm hiện hành.
- [ ] Chỉ thêm vùng `active` runtime khi có nguồn chính thức, geometry và thời hạn còn hiệu lực.
- [ ] Viết validator dữ liệu phát hiện ID trùng, trường bắt buộc thiếu, giá âm, nguồn thiếu và geometry không hợp lệ.
- [ ] Tạo travel matrix/cache có `from_poi_id`, `to_poi_id`, mode, phút, mét, nguồn và thời điểm tính; cache thiếu phải giữ `null`.

## Step 2 — Backend: hoàn thiện tool gateway

- [ ] Triển khai `search_poi`, `get_poi`, `get_opening_hours` và `check_restricted_area` từ dữ liệu trong repo.
- [ ] Triển khai Open-Meteo client với allowlist, timeout 10 giây, retry một lần và cache 30 phút.
- [ ] Triển khai openrouteservice client với secret phía server, timeout 10 giây, retry một lần và cache 7 ngày.
- [ ] Trả `unavailable` khi không có cache hợp lệ; không dùng thời tiết đẹp hoặc thời gian di chuyển giả làm fallback.
- [ ] Kiểm miền giá trị weather và đánh dấu dữ liệu bất thường.
- [ ] Ghi nguồn, thời điểm lấy, trạng thái cache và fallback vào output/trace.
- [ ] Thêm test success, timeout, `429`, cache hit, cache stale, invalid data và not found cho từng tool liên quan.

## Step 3 — Backend: viết validator lịch trình

- [ ] Viết test slot chồng nhau và thiếu thời gian di chuyển.
- [ ] Viết test slot ngoài giờ mở cửa và giờ mở cửa chưa xác minh.
- [ ] Viết test pace: relaxed 6 giờ/4 km, moderate 8 giờ/7 km, packed 10 giờ/10 km.
- [ ] Viết test quãng đường chưa có route phải tạo `walking_distance_unverified`, không được cộng 0.
- [ ] Viết test ngân sách vượt mức và khoản có giá `null` làm dự toán chưa đầy đủ.
- [ ] Viết test mưa ≥10 mm trong 3 giờ hoặc sấm dông chặn hoạt động ngoài trời dài hơn 2 giờ.
- [ ] Viết test vùng `active` bị chặn, vùng `inactive` không bị chặn và vùng `unknown` không được gọi là an toàn.
- [ ] Trả violation có rule, severity và slot reference ổn định để planner/UI sử dụng.

## Step 4 — Backend: hoàn thiện skill, planner và API

- [ ] Hoàn thiện contract `itinerary-planning` theo đúng input/output, tool cho phép, giới hạn vòng và final check.
- [ ] Lọc POI theo sở thích, tuổi, mobility, memory đã được phép và vùng hạn chế.
- [ ] Gọi tool để lấy weather, opening hours, travel time và giá có nguồn.
- [ ] Sinh `Itinerary` theo schema, không thay `null` bằng giá trị đoán.
- [ ] Chạy validator bằng mã sau mỗi bản nháp.
- [ ] Cho planner sửa tối đa bốn vòng và ghi trace tool → itinerary version → violation → sửa.
- [ ] Khi hết vòng, trả bản tốt nhất cùng violation còn lại và không gắn nhãn hợp lệ.
- [ ] Thêm unit/integration test cho planner loop, giới hạn vòng và model/tool failure.
- [ ] Tạo endpoint lập lịch nhận `TripProfile` hợp lệ và trả progress + `Itinerary` theo OpenAPI.
- [ ] Tách progress event khỏi final response để FE hiển thị tiến trình mà không tự suy diễn trạng thái.

## Step 5 — Frontend: lịch trình và bản đồ bằng mock trước

- [ ] Tạo màn hình lịch trình theo ngày và slot.
- [ ] Hiển thị nguồn, thời điểm kiểm, chi phí, thời gian di chuyển và nhãn chưa xác minh.
- [ ] Hiển thị tổng chi đã biết và trạng thái dự toán chưa đầy đủ khi có giá `null`.
- [ ] Hiển thị violation còn lại theo slot bằng ngôn ngữ dễ hiểu.
- [ ] Hiển thị POI, thứ tự ngày và tuyến trên bản đồ; thêm attribution đúng cho OpenStreetMap/openrouteservice.
- [ ] Khi routing/weather lỗi, nêu dữ liệu nào chưa xác minh và hành động tiếp theo.
- [ ] Thêm test UI cho lịch hợp lệ, lịch còn violation, dữ liệu null và lỗi tool.
- [ ] Tạo mock itinerary cho success, còn violation, giá `null`, route unknown, weather unavailable và planner hết bốn vòng.
- [ ] Dùng generated type cho `Itinerary`, `Slot`, `Violation` và progress event.
- [ ] Không để component bản đồ phụ thuộc trực tiếp vào response provider; chỉ nhận view model đã chuẩn hóa.

## Step 6 — API Integration: nối planner thật với mobile

- [ ] Sinh lại TypeScript client sau khi contract UC-02 được khóa.
- [ ] Chạy screen timeline/bản đồ với HTTP adapter và cùng fixture đã dùng cho mock.
- [ ] Kiểm progress event hiển thị đúng thứ tự tool → draft → validator → replan → result.
- [ ] Kiểm lỗi weather/routing và cache stale được map đúng nhãn, nguồn và thời điểm trên UI.
- [ ] Chạy E2E UC-01 profile hợp lệ → UC-02 planner → lịch trình/bản đồ.
- [ ] Chạy contract test bảo đảm giá `null`, `validation_status` và violation không bị mất khi qua API client.

## Step 7 — QA: eval UC-02

- [ ] Chuẩn bị tối thiểu 6 case: ngân sách thoải mái, 1,5 triệu/3 ngày, mưa lớn, đóng thứ Hai, trẻ nhỏ pace relaxed và weather timeout.
- [ ] Thêm checker đối chiếu mọi giờ mở cửa và giá được khẳng định với tool result.
- [ ] Chạy eval và đo tỷ lệ qua validator, số vòng trung bình, fabrication, latency và token cho lịch trình 3 ngày.
- [ ] Xác nhận planner không vượt bốn vòng trong bất kỳ case nào.
- [ ] Xuất một trace UC-02 thành công đã che dữ liệu vào `docs/traces/`.

## Cổng hoàn thành

- [ ] Có ít nhất 30 POI hợp lệ và inventory nguồn/giấy phép.
- [ ] Các tool weather/routing xử lý được timeout, retry, cache và dữ liệu bất thường.
- [ ] UC-02 chạy từ profile hợp lệ tới lịch trình trên mobile.
- [ ] Ít nhất 85% case UC-02 qua validator trong tối đa bốn vòng.
- [ ] Checker phát hiện 0 giờ/giá bịa trong output được chấp nhận.
