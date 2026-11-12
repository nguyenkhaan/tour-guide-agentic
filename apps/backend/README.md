# Backend

FastAPI service for the Tour Guide Agent MVP (Python 3.12, SQLAlchemy async + asyncpg).

## Setup

```sh
uv sync
cp .env.example .env   # then fill DATABASE_URL, ACCESS_SECRET and REFRESH_SECRET; .env is never committed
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

2. Apply the schema migrations with the tracked runner (see `migrations/README.md`):
   ```sh
   uv run python scripts/migrate.py status
   uv run python scripts/migrate.py upgrade
   ```
   `0002`'s `auth.uid()` policies are removed again by `0005` (D-18); `0006` aborts
   with a readable error if P1 tables hold rows whose `user_id` is missing from `users`.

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
# (replays 0001, 0005, 0006, 0007 into integration_test; re-runs apply only missing versions)
# Keeps the shared app_test_role password when .env already has TEST_DATABASE_URL.
uv run python scripts/setup_test_db.py

# Issue a new shared app_test_role password (writes it to .env; everyone else must update)
uv run python scripts/setup_test_db.py --rotate-password
```

`app_test_role` có một mật khẩu dùng chung cho cả nhóm. Script chỉ đổi mật khẩu khi `.env` chưa có `TEST_DATABASE_URL` hoặc khi chạy với `--rotate-password`. Sau khi đổi, người chạy chia sẻ `TEST_DATABASE_URL` mới qua password manager của nhóm, không gửi qua chat hoặc commit. Người đã có giá trị dùng chung chỉ cần dán vào `.env` rồi chạy script không cờ để áp migration còn thiếu.

## Backend harness

Harness P1 là LangGraph graph `load_skill → prepare_facts → generate_result` trong `src/agentic/workflows/harness/`. `create_harness_workflow` ở `src/agentic/workflows/harness/graph.py` nhận `AuthenticatedRunContext` do server tạo và `AsyncSession` của request, rồi ghép model LangChain (`src/agentic/model/`), tool gateway (`src/agentic/tools/`), skill registry (`src/agentic/skills/`) và trace sink (`src/agentic/trace/`). Không truyền owner hoặc actor lấy từ body của client. Caller quản lý commit/rollback của use case. Intake UC-01 nằm trong `src/agentic/workflows/intake/` với state ở `src/agentic/state/intake.py`.

`src/services/destination_registry.py` đọc manifest thật trong `data/destinations/`. `GET /api/destinations` chỉ trả năm trường công khai của manifest đang bật; lỗi manifest trả envelope `503`. Việc catalog đọc được manifest không chứng nhận điểm đến đã vượt cổng dữ liệu/eval D-14. `FixtureDestinationRegistry` trong `src/modules/mocks/fixture_destination_registry.py` chỉ đọc fixture eval cho mock và `scripts/run_eval.py`; nó không phải registry của agent tool.

Tool gateway cấp sáu tool đọc `search_poi`, `get_poi`, `get_opening_hours`, `check_restricted_area`, `get_weather_forecast` và `get_travel_time`. Địa điểm lấy từ run context; POI phải đúng namespace. Giá/giờ chưa xác minh được giữ `null`. Các restriction hiện chỉ có pin địa danh, nên kết quả là `unknown` và không xác nhận an toàn. Reviewer không có booking, state-write hoặc memory-write. Nội dung bên ngoài không thể thêm quyền.

Workflow gọi tool qua `AgentToolRegistry.invoke` với `TraceRecorder` theo request để lưu nguồn, thời điểm lấy, trạng thái cache/fallback và lỗi đã chuẩn hóa. Trace không lưu raw provider payload, tọa độ POI hoặc API key.

Weather dùng Open-Meteo HTTPS thật, timeout 10 giây, tối đa một retry, cache 30 phút có khóa địa điểm/ngày/data version. Cache hết hạn không được dùng thay forecast. Tọa độ chỉ lấy từ bounds công khai của manifest; DTO không nhận vị trí người dùng. Ngày ngoài forecast horizon trả `unavailable`. Provider trả dữ liệu bất thường thì trả `invalid_data`. `Retry-After` quá 10 giây trả `unavailable` ngay, không retry sớm hơn thời gian provider yêu cầu.

Routing dùng openrouteservice qua allowlist HTTPS với `ORS_API_KEY` chỉ trên backend. Tool nhận hai POI cùng địa điểm và mode `walking`/`driving`, timeout 10 giây, tối đa một retry. Kết quả có nguồn, `calculated_at`, `cache_at` và `fallback_used`; cache POI-to-POI giữ 7 ngày theo `destination_id` và data version. Khi provider lỗi, tool chỉ dùng bản ghi matrix theo manifest còn hạn, đúng nguồn/URL ORS và không trùng tuyến. Hai file matrix hiện chứa các tuyến ORS xác minh được giữa POI demo; cặp không có route trả `unavailable` khi provider lỗi. Làm mới từ `apps/backend` bằng `uv run --locked python scripts/build_travel_matrix.py --destination <destination_id>` trước khi cache hết hạn. Refresh từng phần giữ các tuyến cũ còn hạn; nếu mọi lời gọi ORS đều thất bại, file hiện có được giữ nguyên.

`check_restricted_area` hỗ trợ hình học circle/polygon cho cảnh báo có nguồn chính thức đã duyệt và thời hạn còn hiệu lực theo D-11. Bộ restriction hiện có chỉ là candidate với pin địa danh, nên vẫn trả `unknown` và không khẳng định an toàn.

Model sinh văn bản đi qua lớp LangChain trong `src/agentic/model/`. `AGENT_MODEL_PROVIDER` (một giá trị trong `SUPPORTED_PROVIDERS`, hiện là `openrouter,openai,anthropic`), `AGENT_MODEL` và `AGENT_API_KEY` chọn provider/model/key; đổi provider hoặc model chỉ cần sửa `.env`, không sửa workflow. `init_chat_model` tắt retry của SDK (với OpenRouter, factory còn đặt `RetryConfig("none")` vì SDK mặc định tự retry tới 1 giờ, và truyền timeout theo mili giây); mỗi lần gọi còn bị `asyncio.timeout` cắt đúng `AGENT_TIMEOUT_MS`; `with_transient_retry` chỉ retry tối đa `AGENT_MAX_RETRIES` (0 hoặc 1) lần và chỉ với lỗi tạm thời (timeout, lỗi kết nối, 429, 5xx); sai key/quyền (401/403) và lỗi khác dừng ngay. Timeout lấy từ `AGENT_TIMEOUT_MS`. OpenAI/OpenRouter dùng JSON Schema strict, Anthropic dùng tool calling; mọi output đều được validate lại bằng Pydantic, sai schema trả `invalid_data`. Key chỉ đọc từ môi trường backend, không nằm trong `repr`, prompt hay trace. Điền secret thật vào `.env` không được commit; `.env.example` không chứa secret thật. Harness P1 chỉ gửi destination ID, POI ID và trạng thái weather; intake chỉ gửi lời người dùng đã che email, số điện thoại, giấy tờ và tọa độ. Usage lấy từ provider; thiếu usage giữ `null` và `token_source=unavailable`. `GEMINI_API_KEY` chỉ dành cho embedding D-05.

Planner UC-02 (`POST /api/trips/{trip_id}/itinerary`, D-21) chạy graph `src/agentic/workflows/planning/`: model chỉ nhận POI ID/tên/danh mục/tag/giờ mở cửa, tóm tắt thời tiết và profile (không có tọa độ, không có `mobility_notes`), trả thứ tự điểm và giờ; giá, giờ mở cửa và thời gian di chuyển do server điền. Tool `get_travel_time` (PS2.1.2) gọi openrouteservice tại `api.heigit.org` bằng `ORS_API_KEY` (vẫn đọc tên cũ `OPENROUTESERVICE_API_KEY`), timeout 10 giây, retry một lần, cache 7 ngày; thiếu key hoặc provider lỗi thì dùng travel matrix có nguồn còn hạn (`fallback_used=true`). Không có cả hai thì chặng đó thành `travel_status=unverified` và validator ghi `travel_time_unverified`; một lần lập lịch chỉ thử provider một lần khi provider sập. Một request lập lịch có thể mất vài phút (tối đa 4 vòng model).

Chạy thử harness với model và tool thật (cần `AGENT_API_KEY` trong `.env`; trace chỉ in ra màn hình, không ghi database):

```bash
uv run python scripts/smoke_harness.py                  # mọi destination đang bật
uv run python scripts/smoke_harness.py --destination da-lat --date 2026-11-12
```

Mỗi destination in một dòng JSON có `status` pass/fail, kết quả harness và trace đã lọc; exit code khác 0 khi thiếu cấu hình, lỗi provider/tool hoặc sai thứ tự trace. `openrouter/free` chỉ là bằng chứng dev; eval/release phải ghi một model slug cố định.

Skill duy nhất được nạp là `skills/itinerary-planning/`, gồm `SKILL.md` và `contract.json`. Checker kiểm tên, mô tả, khi dùng, schema, bước làm, ràng buộc, ví dụ, final check và từ chối file script/nội dung thực thi. Skill P1 chuẩn bị POI và forecast, trả `requires_planner_validation`; chưa phải planner/validator UC-02.

Mọi lần harness gọi tool, skill hoặc model đều ghi event qua `TraceRecorder` (`src/agentic/trace/`). `skill_call` giữ thời điểm bắt đầu và là `parent_event_id` của hai `tool_call`, nên trace sắp theo thời gian là `skill_call → tool_call → tool_call → model_call`. Skill hoặc tool bị từ chối (actor không có quyền, ngoài allowlist) ghi một event `guardrail` với `decision=denied` và `rule`, không ghi tên do client gửi. Intake UC-01 ghi `model_call` ở node `extract_profile`. Trace chỉ chứa metadata trong allowlist của `TracePayload`, ghi vào `trace_events` với kiểm tra owner/trip/destination tại database và không tự commit. Cache provider dùng chung trong process và session database được cấp theo request.

Repo đã có session database và migration cho bảng `trace_events`. Câu INSERT hiện tại của `DatabaseTraceSink` dùng `event_json`, còn migration dùng `payload` và yêu cầu `node` cùng `event_type` theo danh sách giá trị của bảng. Cần đồng bộ sink với schema trước khi dùng để ghi trace vào Supabase. Test hiện có dùng session giả để kiểm điều kiện chuyến đi còn hạn, khớp owner và destination, cùng thời hạn lưu trace 14 ngày. Việc ghi trace thật từ harness vào Supabase chưa được kiểm chứng.

Test backend theo D-12, từ root chuyển vào `apps/backend/` rồi chạy:

```powershell
uv run --locked python -m unittest discover -s tests -v
```

Test dùng HTTP transport giả lập để bơm lỗi, không gọi cloud chung. Xem báo cáo `docs/reports/PS1.1.7-harness.md` và trace synthetic `docs/traces/PS1.1.7-harness-synthetic.jsonl`. `tzdata` được khóa vì Python Windows không có sẵn dữ liệu múi giờ IANA.
