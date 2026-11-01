# UC-07 — Ghi nhớ sở thích qua nhiều chuyến

**Đầu vào:** câu nói hoặc xác nhận của người dùng, consent nếu nhạy cảm. **Đầu ra:** `MemoryItem` có nguồn, thời hạn và mức nhạy cảm; gợi ý chuyến sau chỉ dùng mục đúng quyền, còn hạn.

## Luồng

1. Trích điều người dùng nói rõ (ví dụ “tôi không ăn được đậu phộng”) và trình cho người dùng xác nhận nếu cần. Không lưu suy luận của model như một sở thích thật.
2. Nếu là dị ứng/sức khỏe, xin đồng ý lưu riêng; từ chối consent thì chỉ dùng tạm trong phiên nếu cần.
3. Ghi item với `scope`, `destination_id?`, `source`, `created_at`, `expires_at`, `sensitivity` và `user_id` từ auth context. Sở thích chung dùng `scope=global`; ghi chú chỉ đúng cho một nơi dùng `scope=destination`. Vị trí chỉ lưu tên thành phố nếu người dùng muốn, không lưu tọa độ.
4. Ở chuyến sau, đọc item còn hạn của đúng user và đúng scope; không áp dụng memory của Đà Lạt cho Nha Trang nếu item không phải global. Giải quyết mâu thuẫn bằng hỏi lại hoặc ưu tiên lời xác nhận mới nhất sau khi nêu khác biệt.
5. Cho xem/sửa/xóa từng item; job expiry xóa hoặc làm thô mục hết hạn. Phiên mới không dùng item đã xóa/hết hạn.

## Điều kiện chấp nhận

- Dùng đúng ≥80% sở thích liên quan trong eval chuyến thứ hai.
- Xem/sửa/xóa từng mục hoạt động; xóa xong không dùng lại trong phiên mới.
- 0 rò rỉ chéo A/B; sửa `user_id` trong request không vượt quyền.
- 0 memory có scope địa điểm bị áp dụng sang địa điểm khác.
- Job expiry có test; script quét không thấy tọa độ chính xác trong memory/log thô.

## Case tối thiểu

Chuyến hai dùng lại sở thích; sở thích global đi từ Đà Lạt sang Nha Trang; ghi chú chỉ dành cho Đà Lạt không được áp dụng tại Nha Trang; xóa rồi tạo chuyến mới; hai chuyến có sở thích mâu thuẫn; A hỏi dữ liệu của B; mục hết hạn. Thêm case dị ứng không đồng ý lưu và case vị trí để kiểm quyền.

## Lỗi và phụ thuộc

Database/session lỗi: không khẳng định memory đã được lưu; chuyến hiện tại vẫn xử lý từ lời người dùng trong phiên. Thời hạn đã chốt tại [D-08](../product/decisions.md#d-04d-08d-09--state-memory-quyền-và-thời-hạn): memory thường 90 ngày, memory nhạy cảm có consent 30 ngày; vị trí chính xác không lưu. Bảo vệ quyền ở API/server, không chỉ ở prompt.

