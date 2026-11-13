# Đặc tả trải nghiệm và màn hình

> Ứng dụng chạy tốt trên điện thoại bằng React Native với TypeScript. Hành vi dưới đây áp dụng cho màn hình mobile native.

## Nguyên tắc giao diện

- Người dùng luôn thấy agent đang làm bước nào: hỏi thông tin, lấy nguồn, kiểm lịch trình, review, chờ xác nhận hay gặp lỗi.
- Dữ kiện có nguồn có thể mở xem nguồn và thời điểm kiểm. Giá/giờ thiếu phải hiện nhãn “chưa xác minh”, không hiển thị thành 0.
- Bản đồ có POI, thứ tự ngày, tuyến và thời gian/quãng đường di chuyển theo Google Maps JS và dữ liệu routing đã xác minh từ backend (ADR `docs/adr/20261113-planning-map-weather-progress.md`).
- Vị trí mặc định tắt. Nút bật giải thích việc dùng vị trí trong phiên và hiển thị trạng thái quyền; từ chối vẫn dùng được lịch trình và thuyết minh chọn POI thủ công.
- Nội dung và các nút quan trọng dùng được bằng tiếng Việt/Anh, cỡ chữ dễ đọc, thao tác chạm rõ và có trạng thái tải/lỗi/trống.

## Trạng thái UI dùng chung

Mọi màn hình gọi API dùng cùng tập trạng thái: `loading`, `success`, `empty`, `validation_error`, `unauthorized`, `conflict`, `unavailable`. Mobile map `422` thành `validation_error`, `401` thành `unauthorized`, `409` thành `conflict`, và `503`/timeout/mất kết nối thành `unavailable`. Nội dung lỗi lấy từ `detail` trong error envelope dùng chung; không tự phân tích chuỗi lỗi riêng cho từng màn hình.

## Màn hình tối thiểu

| Màn hình | Hành động chính | Trạng thái đặc biệt |
| --- | --- | --- |
| Chọn địa điểm | Xem danh sách từ API catalog và chọn Đà Lạt hoặc Nha Trang | Registry lỗi; địa điểm tạm tắt hoặc chưa được hỗ trợ |
| Tạo hồ sơ chuyến đi | Wizard TRIP-01/02 kèm chữ tự do tùy chọn; TRIP-03 hiển thị câu hỏi bổ sung thật của agent (tối đa 3 câu/lượt) và gửi câu trả lời; TRIP-04 xem `TripProfile` do server trả (D-21) | Thiếu/mâu thuẫn; điểm đến ngoài phạm vi |
| Lịch trình và bản đồ | Xem từng ngày/slot, nguồn, chi phí, vi phạm còn lại, tiến trình validator | Weather/routing lỗi; giờ/giá chưa xác minh |
| Review của nhóm agent | Xem verdict và findings của local, budget, safety theo slot | High finding chưa giải quyết; vòng review đã hết |
| Thuyết minh | Chọn POI hoặc dùng vị trí khi đã cho phép, chọn ngắn/chi tiết, xem citation | Không có thông tin; nguồn lỗi; TTS tùy chọn |
| Xử lý sự cố | Báo sự cố, xem 1–3 phương án và ảnh hưởng, chọn một phương án | Chờ chọn sau resume; lỗi tool giữ lịch cũ |
| Booking giả lập | Xem giá/chính sách/ngân sách, hold, xác nhận hoặc hủy | Giá đổi; approval hết hạn; giao dịch giả lập |
| Sở thích và riêng tư | Xem/sửa/xóa từng memory, quản lý vị trí, xóa trip data | Mục nhạy cảm cần consent riêng; mục hết hạn |
| Tiến trình và eval | Xem run_id, node, tool, review, trạng thái eval tổng hợp | Trace che dữ liệu; không lộ gold answers |

## Tiêu chí hoàn thành UI

Mỗi UC đã nộp có một đường thao tác từ UI đến kết quả. Header hoặc màn hình chuyến đi luôn cho thấy địa điểm hiện tại; đổi địa điểm tạo hồ sơ chuyến đi mới thay vì trộn state cũ. Một case từ chối quyền vị trí vẫn hoàn thành được lập lịch và narration thủ công. Booking không có nút xác nhận ngầm; người dùng thấy giá và hành động trước khi approval được tạo. Màn hình reviewer cho thấy kết quả từng agent, không chỉ một nhãn tổng hợp. Khi mạng lỗi, thông báo nêu điều gì chưa xác minh và bước người dùng có thể làm tiếp.

