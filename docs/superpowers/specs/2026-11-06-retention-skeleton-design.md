# Retention Procedure & Job Skeleton Design Document (D-08)

**Date:** 2026-11-06  
**Status:** Pending Approval  
**Owner:** Backend / Data Foundation (Hand-off to Phase P2.3 & P3.1)  
**Related Specs & Decisions:** `docs/product/decisions.md` (D-04, D-08, D-12), `docs/design/database.md` (Mục 7), `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (PS1.1.4).

---

## 1. Intent and Why

Quyết định **D-08** quy định chặt chẽ thời gian lưu trữ dữ liệu (Retention TTLs):
- `trip_states`: 30 ngày (hoặc soft-delete trên 1 ngày sẽ bị hard-delete).
- `memory_items`: 90 ngày cho sở thích thông thường, 30 ngày cho dữ liệu nhạy cảm có consent.
- `approval_records`: 10 phút hiệu lực pending; giữ tối đa 30 ngày cho các bản ghi đã dùng/thu hồi để đối soát; tự động cascade khi chuyến đi bị xóa.
- `trace_events`: 14 ngày (hoặc gắn với chuyến đi đã bị xóa).

Tại giai đoạn khởi tạo nền tảng (Phase 1.1), kiến trúc CSDL và các persistence model đã được thiết lập (commit `75221be`). Hệ thống cần một **skeleton hoàn chỉnh, có thể kiểm thử và chạy ổn định** của quy trình dọn dẹp dữ liệu (retention purge job) để sẵn sàng cho các chủ sở hữu dữ liệu (An - UC-04/UC-07) hoàn thiện logic nghiệp vụ chuyên sâu tại Phase 2.3 và Phase 3.1.

---

## 2. Goals, Non-goals, and Anti-goals

### Goals
- Cung cấp thủ tục lưu trữ SQL (`purge_expired_records`) có khả năng inject mốc thời gian (`p_now`) phục vụ integration testing.
- Cung cấp dịch vụ backend Python (`retention_service.py`) nhận `AsyncSession`, gọi hàm SQL và ánh xạ kết quả vào data model có kiểu rõ ràng (`PurgeSummary`).
- Cung cấp CLI script (`run_retention.py`) làm điểm chạy thủ công / cron fallback với cơ chế rollback an toàn, chuẩn hóa logging và trả mã lỗi chuẩn (0 khi thành công, 1 khi thất bại).
- Viết bộ Unit Test độc lập (`apps/backend/tests/test_retention.py`) đạt độ phủ 100% cho service và script mà không phụ thuộc vào kết nối database bên ngoài.

### Non-goals
- Không triển khai các logic nghiệp vụ nâng cao của Phase 2.3 (kiểm toán redaction PII trước khi xóa trace) hoặc Phase 3.1 (ghi observability audit event vào trace log).
- Không dựng daemon worker/scheduler riêng (như Celery hay APScheduler) chạy ngầm trong FastAPI container vì Supabase `pg_cron` đã đảm nhiệm lịch định kỳ (D-08).

### Anti-goals
- Tuyệt đối không hardcode thời gian hệ thống (`NOW()`) mà không cho phép inject thời gian giả lập (`p_now`) trong test.
- Không để script nuốt lỗi im lặng hoặc crash không kiểm soát (unhandled traceback) mà không rollback transaction.

---

## 3. Constraints
- **Python 3.12** + **SQLAlchemy async** + **asyncpg** (D-02, D-15).
- **Supabase Postgres** với RLS và `pg_cron` extension (D-04, D-08).
- Không thêm thư viện phụ thuộc ngoài `pyproject.toml` hiện có.
- Lệnh chạy test phải tích hợp mượt mà vào test runner D-12: `uv run python -m unittest discover -s tests -v`.

---

## 4. Approaches Considered

1. **Phương án 1 (Đã chọn): Giữ nguyên kiến trúc Skeleton 3 lớp (SQL procedure + Python service + CLI script), chuẩn hóa logging/error handling và bổ sung Unit Test đầy đủ.**
   - *Ưu điểm:* Bám sát thiết kế tại `docs/design/database.md`, tận dụng hạ tầng Supabase `pg_cron` tự động hóa 03:00 UTC, đồng thời có CLI script chạy độc lập. Test chạy siêu tốc (<0.1s), không phụ thuộc external DB.
   - *Đánh đổi:* Cần mock session chi tiết trong unit test.

2. **Phương án 2: Bổ sung ngay cờ `--dry-run` và phân lô (batch limit) chống khóa bảng.**
   - *Đánh đổi:* Khi dữ liệu MVP còn nhỏ, việc phân lô phức tạp hóa hàm SQL PL/pgSQL trước khi các use case dữ liệu thật (P2/P3) đi vào hoạt động. Vi phạm nguyên tắc YAGNI.

3. **Phương án 3: Tích hợp scheduler chạy ngầm trực tiếp trong FastAPI lifespan (BackgroundTasks / APScheduler).**
   - *Đánh đổi:* Làm phức tạp tiến trình web server, xung đột với kiến trúc stateless của FastAPI container và gây chạy lặp nếu scale nhiều worker/replica.

---

## 5. Detailed Design & Interface

### 5.1. SQL Procedure (`apps/backend/migrations/0001_init.sql`)
Đã triển khai tại dòng 178–224:
```sql
CREATE OR REPLACE FUNCTION purge_expired_records(p_now TIMESTAMPTZ DEFAULT NOW())
RETURNS TABLE(
    purged_trips INT,
    purged_memories INT,
    purged_approvals INT,
    purged_traces INT
) LANGUAGE plpgsql AS $$ ... $$;
```
Và lịch chạy `0 3 * * *` trong `0002_supabase_rls_cron.sql`.

### 5.2. Service Layer (`apps/backend/src/services/retention_service.py`)
- Dataclass `PurgeSummary(purged_trips: int, purged_memories: int, purged_approvals: int, purged_traces: int)`
- Hàm `async def purge_expired_records(session: AsyncSession, *, now: datetime | None = None) -> PurgeSummary`
- Chuẩn hóa docstring chỉ rõ các đầu mục mở rộng cho phase sở hữu dữ liệu (P2.3 / P3.1).

### 5.3. CLI Runner Script (`apps/backend/scripts/run_retention.py`)
- Sử dụng `logging.getLogger("retention")` thay cho `print()`.
- Cấu hình format log chuẩn: `%(asctime)s [%(levelname)s] %(name)s: %(message)s`.
- Khối `try...except Exception`:
  - Thành công: gọi `await session.commit()`, log INFO với các số liệu `PurgeSummary`, return `0`.
  - Thất bại: gọi `await session.rollback()`, log ERROR với thông báo lỗi / traceback, return `1`.
  - Khối `finally`: đảm bảo luôn gọi `await session.close()`.

### 5.4. Unit Test Suite (`apps/backend/tests/test_retention.py`)
Kế thừa `unittest.IsolatedAsyncioTestCase` và `unittest.TestCase`:
1. `test_purge_expired_records_default_now`: Kiểm tra gọi hàm SQL với tham số thời gian mặc định (UTC now).
2. `test_purge_expired_records_custom_now`: Kiểm tra clock pinning khi truyền `now` cụ thể.
3. `test_purge_expired_records_summary_mapping`: Kiểm tra ánh xạ chính xác kết quả trả về từ database row vào dataclass `PurgeSummary`.
4. `test_purge_expired_records_propagates_db_error`: Đảm bảo lỗi từ database không bị nuốt ở service layer.
5. `test_run_retention_script_success`: Mock `get_sessionmaker`, kiểm tra commit được gọi, close được gọi, log INFO được ghi, và trả về exit code `0`.
6. `test_run_retention_script_failure_rolls_back`: Mock lỗi phát sinh trong session, kiểm tra rollback được gọi, close được gọi, log ERROR được ghi, và trả về exit code `1`.

---

## 6. What's Left for Future Phases (Handoff)
- **Phase 2.3 (Data Owner: An - UC-04, State & Trace):** Thêm cơ chế kiểm toán (audit/redaction) trước khi xóa các trace payload nhạy cảm.
- **Phase 3.1 (Data Owner: An - UC-07, Memory):** Bổ sung điều kiện dọn dẹp các memory item bị từ chối consent và ghi trace event giám sát sau mỗi chu kỳ purge.
