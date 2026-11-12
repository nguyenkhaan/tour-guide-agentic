# Tour Guide Agent — Nhóm 41 (SE373)

Dự án Tour Guide Agent đa địa điểm (Đà Lạt và Nha Trang) với kiến trúc phân tách rõ ràng giữa Mobile Client (React Native + Expo) và Backend API (Python 3.12 + FastAPI), sử dụng Supabase Postgres cho quản lý trạng thái, Qdrant Cloud cho lưu trữ tri thức RAG, lớp LangChain multi-provider (provider/model cấu hình qua env backend) cho năng lực agentic và Gemini Embedding 2 cho vector RAG.

---

## 1. Yêu cầu Hệ thống & Công cụ

- **Python:** Phiên bản `3.12`
- **uv:** Trình quản lý package và virtualenv Python (`>=0.13.0`)
- **Bun:** Phiên bản `1.3.14` (JavaScript runtime & package manager)
- **ripgrep (`rg`):** Yêu cầu cho script quét secret bảo mật (`check-secrets.sh`)
- **Git:** Quản lý mã nguồn và hỗ trợ pre-push hook

---

## 2. Cấu hình Môi trường

### Backend (`apps/backend`)
Tạo file `.env` từ template mẫu và điền các giá trị kết nối:
```bash
cd apps/backend
cp .env.example .env
```
Các biến quan trọng:
- `DATABASE_URL`: Connection string Supabase Postgres (session mode port 5432 hoặc pooler mode port 6543 với `?pgbouncer=true`).
- `TEST_DATABASE_URL`: Connection string cô lập trỏ tới schema `integration_test` (mật khẩu `app_test_role` dùng chung cho cả nhóm; `scripts/setup_test_db.py` chỉ sinh mới khi chưa có giá trị hoặc khi chạy với `--rotate-password`).
- `ACCESS_SECRET` và `REFRESH_SECRET`: Hai chuỗi bí mật ngẫu nhiên khác nhau, mỗi chuỗi tối thiểu 32 ký tự, lần lượt dùng để ký/xác thực access token và refresh token JWT.
- `QDRANT_URL` và `QDRANT_API_KEY`: Thông tin kết nối Qdrant Cloud Free cluster.

> **Lưu ý bảo mật:** File `.env` không bao giờ được commit vào Git. Script `scripts/check-secrets.sh` sẽ từ chối bất kỳ commit nào chứa `.env` hoặc API key.

### Mobile (`apps/mobile`)
Tạo file `.env` cho mobile app:
```bash
cd apps/mobile
cp .env.example .env
```
- `EXPO_PUBLIC_API_BASE_URL`: URL của backend API (mặc định `http://127.0.0.1:4000` hoặc IP máy host cho thiết bị thật).

---

## 3. Khởi động Dự án (Development)

Dự án hỗ trợ cả hai phương thức: khởi động đồng thời bằng một lệnh duy nhất hoặc khởi động riêng biệt từng dịch vụ.

### Cách 1: Khởi động toàn bộ bằng một lệnh (Khuyến nghị)
Từ thư mục gốc repository:
```bash
./scripts/run-dev.sh
```
*Script tự động kích hoạt FastAPI (:4000) và Expo Metro Bundler, đồng thời dọn dẹp các tiến trình con khi nhấn Ctrl+C.*

### Cách 2: Khởi động riêng lẻ từng thư mục

#### Khởi động Backend API
```bash
cd apps/backend
uv run python main.py
```
API sẽ lắng nghe tại `http://127.0.0.1:4000`. Kiểm tra liveness tại: `http://127.0.0.1:4000/api/health/liveness`.

#### Khởi động Mobile App
```bash
cd apps/mobile
bun run start
```
Giao diện Expo Metro sẽ mở ra để bạn chạy trên Android Emulator, iOS Simulator hoặc ứng dụng Expo Go trên điện thoại.

---

## 4. Kiểm thử, Linting & Pipeline CI

Hệ thống cung cấp pipeline CI độc lập nền tảng, dừng ngay với mã lỗi khác 0 khi phát hiện bất kỳ vi phạm nào.

### Chạy Toàn bộ Pipeline CI Cục bộ
Từ thư mục gốc repository:
```bash
./scripts/run-ci.sh
```
*Pipeline tự động chạy tuần tự: Quét secret → Backend Format/Lint/Typecheck/UnitTests → Mobile Typecheck/Lint/Contract/UnitTests.*

Để chạy bao gồm cả các bài kiểm thử tích hợp (Integration Tests kết nối database Supabase test schema):
```bash
./scripts/run-ci.sh --all
```

### Kích hoạt Git Pre-push Hook
Để tự động chạy kiểm tra toàn bộ pipeline CI trước mỗi lần push lên Git:
```bash
git config core.hooksPath .githooks
```

---

## 5. Danh mục Lệnh Kiểm Chứng Chi tiết (Theo D-12)

Tất cả các lệnh dưới đây đã được kiểm chứng chạy thành công từ root repo và thư mục tương ứng:

| Nhóm | Thao tác | Lệnh thực thi |
| --- | --- | --- |
| **Bảo mật** | Quét rò rỉ secret / credential | `./scripts/check-secrets.sh` |
| **Backend** | Cài đặt dependencies | `cd apps/backend && uv sync --locked` |
| | Kiểm tra định dạng (format check) | `cd apps/backend && uv run --locked ruff format --check .` |
| | Tự động sửa định dạng (format fix) | `cd apps/backend && uv run --locked ruff format .` |
| | Kiểm tra linter | `cd apps/backend && uv run --locked ruff check .` |
| | Tự động sửa linter (lint fix) | `cd apps/backend && uv run --locked ruff check --fix .` |
| | Kiểm tra kiểu dữ liệu (type check) | `cd apps/backend && uv run --locked mypy --explicit-package-bases src` |
| | Unit test offline (0 database calls) | `cd apps/backend && uv run --locked python -m unittest tests.test_auth_jwt_flow tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations tests.test_application_schema_migration tests.test_auth_conversation_hardening_migration tests.test_destination_registry tests.test_trip_profile tests.test_trip_profile_dtos tests.test_trip_profile_api_contract tests.test_intake_agent tests.test_agentic_model tests.test_agentic_trace tests.test_agentic_tools tests.test_agentic_tool_registry tests.test_agentic_skills tests.test_agentic_harness_graph tests.test_itinerary_validator tests.test_profile_api tests.test_conversation_api tests.test_media_api tests.test_community_ops_api tests.test_community_ops_contract tests.test_trip_state_dto tests.test_trip_workflow_limits tests.test_trip_workflow_graph tests.test_trip_workflow_service tests.test_trip_profile_workflow tests.test_rag_preparation tests.test_trip_profile_structured_input tests.test_context_compaction tests.test_agentic_travel_time tests.test_planner_graph tests.test_itinerary_api tests.test_strict_json_schema tests.test_cancel_on_disconnect tests.test_tool_gateway_p2 tests.test_ps1_3_7_foundation_gate tests.test_narration` |
| | Integration test (Supabase isolation) | `cd apps/backend && uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v` |
| | Khởi động backend API | `cd apps/backend && uv run python main.py` |
| | Làm mới travel matrix ORS | `cd apps/backend && uv run --locked python scripts/build_travel_matrix.py --destination <destination_id>` |
| | Preview corpus UC-03 từ root | `uv run --locked --directory apps/backend python -B -m scripts.prepare_corpus` |
| | Kiểm luồng thuyết minh UC-03 | [Lệnh smoke narration](docs/design/rag.md#câu-trả-lời) |
| | Kiểm truy xuất UC-03 | [Lệnh truy xuất thử từ backend](docs/design/rag.md#contract-một-đoạn-truy-xuất) |
| **Mobile** | Cài đặt dependencies | `cd apps/mobile && bun install --frozen-lockfile` |
| | Kiểm tra linter | `cd apps/mobile && bun run lint` |
| | Tự động sửa linter (lint fix) | `cd apps/mobile && bun run lint:fix` |
| | Kiểm tra kiểu dữ liệu (type check) | `cd apps/mobile && bun run typecheck` |
| | Kiểm tra lệch contract OpenAPI | `cd apps/mobile && bun run api:check-generated` |
| | Component test (Jest) | `cd apps/mobile && bun run test` |
| | Integration test (Mobile–FastAPI local) | `cd apps/mobile && bun run test:integration` |
| | Khởi động Expo bundler | `cd apps/mobile && bun run start` |
| **Toàn cục** | Chạy CI hermetic kiểm tra toàn bộ | `./scripts/run-ci.sh` |
| | Chạy CI đầy đủ kèm integration test | `./scripts/run-ci.sh --all` |
| | Khởi động đồng thời cả 2 dịch vụ | `./scripts/run-dev.sh` |

---

## 6. Cấu trúc Thư mục

```
agentic-nhom-41/
├── apps/
│   ├── backend/          # FastAPI API, SQLAlchemy models, DTOs, tools, tests
│   └── mobile/           # Expo React Native client, theme, screens, tests
├── data/
│   └── destinations/     # Manifest và dữ liệu du lịch Đà Lạt & Nha Trang
├── docs/                 # Đặc tả SDD, quyết định kiến trúc, use case và plans
├── evals/                # Fixtures, test cases và kết quả eval agent
├── mocks/                # Fault injection mock cho weather và booking
├── scripts/
│   ├── check-secrets.sh  # Script quét rò rỉ credential và API key
│   ├── run-ci.sh         # Pipeline CI runner điều phối kiểm tra chất lượng
│   └── run-dev.sh        # Runner khởi động đồng thời backend và mobile
└── .githooks/            # Git hook mẫu kiểm tra trước khi push (pre-push)
```
