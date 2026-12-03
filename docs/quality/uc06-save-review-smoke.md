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
