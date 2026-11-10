# Backend

FastAPI service for the Tour Guide Agent MVP (Python 3.12, SQLAlchemy async + asyncpg).

## Setup

```sh
uv sync
cp .env.example .env   # then fill DATABASE_URL and JWT_SECRET; .env is never committed
```

## Database (Supabase Postgres)

The project uses a managed **Supabase Postgres** instance (PostgreSQL 15+) for state, memory, approvals, and traces (per D-04):

1. Retrieve the connection string from your Supabase Dashboard: **Project Settings** → **Database** → **Connection string** (URI).
   - Use the **Connection Pooler** (IPv4 supported).
   - Port `5432` for session mode:
     ```
     DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:5432/postgres
     ```
   - Port `6543` for transaction mode (add `?pgbouncer=true` to disable prepared-statement caching):
     ```
     DATABASE_URL=postgresql://postgres.<project-ref>:<db-password>@aws-0-<region>.pooler.supabase.com:6543/postgres?pgbouncer=true
     ```

2. Apply the schema migrations (see `migrations/README.md`):
   ```sh
   export $(grep -v '^#' .env | xargs)
   psql "$DATABASE_URL" -f migrations/0001_init.sql
   psql "$DATABASE_URL" -f migrations/0002_supabase_rls_cron.sql
   ```
   *(Alternatively, execute the SQL statements in the Supabase Dashboard **SQL Editor**).*

## Database Architecture

- Connection is a single `DATABASE_URL` connection string (see `docs/design/database.md`).
  `src/db.py` rewrites `postgresql://` / `postgres://` to `postgresql+asyncpg://`,
  maps `sslmode=` to an asyncpg SSL context, and disables prepared-statement caching
  for `pgbouncer=true` (Supabase pooler) URLs.
- `get_db()` yields one request-scoped `AsyncSession`; services own the transaction.
- Persistence models in `src/models/` mirror the four MVP tables: `trip_states`,
  `memory_items`, `approval_records`, `trace_events`.
- Schema migrations live in `migrations/` — see `migrations/README.md` for apply order.
- The retention purge job (D-08) is scheduled on Supabase via `pg_cron` (see `migrations/0002_supabase_rls_cron.sql`),
  and can also be executed manually via `uv run python scripts/run_retention.py` calling `purge_expired_records()`.

## Vector Store (Qdrant Cloud)

The project uses **Qdrant Cloud Free** for cross-lingual knowledge retrieval and narration with citations (UC-03, per D-05).
FastAPI is the sole layer connecting to Qdrant Cloud via HTTPS and API key.

### Configuration
1. Retrieve cluster credentials from Qdrant Cloud Console:
   - **Cluster URL:** `https://<cluster-id>.<region>.cloud.qdrant.io:6333`
   - **API Key:** Under Data Access Control / API Keys.
2. Put them in your local `.env` (never commit keys to git):
   ```env
   QDRANT_URL=https://<cluster-id>.<region>.cloud.qdrant.io:6333
   QDRANT_API_KEY=<your-api-key>
   ```
3. Test connection safely:
   ```sh
   uv run python scripts/check_qdrant.py
   ```

### Cluster Recreate Runbook
Because free tier clusters can be suspended after 1 week of inactivity or deleted after 4 weeks, Qdrant is treated as a **reproducible index**, while authoritative corpus and manifests live in repo (`data/`):

1. **Create new cluster:** In Qdrant Cloud Console, create a new 1-node Free Tier cluster.
2. **Issue API key:** Generate a cluster API key with read/write access.
3. **Update secrets:** Update `QDRANT_URL` and `QDRANT_API_KEY` in `apps/backend/.env` and CI/Cloud secret stores.
4. **Verify connectivity:** Run `uv run python scripts/check_qdrant.py` (ensure exit code 0).
5. **Collection schema:** When initializing collections (Phase 2.2):
   - Vector configuration: `size=768`, `distance=Distance.COSINE` (aligned with Gemini Embedding 2).
   - Mandatory payload indexes: `destination_id` (keyword), `poi_id` (keyword), `lang` (keyword), `doc_id` (keyword).
6. **Re-ingest corpus:** Run the idempotent ingestion script from `data/destinations/<destination_id>/...` and verify UC-03 eval before serving traffic.

## Commands

```sh
uv run python main.py                                   # start the API on :4000
uv run python scripts/check_qdrant.py                   # test Qdrant Cloud connection
uv run python scripts/check_db.py                       # test Supabase connection

# Run offline unit test suite (fast, <1s, 0 database calls)
uv run python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db

# Run isolated database integration tests on Supabase shared dev (schema: integration_test)
uv run python -m unittest discover -s tests/integration -t . -p "test_*.py" -v

# Setup / migrate isolated test schema and role on Supabase shared dev
uv run python scripts/setup_test_db.py
```

## Backend harness

Harness P1 nằm trong `src/workflows/harness.py`. `create_harness` ở `src/workflows/harness_factory.py` nối registry, provider HTTP và trace sink cho service/workflow phía FastAPI. Truyền `RunContext` do server tạo, `AsyncSession` của request và subject đã được `get_authenticated_subject` xác thực; không truyền owner hoặc actor lấy từ body của client. Caller quản lý commit/rollback của use case.

`src/services/destination_registry.py` đọc manifest thật trong `data/destinations/`. `GET /api/destinations` chỉ trả năm trường công khai của manifest đang bật; lỗi manifest trả envelope `503`. Việc catalog đọc được manifest không chứng nhận điểm đến đã vượt cổng dữ liệu/eval D-14. Registry cũ trong `src/tools/destination_registry.py` chỉ phục vụ fixture/mock và được giữ tương thích với eval hiện có.

Tool gateway chỉ cấp `search_poi` và `get_weather_forecast`, có input/output schema và quyền đọc. Địa điểm phải khớp run context; POI phải đúng namespace. Giá/giờ chưa xác minh được giữ `null`. Reviewer không có booking, state-write hoặc memory-write. Nội dung bên ngoài không thể thêm quyền.

Weather dùng Open-Meteo HTTPS thật, timeout 10 giây, tối đa một retry, cache 30 phút có khóa địa điểm/ngày/data version. Cache hết hạn không được dùng thay forecast. Tọa độ chỉ lấy từ bounds công khai của manifest; DTO không nhận vị trí người dùng. Ngày ngoài forecast horizon trả `unavailable`. Provider trả dữ liệu bất thường thì trả `invalid_data`. `Retry-After` quá 10 giây trả `unavailable` ngay, không retry sớm hơn thời gian provider yêu cầu.

Gemini dùng model D-03, JSON Schema từ Pydantic và validate lại output trước khi trả. `GEMINI_API_KEY` chỉ đọc từ môi trường backend, gửi trong header HTTPS, không nằm trong URL/prompt/trace. Điền secret thật vào `.env` không được commit; `.env.example` không chứa secret thật. Phiên bản P1 chỉ nhận destination ID, POI ID và trạng thái weather; không nhận prompt tự do, PII, sức khỏe, memory riêng hay tọa độ. Usage lấy từ provider; thiếu usage giữ `null` và `token_source=unavailable`.

Skill duy nhất được nạp là `skills/itinerary-planning/`, gồm `SKILL.md` và `contract.json`. Checker kiểm tên, mô tả, khi dùng, schema, bước làm, ràng buộc, ví dụ, final check và từ chối file script/nội dung thực thi. Skill P1 chuẩn bị POI và forecast, trả `requires_planner_validation`; chưa phải planner/validator UC-02.

Mọi lần workflow gọi tool, skill hoặc model đều qua `Harness` để ghi event. Trace chỉ chứa metadata đã qua schema. Tên tool hoặc skill bị từ chối được ghi là `denied`. Cache provider dùng chung trong process và session database được cấp theo request.

Repo đã có session database và migration cho bảng `trace_events`. Câu INSERT hiện tại của `DatabaseTraceSink` dùng `event_json`, còn migration dùng `payload` và yêu cầu `node` cùng `event_type` theo danh sách giá trị của bảng. Cần đồng bộ sink với schema trước khi dùng để ghi trace vào Supabase. Test hiện có dùng session giả để kiểm điều kiện chuyến đi còn hạn, khớp owner và destination, cùng thời hạn lưu trace 14 ngày. Việc ghi trace thật từ harness vào Supabase chưa được kiểm chứng.

Test backend theo D-12, từ root chuyển vào `apps/backend/` rồi chạy:

```powershell
uv run --locked python -m unittest discover -s tests -v
```

Test dùng HTTP transport giả lập để bơm lỗi, không gọi cloud chung. Xem báo cáo `docs/reports/PS1.1.7-harness.md` và trace synthetic `docs/traces/PS1.1.7-harness-synthetic.jsonl`. `tzdata` được khóa vì Python Windows không có sẵn dữ liệu múi giờ IANA.
