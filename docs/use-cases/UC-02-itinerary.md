# UC-02 — Lịch trình nhiều ngày có validator

**Đầu vào:** `TripProfile` hợp lệ. **Đầu ra:** `Itinerary`, `validation_status`, danh sách vi phạm còn lại và trace từng vòng. Skill `itinerary-planning` là bắt buộc.

## Luồng

1. Lọc POI theo `destination_id`, sở thích, tuổi, khả năng di chuyển, sở thích đã cho phép dùng và vùng hạn chế.
2. Lấy weather, giờ mở cửa, travel time và giá qua tool có nguồn. Routing lỗi dùng cache; weather lỗi ghi “không có dự báo”.
3. Xếp slot theo ngày/giờ, ghi `poi_id`, khoảng thời gian, travel minutes, `cost_vnd` hoặc `null`, `cost_source` và ghi chú.
4. Validator bằng mã trả vi phạm theo slot và rule; planner sửa tối đa bốn vòng. Hết vòng, trả bản tốt nhất cùng vi phạm còn lại, không gọi là lịch trình hợp lệ.
5. Chạy UC-06 review; kết quả reviewer không thay thế validator.

## Rule validator tối thiểu

| Rule | Cách kiểm |
| --- | --- |
| Giờ và di chuyển | Slot không chồng nhau; khoảng cách giữa slot đủ travel minutes |
| Giờ mở cửa | Slot nằm trong giờ xác minh; thiếu giờ → nhãn chưa xác minh, không nói chắc là mở |
| Pace | `relaxed` ≤6 giờ/4 km; `moderate` ≤8 giờ/7 km; `packed` ≤10 giờ/10 km theo [D-07](../product/decisions.md#d-07--pace-dùng-chung-cho-validator-và-eval) |
| Ngân sách | Tổng khoản có giá ≤ ngân sách; khoản thiếu giá hiện rõ và kết quả ngân sách là chưa xác định đầy đủ |
| Mưa lớn | Không xếp hoạt động ngoài trời dài >2 giờ khi slot có ≥10 mm mưa trong cửa sổ 3 giờ hoặc weather code sấm dông |
| Vùng hạn chế | Không slot nào nằm trong vùng `active` còn hiệu lực; `unknown` không được gọi là an toàn |

## Điều kiện chấp nhận

- ≥85% lịch trình eval qua toàn bộ validator trong tối đa bốn vòng.
- 0 giờ/giá bịa theo checker đối chiếu tool result; dữ liệu thiếu có nhãn.
- Tool có schema, timeout 10 giây và tối đa một retry; fallback được kiểm bằng lỗi bơm vào.
- Trace gồm tool → lịch trình → vi phạm → sửa cho từng vòng.
- 0 POI, vùng hạn chế hoặc cache thuộc địa điểm khác; validator kiểm `destination_id` và namespace ID.
- Báo cáo latency và token cost trung bình cho lịch trình ba ngày.

## Case tối thiểu

Ba ngày ngân sách thoải mái; ba ngày 1,5 triệu; mưa lớn; POI đóng thứ Hai; gia đình trẻ nhỏ pace relaxed; weather timeout. Bộ case có cả Đà Lạt và Nha Trang, thêm case cố ý đưa POI sai địa điểm để kiểm hệ thống từ chối.

## Lỗi và phụ thuộc

UC phụ thuộc `TripProfile` hợp lệ từ UC-01, destination registry/manifest, dữ liệu POI cùng `destination_id`, weather/routing tool, validator bằng mã và reviewer UC-06. Weather unavailable phải ghi “không có dự báo”; routing unavailable chỉ dùng cache còn hợp lệ, nếu không có thì trả trạng thái chưa thể xác minh. Registry, manifest hoặc dữ liệu địa điểm không sẵn sàng thì trả `unavailable`, không tạo lịch trình từ địa điểm khác.

Không thể chứng nhận “trong ngân sách” khi có khoản chi lớn chưa có giá; UI phải hiện trạng thái dự toán chưa đầy đủ. Cache routing cũ cũng phải hiện nguồn và thời điểm. Planner không được lấp `null` bằng suy đoán để qua validator.

API hiện có: `POST /api/trips/{trip_id}/itinerary` (D-21) nhận `expected_version`, chỉ chạy khi profile `route=plan`, trả lịch trình kèm kết quả validator và lưu vào `trip_states.state_json.itinerary`. Đọc/sửa lịch trình và progress event vẫn thuộc PS2.1.4–PS2.1.6.
