# PS2.3.1 — Database state và checkpoint

Ngày kiểm chứng: 12-11-2026. Nhánh `feat/task-2.3.1`. Báo cáo này chỉ ghi bằng chứng; connection string, mật khẩu và JWT không được ghi lại.

## Phạm vi bàn giao

- Migration `0007_trip_state_checkpoint` (`.sql` + `.down.sql`), không sửa migration 0001–0006:
  - `trip_states` có unique `(trip_id, user_id, destination_id)`.
  - `approval_records`, `trip_alerts`, `trip_summaries` dùng FK kép cùng owner/destination với trip, `ON DELETE CASCADE`, thay cho FK một cột cũ.
  - `approval_records`: `used_at` có khi và chỉ khi `status = 'consumed'`, và nằm trong thời hạn approval.
  - `trip_alerts`: `resolved_at` khớp với `status`.
  - Trigger `trg_trip_summaries_version` chỉ nhận snapshot có `generated_from_version` bằng `trip_states.version` hiện tại.
  - `trace_events`: trace gắn với trip phải có `user_id`.
  - Bước kiểm tra trước khi chạy dừng migration với thông báo dễ đọc nếu dữ liệu cũ không khớp.
- Module `src/modules/trip/` (service, dto, router, dependency):
  - Mọi query lọc theo `user_id` lấy từ JWT; bản ghi con còn lọc theo `destination_id` của trip.
  - Cập nhật state bằng compare-and-swap trên `version`, version cũ trả `409`.
  - Xóa trip: soft delete, thu hồi approval đang chờ, xóa trace (theo `docs/design/database.md` §5.2).
  - Approval tạo theo idempotency key và được tiêu thụ nguyên tử (§5.3).
  - Route: `GET /api/trips`, `GET/DELETE /api/trips/{trip_id}`, `GET /api/trips/{trip_id}/alerts`, `POST /api/trips/{trip_id}/alerts/{trip_alert_id}/resolve`, `GET /api/trips/{trip_id}/summary`.
- Global exception handler trong `src/app.py`: envelope D-17 cho mọi `HTTPException`; lỗi kết nối database trả `503 "Database service is unavailable"` và không có fallback sang database local.
- Retention giữ nguyên: `purge_expired_records()` (0006) xóa trip sau 30 ngày và trace sau 14 ngày, pg_cron chạy hằng ngày (0002), và `scripts/run_retention.py`. Alert, summary và approval bị xóa theo trip qua cascade.
- SQLAlchemy model đồng bộ với 0007: unique `uq_trip_states_id_owner_destination`, FK kép `fk_approval_records_trip_owner`, `fk_trip_alerts_trip_owner`, `fk_trip_summaries_trip_owner`, các check `ck_approval_records_used_at`, `ck_approval_records_lifetime`, `ck_trip_alerts_resolved`, `ck_trace_events_trip_owner`.
- `scripts/setup_test_db.py` áp thêm 0007 vào `integration_test` và chỉ đổi mật khẩu `app_test_role` khi chưa có `TEST_DATABASE_URL` hoặc khi chạy với `--rotate-password`.

## Áp dụng migration

| Database | Kết quả |
| --- | --- |
| PostgreSQL 16 mới (container tạm, áp 0001, 0004, 0005, 0006, 0007) | Áp thành công; rollback 0007 rồi áp lại thành công |
| Supabase shared dev, schema `public` | `scripts/migrate.py status`: `0007_trip_state_checkpoint` APPLIED lúc 2026-11-11T17:00:32Z |
| Supabase, schema `integration_test` | `scripts/setup_test_db.py` hoàn tất lúc 2026-11-12 01:09 (giờ máy), kết nối lại bằng `app_test_role`/`integration_test` thành công |

## Kiểm chứng

- 15 tình huống SQL trên database mới đều cho kết quả mong đợi: alert sai user, sai destination, trip nháp; snapshot từ version cũ; approval sai user hoặc thiếu `used_at`; đổi destination khi đã có bản ghi con; trace của trip không có owner; purge sau 31 ngày xóa theo cascade.
- 28 tình huống service và HTTP trên database mới đều cho kết quả mong đợi: compare-and-swap, version cũ trả 409, user B không đọc hay sửa được trip của A, khóa destination, alert, summary, approval (idempotency, giá sai, tiêu thụ hai lần), xóa trip, database tắt trả 503.
- Unit test trong danh sách CI pass, gồm:
  - `tests/test_models.py`: FK kép, unique và các check của 0007.
  - `tests/test_app.py`: database không kết nối được trả `503` theo envelope D-17, không fallback; OpenAPI mô tả các route trip với `ErrorEnvelope`.
  - `tests/test_setup_test_db.py`: giữ hoặc đổi mật khẩu `app_test_role`.
- `ruff format --check`, `ruff check`, `mypy` sạch; `scripts/check-secrets.sh` pass.
- Integration test trên `integration_test`: 35/35 pass. `tests/integration/test_trip_service.py` (14 test) kiểm:
  - CRUD và soft delete (thu hồi approval đang chờ, xóa trace);
  - version cũ trả 409; hai lần resume đồng thời chỉ commit một lần; destination bị khóa;
  - user B không đọc hay sửa được state, trace, approval, alert, summary của user A, cả qua service lẫn HTTP;
  - approval theo idempotency key, dùng một lần, gắn với giá, hết hạn thì bị từ chối;
  - alert sai owner hoặc destination bị database từ chối;
  - snapshot summary từ version cũ bị cả service lẫn trigger từ chối;
  - cascade theo trip; retention xóa trace sau 14 ngày, trip và bản ghi con sau 30 ngày.
- `test_test_role_cannot_write_public_application_tables` được sửa để chấp nhận trường hợp `app_test_role` không có quyền `USAGE` trên schema `public`. Đây là mức cô lập chặt hơn điều test kiểm tra.

## Còn lại

- Sinh lại OpenAPI và TypeScript cho mobile (`cd apps/mobile && bun run api:generate && bun run api:check-generated`); người phụ trách task tự chạy.
