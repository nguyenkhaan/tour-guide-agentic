# UC-06 · Kiểm tra màn lưu lịch trình

Chạy backend và Expo web, đăng nhập bằng tài khoản thử nghiệm. Trong **Kế hoạch**, chọn một chuyến có lịch trình **Bản nháp · chưa lưu**, validator đã cho qua và có ít nhất một điểm dừng. Bấm vào thẻ bản nháp để mở màn lưu. Trong Chrome DevTools → Network, bật **Preserve log**. Hai request cần quan sát là `GET /api/trips/{trip_id}/reviews` và `POST /api/trips/{trip_id}/itinerary/confirm`.

| Bước | Thao tác | Kết quả cần thấy |
| --- | --- | --- |
| 1 · R2 | Trong Network, bấm phải vào request GET reviews và chọn **Block request URL**. Rời màn lịch trình rồi mở lại trip và thẻ bản nháp. | Modal báo **Không thể tải kết quả kiểm tra cho lịch trình này.**, có nút **Tải lại kết quả kiểm tra**. Nút lưu bị khóa. Network chưa có POST confirm. |
| 2 · R2 | Bỏ chặn URL, chọn mạng chậm trong DevTools rồi bấm **Tải lại kết quả kiểm tra** ngay trong modal. | Khi GET còn pending, modal hiện **Đang tải kết quả kiểm tra lịch trình**, nút lưu vẫn khóa. Khi nhận đúng report, các thẻ reviewer xuất hiện. Trả tốc độ mạng về bình thường. |
| 3 · R1 + R4 | Dùng **Override content** cho response GET reviews như hướng dẫn dưới đây. Rời màn rồi mở lại cùng trip và modal để tải bản override. | Hai reviewer vắng mặt hiện **Chưa nhận được kết quả**. Thẻ an toàn chỉ tới mục **Cảnh báo mức cao**. Mục này hiện reviewer, mức cao, ngày và tên điểm dừng, cùng dòng **Chưa có mô tả cho cảnh báo này**. Nút lưu bị khóa và chưa có checkbox. |
| 4 · R1 | Bấm **Tối ưu lại lịch** trong modal. | Modal đóng và màn chỉnh lịch mở ở chế độ tối ưu cho cùng trip. Thao tác này không gửi POST confirm. |
| 5 · R4 | Đổi rule thử nghiệm thành `active_restriction`, giữ nguyên slot, mở lại trip và modal. | Thấy hướng xử lý của cảnh báo, bấm cảnh báo sẽ tới đúng điểm dừng. Mở lại modal, tick **Tôi đã đọc…** thì nút lưu mới bật. Dừng ở đây để giữ trip ở trạng thái bản nháp. |

**Tạo report thử cho bước 3.** Trong Network, bấm phải vào GET reviews → **Override content** và chọn thư mục local khi Chrome yêu cầu. Giữ nguyên `trip_id`, `destination_id` và `version` của response thật. Đặt `review_round` thành `1`, `completion_status` thành `"incomplete"`, `has_high_findings` thành `true`, và `missing_reviewers` thành `["local_expert", "budget_checker"]`. Thay `reports` bằng mảng dưới đây, điền `slot_ref` bằng một `slot_id` thật từ `itinerary.days[].slots[]` của chuyến đang mở, rồi lưu override.

```json
[
  {
    "reviewer": "safety_reviewer",
    "verdict": "request_changes",
    "findings": [{
      "slot_ref": "<slot_id thật>",
      "severity": "high",
      "rule": "synthetic_unmapped_rule",
      "message": "Synthetic test message",
      "suggestion": "Synthetic test suggestion"
    }]
  }
]
```

Override chỉ thay response mà trình duyệt này đọc. Sau bước 5, tắt **Sources → Overrides** và mở lại trip để xem dữ liệu backend thật.

### R3 · Chuyến đã lưu có review lệch phiên bản

1. Mở một chuyến **đã lưu** có report. Dùng Override content cho GET reviews, chỉ tăng `version` của response lên 1. Mở lại chuyến.
2. Tại vị trí bảng reviewer, kiểm tra thông báo **Kết quả kiểm tra và lịch trình chưa khớp phiên bản.** cùng nút **Tải lại lịch trình mới nhất**. Các finding của bản lệch phải được ẩn.
3. Chặn đúng URL `GET /api/trips/{trip_id}` rồi bấm nút tải lại. Kiểm tra lịch trình vẫn hiển thị cùng thông báo **Chưa tải được lịch trình mới nhất. Hãy thử lại.**
4. Bỏ chặn URL, tắt override rồi bấm tải lại. Khi hai phiên bản khớp, bảng reviewer xuất hiện lại ngay trên màn lịch trình.

### R5 · Đổi tên chuyến và đánh dấu điểm đã đi

Mở một chuyến có lịch trình, chờ tải xong rồi xóa log trong Network. Đổi tên chuyến, sau đó đánh dấu một điểm đã đi. Sau mỗi lần cập nhật thành công, kiểm tra có một GET reviews cho phiên bản mới. Các request tải tuyến đường, alerts và summary chỉ xuất hiện lúc tải ban đầu. Nếu chuyến có bản tóm tắt được tạo từ phiên bản cũ, màn hình hiện **Tóm tắt chuyến đi chưa cập nhật**.

Với bản nháp có cảnh báo mức cao, thử tick xác nhận rồi đóng màn lưu. Sau khi đổi tên chuyến, mở lại màn lưu. Nút lưu bị khóa trong lúc tải review và ô xác nhận của phiên bản mới cần được tick lại.
