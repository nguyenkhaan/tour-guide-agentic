# PS1.3.1 — kiểm chứng schema Supabase (12/11/2026)

Đối chiếu schema **chỉ đọc** trên project do `apps/backend/.env` cấu hình; các integration tests chỉ ghi dữ liệu tổng hợp vào schema `integration_test`. Không ghi chuỗi kết nối, credential hoặc dữ liệu người dùng vào báo cáo.

| Kiểm tra | Kết quả |
| --- | --- |
| `scripts/check_db.py` (`SELECT 1`) | Thành công: scalar result `1` |
| `scripts/migrate.py status` | Cả 7 migration `0001_init`–`0007_trip_state_checkpoint` là `APPLIED` |
| Đối chiếu `information_schema.tables` với 18 tên trong `docs/DATABASE.txt` | `public`: 18/18; `integration_test`: 18/18; không thiếu bảng |
| Kết nối bằng tài khoản kiểm thử | Thành công: `current_user = app_test_role`, `current_schema() = integration_test` |
| `tests.integration.test_auth_conversation_schema` | 13/13 bài kiểm thử constraint và isolation schema đạt trên `integration_test` |
| `tests.integration.test_auth_jwt_api` và `tests.integration.test_community_ops_api` | 5/5 bài kiểm thử HTTP auth/role, refresh/replay, A/B, audit và community API đạt trên `integration_test` |
| Toàn bộ `tests/integration` | 56/56 bài đạt trên `integration_test` sau khi sửa fixture JWT và timestamp đóng trip alert |

Kiểm tra này xác nhận kết nối, sự hiện diện bảng/migration, quyền truy cập schema kiểm thử và các luồng HTTP auth/role nêu trên. Nó **chưa** thay thế E2E mobile và bằng chứng cho toàn bộ API P2/P3. Mọi bài kiểm thử ghi dữ liệu chỉ chạy qua `app_test_role` trong `integration_test`; không dùng admin role hoặc schema `public`.
