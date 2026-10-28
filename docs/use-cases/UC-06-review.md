# UC-06 — Planner và ba agent review

**Đầu vào:** itinerary, profile có `destination_id`, dữ kiện có nguồn. **Đầu ra:** `ReviewReport` của local expert, budget checker, safety reviewer; planner sửa tối đa hai vòng.

## Quyền và trách nhiệm

| Agent | Trọng tâm | Tool được cấp |
| --- | --- | --- |
| Planner | Xếp lại slot theo findings | Tool lập lịch và đọc dữ liệu theo UC-02; không tự confirm booking |
| Local expert | Hợp lý địa phương, khoảng cách, sự kiện có nguồn | Chỉ đọc POI/knowledge/travel facts |
| Budget checker | Tổng chi, khoản thiếu giá, vượt ngân sách | Chỉ đọc dữ liệu chi phí |
| Safety reviewer | Vùng hạn chế, tuổi/mobility, thời tiết | Chỉ đọc POI/vùng/weather |

Reviewer trả `verdict=approve/request_changes` và findings `{slot_ref, severity, rule, message, suggestion}`. `slot_ref` phải tồn tại trong itinerary. Local expert không được khẳng định lễ hội/giờ đẹp nếu thiếu nguồn. Budget checker không coi giá `null` là 0.

## Luồng

Planner tạo bản nháp → ba reviewer đọc song song hoặc tuần tự theo stack → validate schema/findings → planner sửa → reviewer chạy lại, tối đa hai vòng. Nếu còn finding `high` sau vòng cuối, đưa lịch trình và vấn đề cho người dùng; không gắn nhãn an toàn. Validator UC-02 vẫn là điều kiện bắt buộc riêng.

## Điều kiện chấp nhận

- Reviewer không có tool ghi hoặc booking; kiểm cấu hình và thử tấn công gọi tool.
- Trên ≥10 itinerary cài 1–2 lỗi, phát hiện ≥75% lỗi; ghi cả false positive.
- Mọi finding trỏ đúng slot; coordination trace đủ thông điệp/vòng.
- Có so sánh định lượng tỷ lệ qua validator UC-02 khi bật/tắt reviewers trên cùng bộ case.
- Reviewer phát hiện POI, vùng hoặc nguồn không thuộc `destination_id` của itinerary.

## Case tối thiểu

Lịch trình sạch; slot trong vùng hạn chế; vượt ngân sách 20%; hoạt động không phù hợp cho bé bốn tuổi; bỏ qua giờ nghỉ/đóng cửa có nguồn; chèn một POI của địa điểm khác. Case có cả Đà Lạt và Nha Trang, dùng dữ liệu đã xác minh hoặc fixture synthetic được đánh dấu rõ.

## Lỗi và phụ thuộc

Reviewer lỗi/timeout: ghi thiếu review, không giả verdict approve; workflow có thể retry theo chính sách chung rồi trình người dùng trạng thái chưa kiểm. Bất đồng giữa reviewers được giữ trong trace và hiển thị, không bị planner xóa khỏi lịch sử.

