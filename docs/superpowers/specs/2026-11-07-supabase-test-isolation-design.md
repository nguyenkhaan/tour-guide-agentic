# Thiết kế Cô lập Schema và Tài khoản Test trên Supabase Shared Dev (PS1.1.4 / D-04 / D-09 / D-15)

**Ngày:** 2026-11-07  
**Trạng thái:** Chờ Duyệt (Pending Approval)  
**Chủ sở hữu:** Backend / Data Foundation (PS1.1.4, hỗ trợ P1.2 UC-01 và toàn bộ Integration Test)  
**Tài liệu liên quan:** `docs/product/decisions.md` (D-04, D-08, D-09, D-12, D-15), `docs/design/database.md` (Mục 1, 5, 8, 9), `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (PS1.1.4), `apps/backend/AGENTS.md`.

---

## 1. Intent and Why

Tại bước **PS1.1.4** ([01-khoi-tao-nen-tang.md](file:///home/phamhoangthai/Documents/project/agentic-nhom-41/docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md#L65)), dự án đặt ra yêu cầu:
> *"Tạo schema và tài khoản test cô lập trên Supabase shared dev; integration test override `get_db()` bằng session cô lập, unit test không gọi database."*

### Bối cảnh và Thách thức:
1. **Supabase Shared Dev:** Dự án sử dụng gói Supabase Postgres Free dùng chung (`aws-0-ap-southeast-1.pooler.supabase.com:5432`). Môi trường `public` hiện đã chứa 4 bảng cốt lõi (`trip_states`, `memory_items`, `approval_records`, `trace_events`) phục vụ dữ liệu dev. Nếu chạy integration test trực tiếp trên `public`, các thao tác `DELETE`/`TRUNCATE` hoặc thủ tục `purge_expired_records()` sẽ xóa sạch hoặc làm sai lệch dữ liệu dev chung của các thành viên.
2. **Không sử dụng GitHub Actions:** Nhóm không có CI cloud runner chạy ephemeral database container. Mọi bài kiểm thử tích hợp database đều chạy từ máy local của thành viên hướng về Supabase shared dev.
3. **Ranh giới Unit Test vs Integration Test:** Theo quyết định **D-15** và `apps/backend/AGENTS.md`, Unit Test chỉ kiểm tra thuần DTOs, logic validator, permissions và error envelope mà tuyệt đối **không được kết nối ra database ngoài**. Hiện tại, việc gọi `load_dotenv()` trong `setting.py` có thể khiến test vô tình gọi DB nếu thiếu mock.
4. **Cô lập Chủ sở hữu & Điểm đến (D-09, D-14):** Cần có bộ Integration Test thực tế trên Supabase để chứng minh: 0 rò rỉ chéo user (`0 cross-user leak`), 0 rò rỉ chéo điểm đến (`0 cross-destination leak`), OCC version conflict bắn mã `409 Conflict`, và retention purge xóa đúng hạn.

---

## 2. Goals, Non-goals, and Anti-goals

### Goals
- **Schema & Role Isolation trên Supabase:**
  - Tạo schema riêng `integration_test` chứa bản sao đầy đủ của 4 bảng MVP và hàm `purge_expired_records()`.
  - Tạo role riêng `app_test_role` có quyền thao tác trên `integration_test`, nhưng bị `REVOKE` hoàn toàn quyền trên các bảng trong schema `public`.
  - Cấu hình mặc định `ALTER ROLE app_test_role SET search_path = integration_test, extensions, public;` để mọi kết nối qua role này tự động trỏ vào `integration_test`.
- **Script Khởi tạo Trực tiếp:**
  - Cung cấp script tự động `apps/backend/scripts/setup_test_db.py` sử dụng `DATABASE_URL` (quyền `postgres`) hiện có trong `apps/backend/.env` để khởi tạo idempotently schema `integration_test`, role `app_test_role`, phân quyền, migrate 4 bảng và tạo cấu hình `TEST_DATABASE_URL` an toàn.
- **Tách bạch Cấu hình & Client:**
  - Bổ sung `test_database_url` và `test_db_schema` vào `Settings` (`src/configs/setting.py`) và template `.env.example`.
  - Nâng cấp `src/db.py` hỗ trợ thiết lập `search_path` an toàn qua `connect_args["server_settings"]`.
- **Ranh giới Chặn cứng cho Unit Test:**
  - Đảm bảo 100% unit test chạy offline, thời gian `< 1s`, không gửi bất kỳ kết nối mạng nào tới Supabase.
- **Harness & Bộ Integration Test Cô lập:**
  - Tạo `apps/backend/tests/integration/base.py` cung cấp base class với cơ chế **Safety Gate**: kiểm tra `current_schema() == 'integration_test'`, nếu trỏ vào `public` thì lập tức dừng ngay lập tức.
  - Tạo `apps/backend/tests/integration/test_supabase_isolation.py` kiểm thử 5 yêu cầu bắt buộc của mục 9 trong `docs/design/database.md`:
    1. Chặn đọc/ghi chéo giữa User A và User B (`0 cross-user leak`).
    2. Chặn trộn dữ liệu giữa `da-lat` và `nha-trang` (`0 cross-destination leak`).
    3. Kiểm tra OCC: cập nhật `trip_states` với `version` cũ sinh lỗi `409 Conflict`.
    4. Cổng phê duyệt: từ chối booking khi thiếu `approval_id`, sai giá hoặc dùng lại lần 2.
    5. Kiểm thử `purge_expired_records(:fixed_future_time)` xóa chính xác dữ liệu hết hạn.
- **Quy chuẩn Lệnh Chạy (Thay thế GitHub Actions):**
  - Cập nhật tài liệu và hướng dẫn 2 lệnh chạy độc lập từ repo root: một cho Unit Test thuần, một cho Integration Test.

### Non-goals
- Không can thiệp hoặc thay đổi cấu trúc bảng hay dữ liệu trong schema `public`.
- Không tạo container Docker PostgreSQL cục bộ trong quy trình chính (vì yêu cầu đề bài là Supabase shared dev).
- Không thêm thư viện phụ thuộc ngoài vào `pyproject.toml` (tận dụng `SQLAlchemy`, `asyncpg`, `unittest` sẵn có).

### Anti-goals
- Tuyệt đối không để Integration Test chạy nhầm vào schema `public`.
- Tuyệt đối không commit password của role test, connection string thật hoặc secret vào Git.
- Không để Unit Test phụ thuộc vào kết nối mạng hoặc trạng thái database.

---

## 3. Constraints

- **Python 3.12** với package manager `uv` (`apps/backend/`).
- **PostgreSQL 15+ trên Supabase:** Kết nối qua Supabase Pooler port `5432` (Session mode) hoặc port `6543` (`?pgbouncer=true`).
- **Tương thích D-15:** Service và test nhận `AsyncSession` theo request; không tạo lớp repository/domain trung gian.
- **Bảo mật:** Không để lộ credentials trong log, trace hay error responses.

---

## 4. Approaches Considered

### Phương án A (Đã chọn): Cô lập bằng Schema `integration_test` + Role `app_test_role` + Safety Gate kiểm tra `current_schema()`
- **Cơ chế:**
  - Tạo schema `integration_test` và role `app_test_role`.
  - Khóa `search_path` của `app_test_role` vào `integration_test, extensions, public`.
  - Cấp quyền `ALL` trên `integration_test`, nhưng `REVOKE ALL` trên mọi bảng của `public`.
  - Trong test harness: kiểm tra `SELECT current_schema()` trước khi test chạy; nếu khác `integration_test` thì abort ngay.
- **Ưu điểm:**
  - An toàn hai lớp (Defense-in-depth): nếu code test có sơ suất cấu hình sai, role `app_test_role` cũng không có quyền ghi/xóa trên `public`.
  - Chạy tương thích 100% với Supabase Connection Pooler (`app_test_role.<project_ref>`).
  - Dọn dẹp dữ liệu (`TRUNCATE` / `DELETE`) sau mỗi bài test cực nhanh và chỉ gói gọn trong schema test.
- **Đánh đổi:** Cần chạy 1 script khởi tạo ban đầu để tạo role và migrate schema test.

### Phương án B: Dùng chung role `postgres` và chỉ đổi `search_path` bằng tham số kết nối
- **Cơ chế:** Kết nối bằng tài khoản `postgres`, chỉ truyền `server_settings={"search_path": "integration_test"}`.
- **Nhược điểm:**
  - Không đáp ứng yêu cầu *"tài khoản test cô lập"* của đề bài `PS1.1.4`.
  - Rất nguy hiểm: `postgres` là owner của cả database. Nếu kết nối bị fallback hoặc mất tham số `search_path` khi đi qua pooler transaction mode (port `6543`), các lệnh `TRUNCATE` trong test harness sẽ xóa nhầm bảng `public`!

👉 **Kết luận:** Phương án A là lựa chọn an toàn, chuyên nghiệp và đúng đặc tả nhất.

---

## 5. Detailed Design & Interface

### 5.1. SQL Migration Script (`apps/backend/migrations/0003_supabase_test_isolation.sql`)
Script khởi tạo idempotent thực thi bởi tài khoản `postgres`:
1. `CREATE SCHEMA IF NOT EXISTS integration_test;`
2. Tạo role `app_test_role` (nếu chưa có) và gán password an toàn.
3. `GRANT CONNECT ON DATABASE postgres TO app_test_role;`
4. `GRANT USAGE, CREATE ON SCHEMA integration_test TO app_test_role;`
5. `GRANT USAGE ON SCHEMA extensions TO app_test_role;`
6. `ALTER ROLE app_test_role SET search_path = integration_test, extensions, public;`
7. `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_test_role;`
8. `REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM app_test_role;`

### 5.2. Script Khởi tạo Trực tiếp (`apps/backend/scripts/setup_test_db.py`)
Script chạy một lần (hoặc khi cần cập nhật schema test) từ terminal:
```sh
cd apps/backend && uv run python scripts/setup_test_db.py
```
- **Hành vi:**
  1. Đọc `DATABASE_URL` từ `apps/backend/.env` (tài khoản `postgres`).
  2. Kết nối tới Supabase dev, thực thi `0003_supabase_test_isolation.sql`.
  3. Tạo 4 bảng (`trip_states`, `memory_items`, `approval_records`, `trace_events`) và hàm `purge_expired_records()` bên trong schema `integration_test` (dựa trên DDL chuẩn từ `0001_init.sql`).
  4. Cấp quyền `ALL PRIVILEGES` trên toàn bộ bảng và hàm trong `integration_test` cho `app_test_role`.
  5. Tự động sinh `TEST_DATABASE_URL` (với user `app_test_role.<project_ref>`) và cập nhật/bổ sung vào `apps/backend/.env` (nếu chưa có).
  6. Kiểm tra kết nối thử bằng `TEST_DATABASE_URL`, xác thực `current_user == 'app_test_role'` và `current_schema == 'integration_test'`.

### 5.3. Cấu hình Backend (`src/configs/setting.py` & `.env.example`)
Mở rộng dataclass `Settings`:
```python
@dataclass(frozen=True)
class Settings:
    jwt_secret: str | None
    jwt_algorithm: str
    cors_allowed_origins: tuple[str, ...]
    database_url: str | None
    test_database_url: str | None
    test_db_schema: str
    qdrant_url: str | None
    qdrant_api_key: str | None
```
- `test_database_url`: đọc từ `getenv("TEST_DATABASE_URL")`.
- `test_db_schema`: đọc từ `getenv("TEST_DB_SCHEMA", "integration_test")`.

### 5.4. Hỗ trợ Schema trong `src/db.py`
Cập nhật `build_connect_args`:
```python
def build_connect_args(raw_url: str, *, schema: str | None = None) -> dict[str, object]:
    # ... logic xử lý sslmode và pgbouncer ...
    if schema:
        # validate schema name regex ^[a-zA-Z_][a-zA-Z0-9_]*$
        connect_args["server_settings"] = {"search_path": f"{schema},extensions,public"}
    return connect_args
```

### 5.5. Ranh giới Bảo vệ Unit Test
- Tất cả unit test trong `apps/backend/tests/` kế thừa `unittest.TestCase` hoặc `unittest.IsolatedAsyncioTestCase`.
- Trong `tests/`: `get_db` luôn được mock hoặc kiểm tra với `None`/in-memory.
- Thêm bài test xác minh `build_connect_args` với `schema` và đảm bảo unit test không bao giờ gọi tới database ngoài.

### 5.6. Harness Integration Test (`apps/backend/tests/integration/base.py`)
- Định nghĩa class `IsolatedSupabaseIntegrationTestCase(unittest.IsolatedAsyncioTestCase)`:
  - `asyncSetUp()`:
    1. Kiểm tra cấu hình `TEST_DATABASE_URL`. Nếu thiếu, raise `unittest.SkipTest("TEST_DATABASE_URL is not configured")`.
    2. Tạo `AsyncEngine` cho test với `poolclass=NullPool`.
    3. **Safety Gate:** Thực thi `SELECT current_schema(), current_user;`. Nếu `current_schema != 'integration_test'`, `raise RuntimeError("SAFETY ABORT: connection is not scoped to integration_test schema!")`.
    4. Xóa sạch dữ liệu test cũ (`TRUNCATE` các bảng trong `integration_test`).
  - Cung cấp `override_get_db()` để cắm vào `app.dependency_overrides[get_db]`.
  - Cung cấp JWT helper: `create_test_token(user_id: str) -> str`.
  - `asyncTearDown()`: Dọn dẹp session, dispose engine và reset dependency overrides.

### 5.7. Bộ Test Tích hợp Cô lập (`apps/backend/tests/integration/test_supabase_isolation.py`)
Bao gồm các kịch bản kiểm thử trực tiếp trên Supabase `integration_test`:
1. `test_schema_and_role_isolation`: Xác nhận user là `app_test_role`, schema là `integration_test`, và truy vấn ghi vào `public.trip_states` bị từ chối quyền (permission denied).
2. `test_cross_user_isolation`: Tạo trip và memory cho `user_alpha`. Xác minh `user_beta` truy vấn không bao giờ thấy dữ liệu của `user_alpha` (`0 cross-user leak`).
3. `test_cross_destination_isolation`: Tạo trip và trace cho `da-lat`. Truy vấn lọc theo `nha-trang` trả về rỗng (`0 cross-destination leak`).
4. `test_optimistic_concurrency_control`: Thử cập nhật bản ghi `trip_states` với `version` cũ, kiểm tra phát hiện conflict đúng chuẩn OCC.
5. `test_retention_purge_procedure`: Chèn các bản ghi thử nghiệm (trip soft-deleted, memory hết hạn, trace cũ), gọi hàm `purge_expired_records(p_now)` với timestamp tương lai và xác minh bản ghi hết hạn bị dọn sạch.

---

## 6. What's Left for the Builder

- Khởi tạo file migration `0003_supabase_test_isolation.sql`.
- Viết script `setup_test_db.py` và chạy trên Supabase shared dev để áp dụng schema và role.
- Cập nhật `setting.py`, `.env.example`, `.env` và `src/db.py`.
- Tạo thư mục `tests/integration/` với `base.py` và `test_supabase_isolation.py`.
- Chạy toàn bộ Unit Test và Integration Test để xác nhận 100% pass.
- Cập nhật tài liệu hướng dẫn và checklist trong `01-khoi-tao-nen-tang.md`.
