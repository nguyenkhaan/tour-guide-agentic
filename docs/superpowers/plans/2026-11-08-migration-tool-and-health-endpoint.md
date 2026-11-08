# Implementation Plan: Migration Tool & FastAPI Readiness Health Endpoint

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai công cụ migration hỗ trợ upgrade/downgrade (cho database PostgreSQL/Supabase) kèm migration rỗng kiểm thử, và bổ sung endpoint FastAPI kiểm tra readiness/health của Supabase & Qdrant an toàn, cập nhật OpenAPI và test đầy đủ.

**Architecture:**
1. Migration engine trong `src/core/migrations.py` quản lý bảng `schema_migrations`, parse SQL script an toàn (dollar quotes), chạy `upgrade` và `downgrade` theo version. Script CLI `scripts/migrate.py` cung cấp giao diện dòng lệnh (`status`, `upgrade`, `downgrade`). Thêm các file rollback `*.down.sql` và migration rỗng `0004_empty_migration.sql` / `0004_empty_migration.down.sql`.
2. Health Readiness trong `src/api/routes/health.py` và DTO trong `src/api/dtos/health.py` tích hợp `check_database_connection` và `check_qdrant_connection`. Expose `GET /api/health/readiness` trả mã 200 khi healthy và 503 khi unavailable, không lộ credentials. Đồng bộ OpenAPI và TypeScript schema cho mobile.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy (asyncpg), Pydantic v2, Bun / openapi-typescript.

**Spec / Requirements:**
- `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (PS1.1.4)
- `docs/product/decisions.md` (D-02, D-12, D-15, D-17)
- `docs/design/contracts.md` (API envelope & prefix `/api`)
- `apps/backend/AGENTS.md` (an toàn credentials, test isolation)

## Global Constraints
- Prefix API bắt buộc là `/api`.
- Không làm lộ credentials, password, JWT, hoặc API key trong response hoặc logs.
- Không tự ý thêm dependencies không cần thiết vào `pyproject.toml` (tận dụng SQLAlchemy + asyncpg đã có).
- Đồng bộ `openapi.json` và generated TypeScript schema cho mobile; bảo đảm `bun run api:check-generated` và mobile tests pass.

---

### Task 1: Thiết kế DTO và Endpoint Health Readiness trên FastAPI

**Files:**
- Modify: `apps/backend/src/api/dtos/health.py`
- Modify: `apps/backend/src/api/routes/health.py`
- Test: `apps/backend/tests/test_health_endpoint.py`

**Interfaces:**
- Consumes: `src.db.check_database_connection`, `src.tools.qdrant.check_qdrant_connection`
- Produces: `ComponentHealth`, `ReadinessResponse`, route `GET /api/health/readiness`

- [ ] **Step 1: Viết test cho health readiness endpoint (`tests/test_health_endpoint.py`)**
  - Test case: Database & Qdrant đều healthy -> HTTP 200, status "ok".
  - Test case: Database fail -> HTTP 503, status "unavailable", detail database failed, redacted secret.
  - Test case: Qdrant fail -> HTTP 503, status "unavailable", detail qdrant failed, redacted secret.
  - Test case: OpenAPI schema mô tả đúng `ReadinessResponse`.
- [ ] **Step 2: Chạy test để xác nhận FAIL (red)**
- [ ] **Step 3: Cập nhật DTO `src/api/dtos/health.py` và route `src/api/routes/health.py`**
- [ ] **Step 4: Chạy lại test để xác nhận PASS (green)**

---

### Task 2: Đồng bộ OpenAPI và Generated Client cho Mobile

**Files:**
- Modify: `apps/mobile/openapi.json`
- Modify: `apps/mobile/src/api/generated/schema.ts`

- [ ] **Step 1: Export OpenAPI từ backend sang mobile**
  - Run: `cd apps/mobile && bun run api:generate`
- [ ] **Step 2: Kiểm tra tính toàn vẹn**
  - Run: `cd apps/mobile && bun run api:check-generated`
  - Run: `cd apps/mobile && bun run test`

---

### Task 3: Xây dựng Migration Engine & CLI hỗ trợ Upgrade/Downgrade

**Files:**
- Create: `apps/backend/src/core/migrations.py`
- Create: `apps/backend/scripts/migrate.py`
- Create: `apps/backend/migrations/0001_init.down.sql`
- Create: `apps/backend/migrations/0002_supabase_rls_cron.down.sql`
- Create: `apps/backend/migrations/0003_supabase_test_isolation.down.sql`
- Create: `apps/backend/migrations/0004_empty_migration.sql`
- Create: `apps/backend/migrations/0004_empty_migration.down.sql`
- Modify: `apps/backend/migrations/README.md`
- Test: `apps/backend/tests/test_migrations.py`

**Interfaces:**
- Consumes: `src.db.get_engine`, `src.configs.setting.get_settings`
- Produces: `apply_migrations(engine, target=None)`, `rollback_migrations(engine, steps=1, target=None)`, `get_migration_status(engine)`, CLI `python scripts/migrate.py [status|upgrade|downgrade]`

- [ ] **Step 1: Viết test cho Migration Engine (`tests/test_migrations.py`)**
  - Test parse migration files và sắp xếp theo version.
  - Test tạo bảng `schema_migrations` tự động nếu chưa có.
  - Test `upgrade` áp dụng migration rỗng `0004_empty_migration.sql` và ghi nhận version.
  - Test `downgrade` hoàn tác migration rỗng `0004_empty_migration.down.sql` và xóa version khỏi `schema_migrations`.
  - Test CLI argument handling cho `status`, `upgrade`, `downgrade`.
- [ ] **Step 2: Chạy test để xác nhận FAIL (red)**
- [ ] **Step 3: Triển khai `src/core/migrations.py` và `scripts/migrate.py`**
- [ ] **Step 4: Tạo các file `*.down.sql` và `0004_empty_migration`**
- [ ] **Step 5: Chạy test xác nhận PASS (green)**

---

### Task 4: Cập nhật tài liệu và Chạy toàn bộ Verification Suite

**Files:**
- Modify: `apps/backend/migrations/README.md`
- Modify: `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (check off migration task in PS1.1.4)
- Verification: Chạy toàn bộ backend test suite (67+ tests) & mobile test suite.
