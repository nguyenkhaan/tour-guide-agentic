# UC-04 — Điều chỉnh lịch trình, dừng và tiếp tục

**Đầu vào:** `TripState` hiện tại và sự cố người dùng nêu. **Đầu ra:** 1–3 phương án có tác động/vi phạm, sau đó lịch trình mới chỉ khi người dùng chọn. State dùng checkpoint theo [kiến trúc](../design/architecture.md).

## Luồng

1. Ghi checkpoint có `destination_id` trước khi xử lý; phân loại mưa, đóng cửa, trễ giờ, mệt cần nghỉ hoặc sự cố khác; xác định ngày/slot bị ảnh hưởng.
2. Khóa slot đã xong và slot có booking còn hiệu lực. Nếu cần đổi slot đã đặt, nêu rõ tác động và xin đồng ý riêng.
3. Tạo 1–3 phương án từ POI và dữ kiện mới của cùng địa điểm, chạy validator UC-02, hiển thị ảnh hưởng về giờ/chi phí/booking.
4. Ghi progress log, lưu `pending_decision` và checkpoint; workflow dừng. Sau khi người dùng chọn, xác thực decision ID/phiên bản state, commit atomically, ghi progress log và checkpoint mới. Mỗi bước xử lý sự cố phải có sự kiện tiến trình truy được.
5. Resume đọc checkpoint, trả đúng phương án đang chờ; không sinh lại hoặc thêm slot trùng. Tool lỗi trước commit giữ lịch trình cũ và báo lỗi.
6. Compaction theo [D-13](../product/decisions.md#d-13--compaction-có-thể-triển-khai-lại): trigger ở 75% prompt budget hiệu dụng, chừa ≥2.000 token output và tạo tóm tắt có đủ mục tiêu, ràng buộc, slot đã xong, trạng thái hiện tại, vấn đề mở/bước tiếp theo.

## Điều kiện chấp nhận

- Ngắt sau lúc đề xuất, trước lúc chọn rồi mở lại: còn đúng pending decision và không trùng slot; thử cả hai lần ngắt liên tiếp.
- Slot đã xong không đổi; booking không bị đụng nếu chưa đồng ý.
- ≥85% phương án chọn được trong ≥8 kịch bản sự cố qua validator UC-02.
- Tóm tắt compaction đủ năm mục; recovery giữ state cũ khi tool lỗi.
- Resume và replan giữ nguyên `destination_id`; không đưa POI của địa điểm khác vào phương án.

## Case tối thiểu

Mưa lớn buổi chiều; POI đóng đột xuất; trễ hai giờ lỡ slot có vé; ngắt một lần; ngắt hai lần; phiên dài buộc compaction. Các case chia cho Đà Lạt và Nha Trang; thêm case stale decision/version và POI thay thế sai địa điểm.

## Lỗi và phụ thuộc

Không đủ phương án hợp lệ: giữ lịch cũ, nêu vi phạm và đề nghị người dùng điều chỉnh ràng buộc. Approval booking thuộc gate riêng; chọn phương án không tự hủy/đặt lại. Cần DTO `TripState`, `TripStateModel`, validator và transaction/version trên session của request.

