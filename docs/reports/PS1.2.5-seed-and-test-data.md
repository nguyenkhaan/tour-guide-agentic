# PS1.2.5 — Dữ liệu seed và kiểm thử

[Danh sách bàn giao](../../data/ps1.2.5-seed.yaml) chọn 5 POI và 10 tài liệu đã duyệt cho mỗi địa điểm. Mỗi POI tham chiếu trực tiếp `source_id` trong [inventory](../../data/sources/inventory.yaml). Test harness đọc các POI qua `search_poi` và đối chiếu địa điểm, nguồn, giấy phép và phạm vi trích xuất của giá và giờ mở cửa nếu có. Dữ liệu gốc và quyết định duyệt được giữ trong các file hiện có.

[Bộ 15 yêu cầu chuyến đi](../../evals/fixtures/uc01-trip-requests.json) và [đáp án chuẩn](../../evals/gold/uc01-trip-requests.json) dùng version `1.0.0` và chung `case_id`. Khi tích hợp intake, chỉ đưa `input.message` cho agent. Runner đọc `assertions` để chấm các trường kỳ vọng sau khi có output. Các case bao phủ ba nhánh `plan`, `ask_user`, `unsupported`. Những trường chưa được khẳng định trong gold nằm ngoài phép chấm của case đó. Bộ weather tiếp tục dùng các file hiện có.

## Xác nhận trên shared dev

1. Người phụ trách DB xác nhận project và schema mà ứng dụng shared dev sử dụng. Kiểm bảng `trip_states` và lịch sử migration trên đúng schema. Nếu schema còn thiếu, áp dụng migration hiện có theo [runbook](../../apps/backend/migrations/README.md).
2. Đối chiếu `user_id` bắt buộc, `version` mặc định 1 và `expires_at` mặc định 30 ngày. Có thể kiểm metadata bằng truy vấn bên dưới trên đúng schema ứng dụng.
3. Chạy suite isolation với `TEST_DATABASE_URL` của role test và schema `integration_test`. Test kiểm owner/version/expiry tạo một trip giả, đọc giá trị mặc định và rollback. Các test A/B hiện có kiểm truy vấn hai người dùng trong schema test.
4. Khi route chuyến đi UC-01 có mặt, dùng hai JWT test có `sub` riêng để kiểm A đọc được trip A, B đọc được trip B và B không nhận dữ liệu khi yêu cầu trip A. `GET /api/auth/session` đã có test xác nhận hai JWT ánh xạ tới hai subject. Kết quả này xác nhận lớp xác thực.

```sql
SELECT table_schema, column_name, is_nullable, column_default
FROM information_schema.columns
WHERE table_name = 'trip_states'
  AND column_name IN ('user_id', 'version', 'expires_at')
ORDER BY table_schema, column_name;
```

Suite backend ghi nhận 112 test đạt và 6 test Supabase được bỏ qua vì thiếu `TEST_DATABASE_URL`. Lượt triển khai này cũng chưa có `DATABASE_URL` cho shared dev. Cần bổ sung bằng chứng áp dụng migration và kết quả integration trước khi đánh dấu hai mục hạ tầng hoàn thành.
