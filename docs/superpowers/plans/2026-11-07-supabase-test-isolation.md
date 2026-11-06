# Supabase Test Isolation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Khởi tạo schema `integration_test` và role `app_test_role` cô lập trên Supabase shared dev, hỗ trợ `TEST_DATABASE_URL` với cơ chế kiểm tra an toàn schema, bảo đảm unit test 100% logic thuần offline, và xây dựng bộ integration test kiểm chứng cô lập người dùng, điểm đến, OCC và retention purge.

**Architecture:** Sử dụng quyền quản trị (`postgres`) qua `DATABASE_URL` hiện có để tạo schema `integration_test` và role `app_test_role` bị thu hồi toàn bộ quyền trên `public`. Nâng cấp `src/db.py` và `Settings` để hỗ trợ `search_path` và `TEST_DATABASE_URL`. Xây dựng base test harness có Safety Gate kiểm tra `current_schema() == 'integration_test'` trước khi cho phép ghi dữ liệu, kết hợp dọn sạch dữ liệu test giữa các lần chạy và override `get_db()`.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0 (asyncio), asyncpg, Supabase Postgres 15+, unittest.

**Spec:** [docs/superpowers/specs/2026-11-07-supabase-test-isolation-design.md](file:///home/phamhoangthai/Documents/project/agentic-nhom-41/docs/superpowers/specs/2026-11-07-supabase-test-isolation-design.md)

## Global Constraints

- Tuân thủ Python 3.12 và lockfile `apps/backend/uv.lock`; không cài thêm thư viện phụ thuộc ngoài.
- FastAPI là lớp duy nhất kết nối database (D-04, D-15); không tạo domain hay repository layer.
- Unit test chạy độc lập hoàn toàn, không gọi mạng/database (thời gian chạy < 1s).
- Integration test chỉ được thao tác trong schema `integration_test`; tuyệt đối không được ghi/xóa trong schema `public`.
- Tuyệt đối không commit credentials, mật khẩu role test hay `.env` lên Git.

## Review Focus

1. **Safety Gate:** Nếu kết nối test trỏ nhầm vào `public` (hoặc `current_schema() != 'integration_test'`), harness phải ném lỗi dừng ngay lập tức (`raise RuntimeError`) trước khi thực hiện bất kỳ lệnh `TRUNCATE` hay `DELETE` nào.
2. **Role Privileges:** `app_test_role` phải bị `REVOKE ALL` trên mọi bảng trong `public`; thử nghiệm ghi vào `public` từ `app_test_role` phải sinh lỗi `InsufficientPrivilegeError` / `permission denied`.
3. **Cross-user Isolation:** Dữ liệu chuyến đi và bộ nhớ của `user_alpha` không bao giờ được trả về trong truy vấn của `user_beta` (0 cross-user leak).
4. **Cross-destination Isolation:** Dữ liệu của `da-lat` không bao giờ bị lẫn vào truy vấn lọc theo `nha-trang` (0 cross-destination leak).
5. **OCC Version Conflict:** Thử cập nhật bản ghi `trip_states` với `version` cũ phải không cập nhật dòng nào (`ROW_COUNT = 0`) và sinh lỗi xung đột.

---

### Task 1: Tạo Migration DDL và Script Khởi tạo Test DB (`setup_test_db.py`)

**Files:**
- Create: `apps/backend/migrations/0003_supabase_test_isolation.sql`
- Create: `apps/backend/scripts/setup_test_db.py`
- Test: `apps/backend/tests/test_setup_test_db.py`

**Interfaces:**
- Consumes: `DATABASE_URL` từ `src.configs.setting.get_settings()`
- Produces: Schema `integration_test`, role `app_test_role`, 4 tables trong `integration_test`, function `purge_expired_records`, và cấu hình `TEST_DATABASE_URL` trong `apps/backend/.env`.

- [ ] **Step 1: Viết test failing cho logic parse và cấu hình `TEST_DATABASE_URL` trong script**

```python
# apps/backend/tests/test_setup_test_db.py
import unittest
from scripts.setup_test_db import derive_test_database_url

class SetupTestDbTestCase(unittest.TestCase):
    def test_derive_test_database_url_pooler_mode(self) -> None:
        raw_url = "postgresql://postgres.myproject:mypassword@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role.myproject:test_password_123@", test_url)
        self.assertIn(":5432/postgres", test_url)

    def test_derive_test_database_url_standard_mode(self) -> None:
        raw_url = "postgresql://postgres:mypassword@localhost:5432/postgres"
        test_url = derive_test_database_url(raw_url, "test_password_123")
        self.assertIn("app_test_role:test_password_123@", test_url)
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Chạy: `cd apps/backend && uv run python -m unittest tests/test_setup_test_db.py -v`  
Kỳ vọng: FAIL (`ModuleNotFoundError: No module named 'scripts.setup_test_db'`)

- [ ] **Step 3: Tạo `0003_supabase_test_isolation.sql` và `scripts/setup_test_db.py`**

- `0003_supabase_test_isolation.sql`: chứa các câu lệnh DDL:
  - `CREATE SCHEMA IF NOT EXISTS integration_test;`
  - Tạo role `app_test_role` (nếu chưa có)
  - `ALTER ROLE app_test_role SET search_path = integration_test, extensions, public;`
  - `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_test_role;`
  - `REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM app_test_role;`
- `scripts/setup_test_db.py`:
  - Hàm `derive_test_database_url(raw_url: str, password: str) -> str`
  - Hàm `async def setup_test_db() -> int`:
    - Đọc `DATABASE_URL`
    - Sinh mật khẩu ngẫu nhiên an toàn cho `app_test_role`
    - Thực thi DDL tạo schema và role
    - Sao chép cấu trúc 4 bảng từ `0001_init.sql` vào schema `integration_test`
    - Cấp quyền `ALL PRIVILEGES ON ALL TABLES IN SCHEMA integration_test TO app_test_role`
    - Cập nhật dòng `TEST_DATABASE_URL=...` vào `apps/backend/.env`
    - Kết nối thử bằng `TEST_DATABASE_URL` và in xác nhận `('app_test_role', 'integration_test')`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Chạy: `cd apps/backend && uv run python -m unittest tests/test_setup_test_db.py -v`  
Kỳ vọng: PASS

- [ ] **Step 5: Commit task 1**

```bash
git add apps/backend/migrations/0003_supabase_test_isolation.sql apps/backend/scripts/setup_test_db.py apps/backend/tests/test_setup_test_db.py
git commit -m "feat(backend): add test schema and role setup migration and script"
```

---

### Task 2: Mở rộng `Settings` và Hỗ trợ `search_path` trong `src/db.py`

**Files:**
- Modify: `apps/backend/src/configs/setting.py`
- Modify: `apps/backend/.env.example`
- Modify: `apps/backend/src/db.py`
- Modify: `apps/backend/tests/test_db.py`

**Interfaces:**
- Consumes: Biến môi trường `TEST_DATABASE_URL`, `TEST_DB_SCHEMA`
- Produces: `Settings.test_database_url`, `Settings.test_db_schema`, `build_connect_args(raw_url, schema=...)`

- [ ] **Step 1: Viết test failing trong `tests/test_db.py` cho `build_connect_args` với `schema`**

Thêm vào `apps/backend/tests/test_db.py`:
```python
    def test_schema_sets_server_settings_search_path(self) -> None:
        args = build_connect_args("postgresql://u:p@h/db", schema="integration_test")
        self.assertEqual(
            args["server_settings"],
            {"search_path": "integration_test,extensions,public"},
        )

    def test_schema_validation_rejects_malicious_names(self) -> None:
        with self.assertRaises(ValueError):
            build_connect_args("postgresql://u:p@h/db", schema="integration_test; DROP SCHEMA public;")
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Chạy: `cd apps/backend && uv run python -m unittest tests/test_db.py -v`  
Kỳ vọng: FAIL (`TypeError: build_connect_args() got an unexpected keyword argument 'schema'`)

- [ ] **Step 3: Cập nhật `setting.py`, `.env.example`, và `src/db.py`**

- `setting.py`: Thêm `test_database_url: str | None` và `test_db_schema: str` (default `"integration_test"`).
- `.env.example`: Thêm dòng `TEST_DATABASE_URL=` và `TEST_DB_SCHEMA=integration_test`.
- `src/db.py`:
  - `build_connect_args(raw_url: str, *, schema: str | None = None) -> dict[str, object]`:
    - Kiểm tra `schema` với regex `^[a-zA-Z_][a-zA-Z0-9_]*$`, raise `ValueError` nếu không hợp lệ.
    - Gán `connect_args["server_settings"] = {"search_path": f"{schema},extensions,public"}`.

- [ ] **Step 4: Chạy test để xác nhận pass**

Chạy: `cd apps/backend && uv run python -m unittest tests/test_db.py -v`  
Kỳ vọng: PASS

- [ ] **Step 5: Commit task 2**

```bash
git add apps/backend/src/configs/setting.py apps/backend/.env.example apps/backend/src/db.py apps/backend/tests/test_db.py
git commit -m "feat(backend): support test_database_url, test_db_schema, and search_path connect args"
```

---

### Task 3: Đảm bảo Ranh giới Chặn cứng cho Unit Test (Không gọi Database)

**Files:**
- Modify: `apps/backend/tests/test_db.py`
- Test: Toàn bộ suite `tests/test_*.py`

**Interfaces:**
- Consumes: Môi trường chạy unit test
- Produces: 100% unit tests pass offline trong < 1 giây kể cả khi `.env` có `DATABASE_URL` thật.

- [ ] **Step 1: Viết test xác nhận unit test không kết nối database ngoài**

Thêm vào `apps/backend/tests/test_db.py`:
```python
    def test_unit_tests_run_without_calling_real_database(self) -> None:
        # Verify that get_engine is lazy and does not initiate connection on creation
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://mock_user:mock_pass@127.0.0.1:5432/mock_db"}):
            reset_engine()
            engine = get_engine()
            self.assertIsNotNone(engine)
            reset_engine()
```

- [ ] **Step 2: Chạy toàn bộ unit test hiện có để đo thời gian và xác minh không gọi network**

Chạy: `cd apps/backend && uv run python -m unittest discover -s tests -p "test_*.py" -v`  
Kỳ vọng: PASS toàn bộ các file `test_*.py` trong thư mục `tests/` với thời gian dưới 1 giây.

- [ ] **Step 3: Commit task 3**

```bash
git add apps/backend/tests/test_db.py
git commit -m "test(backend): verify lazy engine initialization for offline unit tests"
```

---

### Task 4: Xây dựng Integration Test Base Harness (`tests/integration/base.py`)

**Files:**
- Create: `apps/backend/tests/integration/__init__.py`
- Create: `apps/backend/tests/integration/base.py`
- Test: `apps/backend/tests/integration/test_safety_gate.py`

**Interfaces:**
- Consumes: `TEST_DATABASE_URL` từ settings
- Produces: `IsolatedSupabaseIntegrationTestCase` với `asyncSetUp` có Safety Gate, `override_get_db()`, `truncate_tables()`, và `create_test_jwt()`.

- [ ] **Step 1: Viết test failing cho Safety Gate trong `test_safety_gate.py`**

```python
# apps/backend/tests/integration/test_safety_gate.py
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from tests.integration.base import IsolatedSupabaseIntegrationTestCase

class SafetyGateTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_safety_gate_raises_when_schema_is_public(self) -> None:
        case = IsolatedSupabaseIntegrationTestCase()
        mock_conn = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchone.return_value = ("public", "postgres")
        mock_conn.execute.return_value = mock_result
        
        with self.assertRaises(RuntimeError) as ctx:
            await case._verify_schema_safety(mock_conn)
        self.assertIn("SAFETY ABORT", str(ctx.exception))
```

- [ ] **Step 2: Chạy test để xác nhận fail**

Chạy: `cd apps/backend && uv run python -m unittest tests/integration/test_safety_gate.py -v`  
Kỳ vọng: FAIL (`ModuleNotFoundError: No module named 'tests.integration.base'`)

- [ ] **Step 3: Triển khai `tests/integration/base.py`**

- Lớp `IsolatedSupabaseIntegrationTestCase(unittest.IsolatedAsyncioTestCase)`:
  - `_verify_schema_safety(conn)`: truy vấn `SELECT current_schema(), current_user`. Nếu `current_schema != 'integration_test'`, raise `RuntimeError("SAFETY ABORT: Schema is {current_schema}, expected 'integration_test'!")`.
  - `asyncSetUp()`:
    - Bỏ qua test nếu không có `TEST_DATABASE_URL` (`raise unittest.SkipTest(...)`).
    - Tạo `AsyncEngine` cho test với `poolclass=NullPool`.
    - Gọi `_verify_schema_safety()`.
    - Dọn sạch 4 bảng trong `integration_test`: `TRUNCATE TABLE trace_events, approval_records, memory_items, trip_states RESTART IDENTITY CASCADE`.
    - Tạo session maker và thiết lập `app.dependency_overrides[get_db] = self._override_get_db`.
  - `asyncTearDown()`:
    - Reset `app.dependency_overrides.clear()`.
    - `await self.test_engine.dispose()`.
  - `create_test_jwt(user_id: str) -> str`: sinh JWT hợp lệ cho user test.

- [ ] **Step 4: Chạy test để xác nhận pass**

Chạy: `cd apps/backend && uv run python -m unittest tests/integration/test_safety_gate.py -v`  
Kỳ vọng: PASS

- [ ] **Step 5: Commit task 4**

```bash
git add apps/backend/tests/integration/__init__.py apps/backend/tests/integration/base.py apps/backend/tests/integration/test_safety_gate.py
git commit -m "feat(backend): add isolated integration test base harness with safety gate"
```

---

### Task 5: Triển khai Bộ Test Tích hợp Cô lập trên Supabase Shared Dev

**Files:**
- Create: `apps/backend/tests/integration/test_supabase_isolation.py`

**Interfaces:**
- Consumes: `IsolatedSupabaseIntegrationTestCase`, SQLAlchemy Models (`TripStateModel`, `MemoryItemModel`, `ApprovalRecordModel`, `TraceEventModel`), `purge_expired_records`
- Produces: Bộ integration test chạy thật trên Supabase dev xác nhận 5 yêu cầu dữ liệu cốt lõi.

- [ ] **Step 1: Viết các ca kiểm thử tích hợp cô lập**

- `test_role_and_schema_isolation`:
  - Kiểm tra `SELECT current_user, current_schema()` trả về `('app_test_role', 'integration_test')`.
  - Thử thực thi `INSERT INTO public.trip_states ...` và xác nhận database từ chối quyền (`InsufficientPrivilegeError` / `permission denied`).
- `test_cross_user_isolation`:
  - Tạo trip của `user_alpha` và trip của `user_beta`.
  - Truy vấn với filter `user_id == 'user_alpha'` chỉ nhận đúng 1 kết quả, không lộ dữ liệu của `user_beta` (0 cross-user leak).
- `test_cross_destination_isolation`:
  - Tạo trip ở `da-lat`.
  - Truy vấn với filter `user_id == 'user_alpha'` và `destination_id == 'nha-trang'` trả về rỗng (0 cross-destination leak).
- `test_optimistic_concurrency_control`:
  - Tạo trip với `version = 1`.
  - Thực thi atomic compare-and-swap update với `expected_version = 1` -> thành công (`version = 2`).
  - Thực thi lần 2 với `expected_version = 1` -> không cập nhật dòng nào (`ROW_COUNT = 0`), kiểm chứng cơ chế chống ghi đè phiên resume.
- `test_retention_purge_procedure`:
  - Chèn 1 trip soft-deleted (`deleted_at = NOW() - INTERVAL '2 days'`) và 1 memory hết hạn (`expires_at = NOW() - INTERVAL '1 day'`).
  - Gọi `SELECT * FROM purge_expired_records(NOW())`.
  - Xác nhận trip và memory đã bị xóa hoàn toàn khỏi bảng.

- [ ] **Step 2: Commit task 5**

```bash
git add apps/backend/tests/integration/test_supabase_isolation.py
git commit -m "test(backend): add Supabase isolation integration tests for owner, dest, OCC, and retention"
```

---

### Task 6: Chạy Setup Script trên Supabase Shared Dev, Kiểm thử Toàn bộ và Cập nhật Tài liệu

**Files:**
- Modify: `apps/backend/README.md`
- Modify: `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`

- [ ] **Step 1: Chạy `scripts/setup_test_db.py` để khởi tạo schema & role thật trên Supabase**

Chạy: `cd apps/backend && uv run python scripts/setup_test_db.py`  
Kỳ vọng: Tạo thành công schema `integration_test`, role `app_test_role`, 4 bảng, hàm retention và gán `TEST_DATABASE_URL` vào `apps/backend/.env`.

- [ ] **Step 2: Chạy bộ Integration Test trên Supabase shared dev**

Chạy: `cd apps/backend && uv run python -m unittest discover -s tests/integration -t . -p "test_*.py" -v`  
Kỳ vọng: 100% tests PASS với `app_test_role` trên schema `integration_test`.

- [ ] **Step 3: Chạy toàn bộ Unit Test suite**

Chạy: `cd apps/backend && uv run python -m unittest discover -s tests -p "test_*.py" -v`  
Kỳ vọng: 100% tests PASS, offline, < 1 giây.

- [ ] **Step 4: Cập nhật tài liệu `apps/backend/README.md` và `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`**

- Thêm mục hướng dẫn chạy Unit Test và Integration Test độc lập vào `apps/backend/README.md`.
- Đánh dấu hoàn thành checklist trong `01-khoi-tao-nen-tang.md`:
  `- [X] Tạo schema và tài khoản test cô lập trên Supabase shared dev; integration test override get_db() bằng session cô lập, unit test không gọi database.`

- [ ] **Step 5: Commit task 6**

```bash
git add apps/backend/README.md docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md
git commit -m "docs: document test isolation commands and mark PS1.1.4 task complete"
```
