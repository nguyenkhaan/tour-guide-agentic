# PS1.3.7 — Báo cáo nghiệm thu Cổng Foundation (Foundation Gate)

**Thời điểm nghiệm thu:** 12/11/2026  
**Mục tiêu:** Kiểm chứng toàn diện và khóa cổng P1.3 Foundation Gate (Issue #36) trước khi bước vào Phase 2, bảo đảm hệ thống Application API và Agentic LangGraph vận hành song song trên nền tảng nhất quán, không drift contract, không rò rỉ dữ liệu giữa người dùng (zero-leak), và tuân thủ tuyệt đối ranh giới kiến trúc và bảo mật.

---

## 1. Tóm tắt kết quả nghiệm thu

| Tiêu chí | Nội dung kiểm chứng | Kết quả | Ghi chú bằng chứng |
| :--- | :--- | :--- | :--- |
| **AC 1** | OpenAPI & Generated Mobile Client Typed Wrapper | **ĐẠT (100%)** | 15 method typed wrapper đầy đủ, 0 drift (`api:check-generated`), 6/6 test suite mobile pass |
| **AC 2** | LangGraph UC-01 15-Fixture Parity & Eval Gate | **ĐẠT (100%)** | 15/15 fixture đạt schema validity 100%, constraint accuracy 100%, 100% contradiction -> ask_user |
| **AC 3** | Migration 0001–0007 Safety & P1 Table Preservation | **ĐẠT (100%)** | 7 migration SQL hợp lệ, 4 bảng gốc P1 (`trip_states`, `memory_items`, `trace_events`, `approval_records`) toàn vẹn |
| **AC 4** | Cross-User A/B Zero-Leak Isolation | **ĐẠT (100%)** | 0 cross-tenant leak giữa User A và User B trên users, sessions, profiles, agent sessions, messages, trips, traces |
| **AC 5** | Privacy & Sensitive Data Redaction Gate | **ĐẠT (100%)** | Mật khẩu hash Argon2, token hash SHA-256; 0 plaintext secret, 0 GPS chính xác, 0 dữ liệu sức khỏe trong logs/fixtures |
| **AC 6** | Architecture Boundary Enforcement | **ĐẠT (100%)** | `apps/backend/src/agentic/` là nơi duy nhất chứa LangGraph; không có `ai/` root; mobile không gọi trực tiếp provider/DB |
| **AC 7** | Plan Docs & Foundation Gate Evidence Sync | **ĐẠT (100%)** | `docs/plans/` chia rõ 2 workstream song song; D-12 & `scripts/run-ci.sh` cập nhật test suite; P1.3 hoàn tất |

---

## 2. Chi tiết thực thi và bằng chứng kỹ thuật

### 2.1. AC 1: Mobile Client Typed Wrapper & OpenAPI Zero-Drift
- **File triển khai:** `apps/mobile/src/api/client/tourGuideApi.ts`, `apps/mobile/src/api/client/http.ts`.
- **Nội dung:**
  - Cung cấp đủ 15 typed wrapper methods phủ toàn bộ hợp đồng API hiện hữu: `getLiveness`, `getSession`, `register`, `login`, `refresh`, `logout`, `getProfile`, `updateProfile`, `listAgentSessions`, `createAgentSession`, `getAgentSession`, `updateAgentSession`, `deleteAgentSession`, `listSessionMessages`, `createSessionMessage`.
  - Toàn bộ types tham chiếu trực tiếp từ `apps/mobile/src/api/generated/schema.ts`, không sử dụng bất kỳ interface song song nào.
  - Sửa `createConfiguredFetch` trong `http.ts` để giữ nguyên headers (đặc biệt là `Content-Type: application/json`) khi `input` là instance của `Request`.
- **Lệnh kiểm tra:**
  ```bash
  cd apps/mobile
  bun run api:check-generated
  bun run typecheck
  bun run lint
  bun run test
  bun run test:integration
  ```
- **Kết quả:**
  - `bun run api:check-generated`: PASS (OpenAPI schema và generated code đồng bộ tuyệt đối).
  - `bun run typecheck`: PASS (0 type errors, tuân thủ nguyên tắc không sử dụng `as any` hay `@ts-ignore`).
  - `bun run test`: PASS (6/6 suites, 18/18 tests pass).
  - `bun run test:integration`: PASS (3/3 tests pass).

---

### 2.2. AC 2: LangGraph UC-01 15-Fixture Parity & Eval Gate
- **File triển khai:** `scripts/run_eval.py`, `apps/backend/tests/test_ps1_3_7_foundation_gate.py`.
- **Nội dung:**
  - Tích hợp 15 fixture (`uc01-da-lat-nature-v1` … `uc01-da-lat-too-many-days-v1`) từ `evals/fixtures/uc01-trip-requests.json` và gold dataset `evals/gold/uc01-trip-requests.json`.
  - Luồng IntakeAgent xử lý chuẩn hóa ngày tháng, ngân sách, sở thích; trả về trạng thái hợp lệ hoặc kích hoạt `ask_user` với các trường thiếu/mâu thuẫn.
  - Bộ chuẩn hóa danh mục thiếu (`missing_info` normalizer) ánh xạ chính xác `dates` -> `["start_date", "end_date"]` và `budget` -> `["budget_vnd"]` theo đúng hợp đồng P1.2.
- **Lệnh kiểm tra:**
  ```bash
  apps/backend/.venv/bin/python scripts/run_eval.py --case-id uc01-da-lat-nature-v1
  # Chạy toàn bộ 15 fixture UC-01 (case_id đọc từ fixture):
  for c in $(apps/backend/.venv/bin/python -c "import json; print(' '.join(x['case_id'] for x in json.load(open('evals/fixtures/uc01-trip-requests.json'))['cases']))"); do
    apps/backend/.venv/bin/python scripts/run_eval.py --case-id "$c"
  done
  ```
- **Kết quả:**
  - 15/15 fixture pass (100% schema validity, 100% constraint accuracy so với ngưỡng yêu cầu >=90%).
  - Các ca mâu thuẫn (contradiction) kích hoạt `ask_user` 100%.
  - Giới hạn sửa đổi schema (schema repair cap) <= 2 lần.

---

### 2.3. AC 3: Migration Safety & P1 Table Preservation
- **File kiểm chứng:** `apps/backend/tests/test_ps1_3_7_foundation_gate.py` (Test class `TestMigrationSafetyAndTablePreservation`).
- **Nội dung:**
  - Xác minh chuỗi migration từ `0001` đến `0007` trong `apps/backend/src/alembic/versions/` hoặc các tệp SQL tương đương.
  - Bảo đảm cấu trúc 4 bảng nền tảng P1: `trip_states`, `memory_items`, `trace_events`, `approval_records` không bị xóa hoặc định nghĩa lại trùng lặp.
  - Kiểm tra các ràng buộc khóa ngoại (foreign key cascades) từ `users` và `agent_sessions`.
- **Kết quả:** PASS (4/4 tests trong nhóm AC 3 pass).

---

### 2.4. AC 4: Cross-User A/B Zero-Leak Isolation
- **File kiểm chứng:** `apps/backend/tests/test_ps1_3_7_foundation_gate.py` (Test class `TestCrossUserABZeroLeakIsolation`).
- **Nội dung:**
  - Mô phỏng độc lập User A (`user-a`) và User B (`user-b`).
  - Đảm bảo User B khi thực hiện truy vấn hồ sơ (`get_profile`), hội thoại (`list_agent_sessions`, `get_agent_session`), tin nhắn (`list_messages`), trạng thái hành trình (`get_trip_state`) hoặc trace (`list_traces`) không bao giờ thấy dữ liệu của User A.
  - Phân quyền sở hữu (ownership check) phát hiện và ném lỗi 403/404 ngay lập tức khi phát hiện truy cập chéo người dùng.
- **Kết quả:** PASS (4/4 tests trong nhóm AC 4 pass).

---

### 2.5. AC 5: Privacy, Redaction & Sensitive Data Protection
- **File kiểm chứng:** `apps/backend/tests/test_ps1_3_7_foundation_gate.py` (Test class `TestPrivacyAndRedactionGate`).
- **Nội dung:**
  - Mật khẩu đăng ký được băm bằng Argon2; refresh tokens lưu dưới dạng hàm băm SHA-256 (`token_hash`), không bao giờ lưu token thô.
  - DTOs phản hồi (`UserProfileResponse`, `SessionResponse`, `AgentSessionResponse`) tuyệt đối không trả về mật khẩu, băm mật khẩu hay refresh token.
  - Dữ liệu trace trong `docs/traces/` và fixture trong `evals/fixtures/` không chứa JWT thô, API key, tọa độ GPS chính xác chưa làm mờ, hoặc thông tin bệnh lý riêng tư.
- **Kết quả:** PASS (5/5 tests trong nhóm AC 5 pass).

---

### 2.6. AC 6: Architecture Boundary Enforcement
- **File kiểm chứng:** `apps/backend/tests/test_ps1_3_7_foundation_gate.py` (Test class `TestArchitectureBoundaries`).
- **Nội dung:**
  - Kiểm tra cấu trúc thư mục backend: `apps/backend/src/agentic/` là nơi duy nhất định nghĩa LangGraph workflows.
  - Xác nhận không tồn tại thư mục cấp gốc `ai/` hoặc thư mục legacy `apps/backend/src/workflows/`.
  - Các router trong `apps/backend/src/modules/` chỉ giao tiếp thông qua interfaces/services, không import trực tiếp LangGraph nodes hay state graphs.
  - `apps/mobile/package.json` và mã nguồn trong `apps/mobile/src/` không chứa bất kỳ SDK hay lệnh gọi trực tiếp nào đến cơ sở dữ liệu (Supabase), LangGraph, LangChain, Qdrant, Open-Meteo, hoặc openrouteservice.
- **Kết quả:** PASS (4/4 tests trong nhóm AC 6 pass).

---

### 2.7. AC 7: Documentation & CI Synchronization
- **File cập nhật:**
  - `docs/plans/P1.Boostrap/03-application-api-va-langgraph.md` (Đã đánh dấu hoàn thành `PS1.3.4`, `PS1.3.5`, `PS1.3.7`).
  - `docs/product/decisions.md` (D-12 cập nhật bổ sung test suites `tests.test_context_compaction` và `tests.test_ps1_3_7_foundation_gate`).
  - `scripts/run-ci.sh` (Bổ sung `tests.test_ps1_3_7_foundation_gate` vào danh sách backend unit tests bắt buộc).
- **Lệnh kiểm tra:**
  ```bash
  uv run --locked python -m unittest tests.test_ps1_3_7_foundation_gate -v
  ```
- **Kết quả:** 24/24 unit tests pass trong 0.36s.

---

## 3. Tổng kết lệnh kiểm tra CI toàn diện

Toàn bộ quy trình kiểm thử từ gốc được thực thi và xác nhận:

```bash
# 1. Quét thông tin bảo mật và secret leaks
./scripts/check-secrets.sh

# 2. Kiểm tra chất lượng Backend
cd apps/backend
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy --explicit-package-bases src

# 3. Kiểm tra chất lượng Mobile
cd ../mobile
bun run lint
bun run typecheck
bun run api:check-generated
bun run test
bun run test:integration

# 4. Chạy toàn bộ CI pipeline
cd ../..
./scripts/run-ci.sh
```

**Kết luận:** Nền tảng P1.3 đạt 100% tiêu chí cổng kiểm soát chất lượng Foundation Gate, sẵn sàng bàn giao cho các agent Tester và Reviewer, và mở đường triển khai Phase 2 (P2.1, P2.2, P2.3).
