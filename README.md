# Tour Guide Agent — Nhóm 41 (SE373)

Dự án **Tour Guide Agent** đa địa điểm (khởi điểm hỗ trợ **Đà Lạt** `da-lat` và **Nha Trang** `nha-trang`) với kiến trúc phân tách rõ ràng giữa Mobile Client (React Native + Expo + TypeScript) và Backend API (Python 3.12 + FastAPI). Hệ thống sử dụng Supabase Postgres cho quản lý trạng thái và dữ liệu ứng dụng, Qdrant Cloud cho lưu trữ tri thức RAG, lớp LangChain multi-provider kết hợp LangGraph (`apps/backend/src/agentic/`) cho điều phối workflow tác tử và Gemini Embedding 2 (768 chiều) cho vector RAG.

Tài liệu thiết kế chi tiết nằm tại [`docs/CONTENT.md`](docs/CONTENT.md).

---

## 1. Yêu cầu Hệ thống & Công cụ (Prerequisites)

- **Python:** Phiên bản `3.12` (khóa trong `.python-version` và `pyproject.toml`)
- **uv:** Trình quản lý package và virtualenv Python (`>=0.13.0`, sử dụng `uv.lock`)
- **Bun:** Phiên bản `1.3.14` làm JavaScript runtime & package manager duy nhất (sử dụng `bun.lock`; không dùng Node.js theo D-16)
- **ripgrep (`rg`):** Công cụ bắt buộc để chạy script quét secret bảo mật (`./scripts/check-secrets.sh`)
- **Git:** Quản lý mã nguồn và hỗ trợ pre-push hook (`.githooks/pre-push`)

---

## 2. Cấu hình Biến Môi trường (Environment Variables)

### 2.1. Backend (`apps/backend/.env`)

Tạo file `.env` từ mẫu `.env.example` và điền các giá trị cấu hình:
```bash
cd apps/backend
cp .env.example .env
```

Bảng chi tiết tất cả các biến trong `apps/backend/.env.example`:

Bản đồ không cần Google key: để trống `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` trong cấu hình mobile để dùng Leaflet + OpenStreetMap. Không cần cài thêm dependency. Khởi động lại Expo sau khi đổi biến môi trường. Muốn lấy tuyến đường, thời gian và quãng đường mới mà không dùng Google, đặt `ORS_API_KEY` trong `apps/backend/.env` và khởi động lại backend; key này không đưa vào mobile. Thiếu key hoặc provider lỗi thì chỉ dùng matrix còn hạn, nếu không có dữ liệu hợp lệ phải hiển thị chưa xác minh. OSM không có giao thông trực tiếp; ảnh vệ tinh dùng Esri World Imagery. Cả hai cần Internet và hiển thị attribution. Xem [chính sách tile OSM](https://operations.osmfoundation.org/policies/tiles/) khi triển khai ngoài demo.

Nếu POI/tuyến đã hiện nhưng nền OSM trống: kiểm tra DNS của `tile.openstreetmap.org` trên cả máy host và emulator. Kết quả loopback/unspecified là dấu hiệu DNS/bộ lọc mạng đang chặn domain, không phải thiếu Google/ORS key. Kiểm tra file hosts và bộ lọc DNS/VPN/phần mềm bảo mật; với mạng được quản lý, nhờ quản trị viên cho phép domain OSM. Sau khi xử lý mạng, bấm **Thử lại**; nếu emulator vẫn giữ DNS cũ thì khởi động lại emulator. App không tự sửa DNS, đổi IP hay bỏ qua TLS. Native WebView dùng API base URL của app làm `baseUrl` cho HTML; cảnh báo tile chỉ tắt khi các tile lỗi đã tải lại thành công hoặc rời vùng nhìn.

| Biến môi trường | Bắt buộc | Mặc định / Ví dụ | Mô tả chi tiết |
| :--- | :---: | :--- | :--- |
| `APP_ENV` | Có | `development` | Môi trường vận hành (`development`, `test`, `production`). |
| `DATABASE_URL` | Có | *(trống)* | Chuỗi kết nối PostgreSQL tới Supabase (session mode port `5432` hoặc transaction pooler port `6543`). Chỉ FastAPI sử dụng. |
| `TEST_DATABASE_URL` | Khi chạy IT | *(trống)* | Chuỗi kết nối cô lập dùng riêng cho integration test (`app_test_role` trên schema `integration_test`). |
| `TEST_DB_SCHEMA` | Có | `integration_test` | Tên schema PostgreSQL cô lập dùng cho kiểm thử tích hợp. |
| `SUPABASE_URL` | Tùy chọn | *(trống)* | Endpoint dự án Supabase (chỉ phục vụ tham chiếu hạ tầng; ứng dụng không dùng Supabase Auth theo D-18). |
| `SUPABASE_PUBLISHABLE_KEY` | Tùy chọn | *(trống)* | Khóa công khai Supabase (nếu cần kiểm tra kết nối hạ tầng). |
| `SUPABASE_SECRET_KEY` | Tùy chọn | *(trống)* | Khóa quản trị phía server (tuyệt đối không đưa xuống mobile). |
| `ACCESS_SECRET` | Có | *(trống)* | Chuỗi bí mật ngẫu nhiên tối thiểu **32 ký tự** để ký/xác thực access token JWT (`sub` là `user_id` bất biến theo D-09). |
| `REFRESH_SECRET` | Có | *(trống)* | Chuỗi bí mật riêng, khác `ACCESS_SECRET`, tối thiểu **32 ký tự**, để ký/xác thực refresh token. |
| `JWT_ALGORITHM` | Có | `HS256` | Thuật toán ký JWT của FastAPI. |
| `CORS_ALLOWED_ORIGINS` | Có | `http://localhost:8081,http://localhost:19006` | Danh sách origin được phép gọi API (phân tách bằng dấu phẩy). |
| `GEMINI_API_KEY` | Có (UC-03) | *(trống)* | API key của Google Gemini Developer API, chỉ dùng cho `gemini-embedding-2` (768 chiều) theo D-03/D-05. |
| `QDRANT_URL` | Có (UC-03) | *(trống)* | Endpoint HTTPS của Qdrant Cloud Free cluster lưu vector tri thức. |
| `QDRANT_API_KEY` | Có (UC-03) | *(trống)* | API key truy cập Qdrant Cloud cluster từ FastAPI. |
| `ORS_API_KEY` | Không bắt buộc (UC-02) | *(trống)* | API key openrouteservice (D-06) cho `get_travel_time`. Vẫn đọc tên cũ `OPENROUTESERVICE_API_KEY`. Thiếu key thì dùng travel matrix có nguồn còn hạn; không có cả hai thì chặng di chuyển là `unverified`. |
| `AGENT_MODEL_PROVIDER` | Có | `openrouter` | Provider cho lớp LangChain multi-provider (`openrouter`, `openai`, `anthropic` theo D-03). |
| `AGENT_MODEL` | Có | `openrouter/free` | Tên model sinh văn bản (ghim model cố định khi chạy eval/release). |
| `AGENT_API_KEY` | Có | *(trống)* | API key tương ứng với `AGENT_MODEL_PROVIDER`. |
| `AGENT_TIMEOUT_MS` | Có | `10000` | Thời gian chờ tối đa cho mỗi lệnh gọi model (mili-giây, mặc định 10 giây). |
| `AGENT_MAX_RETRIES` | Có | `1` | Số lần thử lại tối đa khi gặp lỗi mạng tạm thời / `429` (`0` hoặc `1`). |
| `AGENT_TEMPERATURE` | Có | `0` | Nhiệt độ sinh văn bản nhằm đảm bảo tính ổn định cho structured output. |
| `AGENT_MAX_OUTPUT_TOKENS` | Có | `1024` | Giới hạn token đầu ra của model. |
| `AGENT_CONTEXT_WINDOW_TOKENS` | Có | *(theo model)* | Context window của model, dùng tính prompt budget và compaction theo D-13. |
| `SUPPORTED_PROVIDERS` | Có | `openrouter,openai,anthropic` | Danh sách các model provider được phép khởi tạo trong `src/agentic/model/`. |
| `STORAGE_PROVIDER` | Khi dùng media | `minio` | Provider object storage tương thích S3 (D-20). |
| `STORAGE_ENDPOINT_URL` | Khi dùng media | *(trống)* | Endpoint S3/MinIO mà backend gọi. |
| `STORAGE_ACCESS_KEY` | Khi dùng media | *(trống)* | Access key của object storage; chỉ backend giữ. |
| `STORAGE_SECRET_KEY` | Khi dùng media | *(trống)* | Secret key của object storage; chỉ backend giữ. |
| `STORAGE_BUCKET_NAME` | Khi dùng media | *(trống)* | Bucket lưu media, object key phân lập theo `user_id`. |
| `STORAGE_REGION` | Khi dùng media | *(trống)* | Region của bucket. |
| `STORAGE_PUBLIC_URL_PREFIX` | Không bắt buộc | *(trống)* | Tiền tố URL công khai/LAN cho presigned URL để thiết bị mobile tải được media. |

#### Khôi phục mật khẩu (D-28)

Development mặc định gửi OTP qua Mailpit ở `127.0.0.1:1025` (SMTP không TLS); giao diện xem email test ở `http://localhost:8025`. Nếu backend chạy trong container, đặt `SMTP_HOST` thành tên dịch vụ Mailpit trong cùng mạng Docker. Production cấu hình `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` (`starttls` hoặc `ssl`), `SMTP_FROM`, và cặp `SMTP_USERNAME` / `SMTP_PASSWORD` khi nhà cung cấp yêu cầu xác thực. Không đưa thông tin xác thực vào Git.

Migration `0011_password_reset` cần được nhóm review và áp dụng trước khi chạy backend mới trên database chung.

### 2.2. Mobile (`apps/mobile/.env`)

Tạo file `.env` cho ứng dụng di động từ mẫu `.env.example`:
```bash
cd apps/mobile
cp .env.example .env
```

| Biến môi trường | Bắt buộc | Mặc định / Ví dụ | Mô tả chi tiết |
| :--- | :---: | :--- | :--- |
| `EXPO_PUBLIC_API_BASE_URL` | Có | `http://10.0.2.2:8000` (hoặc `:4000`) | Base URL của FastAPI backend. Dùng `http://10.0.2.2:4000` cho Android Emulator, `http://127.0.0.1:4000` cho iOS Simulator, hoặc IP LAN của máy host khi chạy trên thiết bị thật. |

> **Quy tắc bảo mật bắt buộc:** Không bao giờ commit file `.env`, API key, JWT, connection string hoặc dữ liệu cá nhân vào Git. Script `./scripts/check-secrets.sh` quét cả git index và working tree, tự động chặn mọi commit chứa thông tin nhạy cảm.

---

## 3. Khởi động Dự án (Development)

### Cách 1: Khởi động đồng thời cả Backend và Mobile (Khuyến nghị)
Từ thư mục gốc repository:
```bash
./scripts/run-dev.sh
```
*Script kích hoạt đồng thời FastAPI (`:4000`) và Expo Metro Bundler, tự động dọn dẹp các tiến trình con khi nhấn `Ctrl+C`.*

### Cách 2: Khởi động riêng lẻ từng dịch vụ

#### Khởi động Backend API
```bash
cd apps/backend
uv run python main.py
```
- Liveness check: `http://127.0.0.1:4000/api/health/liveness`
- Readiness check: `http://127.0.0.1:4000/api/health/readiness`

#### Khởi động Mobile App
```bash
cd apps/mobile
bun run start
```

---

## 4. Kiểm thử, Linting & Pipeline CI

### Chạy Toàn bộ Pipeline CI Cục bộ (Hermetic)
```bash
./scripts/run-ci.sh
```
*Chạy tuần tự: Quét secret → Backend Format/Lint/Typecheck/UnitTests → Mobile Typecheck/Lint/ContractCheck/UnitTests.*

Để chạy bao gồm cả các bài kiểm thử tích hợp (Integration Tests trên schema PostgreSQL cô lập `integration_test`):
```bash
./scripts/run-ci.sh --all
```

`--all` yêu cầu Bun 1.3.14 và hai generated artifacts khớp HEAD; chạy thêm Playwright với provider được kiểm soát. Database suite có ca planning dùng model thật: bật `RUN_LIVE_LLM_TESTS=1` trong môi trường chạy, với cấu hình `AGENT_*` hiện có. MinIO và schema `integration_test` phải sẵn sàng. Integration hoặc E2E bị skip, expected failure hay không chạy test sẽ chặn gate. Live provider eval và kiểm tra build thiết bị vẫn cần evidence riêng; xem `docs/reports/PS3.2.3-release-candidate.md`.

### Kích hoạt Git Pre-push Hook
```bash
git config core.hooksPath .githooks
```

---

## 5. Danh mục Lệnh Kiểm chứng Chi tiết (Theo Quyết định D-12)

Mọi lệnh dưới đây đã được kiểm chứng thực thi thành công từ thư mục gốc repository và từng ứng dụng (`docs/product/decisions.md` mục D-12):

| Nhóm | Thao tác | Lệnh thực thi |
| --- | --- | --- |
| **Bảo mật** | Quét rò rỉ secret / credential | `./scripts/check-secrets.sh` |
| **Backend** | Cài đặt dependencies | `cd apps/backend && uv sync --locked` |
| | Cài thêm reranker GPU UC-03 (tùy chọn) | `cd apps/backend && uv sync --locked --extra rerank-gpu` |
| | Chuẩn bị model GPU UC-03 (cache ngoài repo, cần NVIDIA/CUDA) | `cd apps/backend && uv run --locked --extra rerank-gpu python -m scripts.prepare_reranker --download` |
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
| | Sinh lại client từ OpenAPI | `cd apps/mobile && bun run api:generate` |
| | Kiểm tra lệch contract OpenAPI | `cd apps/mobile && bun run api:check-generated` |
| | Component test (Jest) | `cd apps/mobile && bun run test` |
| | Integration test (Mobile–FastAPI local) | `cd apps/mobile && bun run test:integration` |
| | Narration E2E qua HTTP/PostgreSQL test | `cd apps/mobile && bun run test:e2e:narration` |
| | Khởi động Expo bundler | `cd apps/mobile && bun run start` |
| **Eval & Nguồn** | Chạy một eval case đơn lẻ | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --case-id <case_id>` |
| | Chạy toàn bộ eval, ghi kết quả vào `evals/results/` | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --all` |
| | Chạy eval theo UC / liệt kê suite | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --uc UC-01` · `--list` |
| | Chạy eval UC-01 với model đã ghim | `cd apps/backend && uv run --locked python ../../scripts/run_eval.py --suite uc01-intake --mode live` |
| | Kiểm tra tính hợp lệ của inventory nguồn | `cd apps/backend && uv run --locked python ../../scripts/validate_sources.py` |
| **Toàn cục** | Chạy CI hermetic kiểm tra toàn bộ | `./scripts/run-ci.sh` |
| | Chạy CI kèm integration và Playwright controlled, từ candidate có Bun 1.3.14 và generated artifacts khớp HEAD; skip làm gate thất bại | `./scripts/run-ci.sh --all` |
| | Khởi động đồng thời cả 2 dịch vụ | `./scripts/run-dev.sh` |

---

## 6. Kiến trúc Dữ liệu Điểm đến & Manifest (`data/`)

Hệ thống tuyệt đối không hard-code danh sách thành phố trong mã nghiệp vụ hoặc workflow. Mọi điểm đến được nạp động thông qua `DestinationRegistry` (`apps/backend/src/services/destination_registry.py`) từ thư mục `data/destinations/<destination_id>/`:

1. **`manifest.yaml`**: Khai báo `destination_id` (`da-lat`, `nha-trang`), tên hiển thị song ngữ (`name_vi`, `name_en`), trạng thái kích hoạt (`enabled`), múi giờ (`Asia/Ho_Chi_Minh`), khung tọa độ giới hạn (`bounds`), phiên bản (`schema_version`, `data_version`) và đường dẫn tương đối tới các tệp dữ liệu.
2. **`pois.yaml`**: Danh sách tối thiểu **30 địa điểm (POI)** mỗi điểm đến (tham quan, ẩm thực, lưu trú) có ID gắn namespace (`da-lat:poi:001`, `nha-trang:poi:001`), tọa độ công khai, khung giờ mở cửa, giá vé (`null` kèm trạng thái `unverified` nếu chưa xác minh), thời gian tham quan trung bình và nguồn kiểm chứng.
3. **`restrictions.yaml`**: Danh sách các vùng hạn chế/nguy hiểm theo quyết định [D-11](docs/product/decisions.md#d-11--vùng-nguy-hiểmhạn-chế-có-thời-hạn) (mỗi điểm đến có 5 bản ghi ứng viên `candidate_hazard_fixture` có nguồn đối chiếu). Runtime chỉ chặn lịch trình khi vùng có trạng thái `active`, hình học xác minh và còn trong thời hạn hiệu lực (`effective_until`).
4. **`corpus/`**: Thư mục chứa tối thiểu **60 tài liệu thuyết minh** mỗi điểm đến (tiếng Việt và tiếng Anh) phục vụ nhúng vector qua `gemini-embedding-2` (768 chiều) lên Qdrant Cloud cho UC-03.
5. **`travel_matrix.json`**: Ma trận thời gian (`travel_minutes`) và khoảng cách (`distance_m`) di chuyển giữa các cặp POI cùng điểm đến, đóng vai trò bộ nhớ đệm dự phòng (fallback cache 7 ngày) khi openrouteservice gặp sự cố.
6. **`data/sources/inventory.yaml`**: Sổ cái tập trung quản lý toàn bộ URL nguồn, đơn vị xuất bản, giấy phép (`CC BY-SA 4.0`, `ODbL`, điều khoản tham khảo) và trạng thái duyệt (`approved` / `needs_review`), được kiểm tra tự động qua `scripts/validate_sources.py`.

Chi tiết quy trình thêm điểm đến mới xem tại [`docs/design/data-and-sources.md`](docs/design/data-and-sources.md).

---

## 7. Dịch vụ Giả lập (Mocks), Bơm Lỗi (Fault Injection) & Cổng Phê duyệt

Theo yêu cầu đề bài và quyết định [D-06](docs/product/decisions.md#d-06--weather-routing-và-fallback), dự án cung cấp các dịch vụ giả lập tất định trong `apps/backend/src/modules/mocks/` (tài liệu tóm tắt tại [`mocks/README.md`](mocks/README.md)):

- **Fault Injection cho Thời tiết (`GET /mock/weather/forecast`)**:
  - Hỗ trợ tham số `scenario=success|timeout|rate_limited|anomalous` và `delay_ms` để kiểm thử khả năng chịu lỗi của Planner (UC-02) và Incident Replan (UC-04).
  - Khi nhận lỗi `504 UPSTREAM_TIMEOUT`, `429 RATE_LIMITED` hoặc dữ liệu dị thường (`precipitation_mm: -1`, `weather_code: "unknown-storm"`), tool gateway không bao giờ tự đoán thời tiết đẹp mà chuyển sang sử dụng cache hợp lệ (30 phút) hoặc trả trạng thái `unavailable`.
- **Mock Booking & Human Approval Gate (`GET /mock/booking/search`, `POST /mock/booking/hold`, `POST /mock/booking/confirm`, `POST /mock/booking/cancel`)**:
  - Tuyệt đối không kết nối cổng thanh toán thật hoặc OTA thật.
  - Bước giữ chỗ (`hold_booking`) tạo `hold_id` kèm khóa chống lặp (`idempotency_key`).
  - Bước xác nhận (`confirm_booking`) hoặc hủy (`cancel_booking`) bắt buộc phải đi qua **Human Approval Gate** (bảng `approval_records` / endpoint phê duyệt chuyến đi): người dùng xem giá hiển thị (`displayed_price_vnd`) và điều khoản trên UI, bấm xác nhận để server cấp `approval_id` ngắn hạn (10 phút, dùng một lần `single-use`). Nếu thiếu `approval_id`, sai chủ sở hữu, hết hạn hoặc giá thay đổi, giao dịch bị từ chối ngay lập tức (`403 APPROVAL_REQUIRED` / `409 Conflict`).

---

## 8. Đánh giá Tự động (Evals) & Ngưỡng Chất lượng (Benchmark Metrics)

Thư mục `evals/` chứa bộ dữ liệu kiểm thử đánh giá năng lực agentic:
- `evals/suites.json`: Danh sách bộ eval (suite) theo UC, gồm đường dẫn đề/đáp án, chế độ chạy, số case tối thiểu và ngưỡng đạt.
- `evals/fixtures/`: Đề eval của các suite mới (đầu vào gắn `case_id`, `destination_id`, `version`, `synthetic: true`).
- `evals/gold/`: Đáp án của các suite mới, **chỉ được đọc bởi trình chấm sau khi agent làm xong**, tuyệt đối không nạp vào prompt hay tool của agent.
- `evals/results/`: Kết quả mỗi lần chạy; chỉ `evals/results/baselines/` được commit.
- `evals/legacy/`: Đề và đáp án cũ (sẽ làm lại, chỉ để tham khảo). Vẫn được lệnh `--case-id`, một số test và mock backend (`legacy/fixtures/destinations.json`) dùng; xem [`evals/legacy/README.md`](evals/legacy/README.md).

Chạy kiểm thử eval cho một case cụ thể, hoặc toàn bộ suite đã đăng ký trong `evals/suites.json` (xem [hướng dẫn khung eval](docs/quality/eval-harness-guide.md)):
```bash
cd apps/backend
uv run --locked python ../../scripts/run_eval.py --case-id weather-da-lat-success-v1
uv run --locked python ../../scripts/run_eval.py --all
```

### Bảng Ngưỡng Đạt Chuẩn theo Use Case (`docs/quality/evaluation.md`)

| Use Case | Chỉ số đánh giá chính (Metrics) | Ngưỡng bắt buộc (Pass Thresholds) |Trace mẫu đã che dữ liệu |
| :--- | :--- | :--- | :--- |
| **UC-01** (Hồ sơ chuyến đi) | Schema validity · Độ chính xác ràng buộc cứng · Hỏi lại khi mâu thuẫn | `100%` hợp lệ schema (sửa ≤2 lần) · `>= 90%` đúng ràng buộc cứng (≥15 ca) · `100%` hỏi lại khi mâu thuẫn (≤3 câu/lượt) | [`docs/traces/UC-01-trip-profile.jsonl`](docs/traces/UC-01-trip-profile.jsonl) |
| **UC-02** (Lịch trình & Validator) | Tỷ lệ qua validator · Bịa đặt giá/giờ · Rò rỉ chéo địa điểm | `>= 85%` qua toàn bộ rule trong ≤4 vòng · `0` giá/giờ bịa đặt · `0` POI/vùng hạn chế khác `destination_id` | [`docs/traces/UC-02-itinerary.jsonl`](docs/traces/UC-02-itinerary.jsonl) |
| **UC-03** (Thuyết minh RAG) | Recall@5 · Citation hợp lệ · Báo thiếu bằng chứng · Ngôn ngữ | `Recall@5 >= 0.80` (≥30 câu) · `100%` citation hợp lệ · `100%` no-answer đúng · `100%` đúng ngôn ngữ · `0` rò rỉ địa điểm | [`docs/traces/UC-03-narration.jsonl`](docs/traces/UC-03-narration.jsonl) |
| **UC-04** (Sự cố & Resume) | Khôi phục sau ngắt phiên · Phương án hợp lệ · Compaction summary | `100%` giữ đúng `pending_decision` sau 1–2 lần ngắt · `>= 85%` phương án qua validator (≥8 ca) · Đủ 5 mục tóm tắt nén (D-13) | [`docs/traces/UC-04-incident.jsonl`](docs/traces/UC-04-incident.jsonl) |
| **UC-06** (Hội đồng 3 Reviewer) | Tỷ lệ phát hiện lỗi cài sẵn · Ranh giới quyền đọc · Trỏ đúng `slot_ref` | Phát hiện `>= 75%` lỗi trên ≥10 lịch trình cài lỗi · `0` quyền ghi/booking ở reviewer · `100%` `slot_ref` tồn tại | [`docs/traces/UC-06-review.jsonl`](docs/traces/UC-06-review.jsonl) |
| **UC-07** (Ghi nhớ Sở thích) | Áp dụng đúng sở thích chuyến sau · Cô lập User A/B & Địa điểm | `>= 80%` áp dụng đúng sở thích còn hạn · `0` rò rỉ giữa User A và User B · `0` áp dụng nhầm memory `scope=destination` | [`docs/traces/UC-07-memory.jsonl`](docs/traces/UC-07-memory.jsonl) |

---

Trang web quản trị eval: mở `http://127.0.0.1:4000/admin/evals` sau khi khởi động backend, đăng nhập bằng tài khoản có vai trò `admin`. Trang chỉ đọc báo cáo mới nhất từ `evals/results/`; chạy eval bằng lệnh đã ghi ở mục 8 rồi chọn **Cập nhật** trên trang. Nếu chưa có báo cáo, trang sẽ hiển thị trạng thái trống.

## 9. Giới hạn Hệ thống & Ranh giới Giải pháp (System Boundaries)

1. **Phạm vi Địa điểm Cố định:** Phiên bản hiện tại chỉ bật và kiểm chứng dữ liệu cho **Đà Lạt (`da-lat`)** và **Nha Trang (`nha-trang`)**. Mọi yêu cầu tới địa điểm khác (như Bangkok, Huế, Hội An, Phú Quốc) đều được định tuyến an toàn vào nhánh `unsupported` kèm giải thích rõ ràng.
2. **Giới hạn Gói Dịch vụ Đám mây (Free-Tier Constraints):**
   - **Model Provider & Gemini Embedding Free Tier:** Chịu giới hạn tần suất gọi (`429 Too Many Requests`). Hệ thống xử lý bằng cơ chế tôn trọng `Retry-After`, thử lại tối đa 1 lần với timeout 10 giây, và tuyệt đối không gửi PII, dữ liệu sức khỏe hay tọa độ chính xác của du khách lên API bên ngoài.
   - **Qdrant Cloud Free Cluster:** Cụm miễn phí (0.5 vCPU, 1 GB RAM, 4 GB disk) có thể tạm dừng (suspend) sau 1 tuần và xóa sau 4 tuần không hoạt động. Kho tài liệu gốc luôn được lưu versioned trong `data/destinations/*/corpus/` để có thể re-embed và dựng lại index bất kỳ lúc nào.
   - **Supabase Postgres Free:** Dự án miễn phí có thể bị tạm dừng nếu không phát sinh truy vấn trong 7 ngày; khi database không kết nối được, FastAPI trả mã `503 Service Unavailable` theo envelope lỗi chuẩn `{path, timestamp, detail}`, không tự động chuyển sang database cục bộ.
3. **Chính sách Lưu giữ & Quyền riêng tư (Retention Policy — D-08):**
   - `trip_states`: Lưu giữ **30 ngày** từ lần cập nhật cuối (`updated_at`). Khi xóa chuyến đi, bản ghi được ẩn ngay lập tức (`deleted_at`) và xóa sạch các `trace_events` liên quan.
   - `memory_items`: Lưu giữ **90 ngày** cho sở thích thông thường (`normal`) và **30 ngày** cho thông tin nhạy cảm (`sensitive`, bắt buộc có `consent_at`).
   - `trace_events`: Lưu giữ **14 ngày**, chỉ ghi nhận metadata đã che mờ PII, token và tọa độ chính xác.
   - Hàm `purge_expired_records()` chạy tự động hằng ngày lúc `03:00 UTC` qua `pg_cron` để xóa cứng dữ liệu hết hạn.
4. **Phạm vi Phi thương mại (Non-Commercial Demo Scope):**
   - Dự án phục vụ mục đích học thuật và trình diễn kỹ thuật trong học phần SE373.
   - Open-Meteo Forecast API và dữ liệu OpenStreetMap / Wikipedia được sử dụng theo điều khoản phi thương mại có ghi nguồn đầy đủ.
   - Toàn bộ chức năng đặt chỗ/hủy chỗ là giả lập (`mock-only`), không xử lý thẻ thanh toán hay giao dịch tài chính thực tế.

---

## 10. Cấu trúc Thư mục Repository

```text
.
├── AGENTS.md                 # Hướng dẫn quy tắc bắt buộc cho AI Agent
├── README.md                 # Tài liệu cài đặt, biến môi trường, lệnh D-12 và kiến trúc tổng quan
├── apps/
│   ├── backend/              # FastAPI API, Pydantic DTOs, SQLAlchemy models, services, agentic package, migrations, tests
│   └── mobile/               # Ứng dụng Expo React Native, generated OpenAPI client, screens, tests
├── data/
│   ├── destinations/         # Manifests, POIs, restrictions, corpus và travel matrix theo destination_id
│   ├── sources/              # Sổ cái nguồn dữ liệu (inventory.yaml & schema kiểm tra)
│   └── ps1.2.5-seed.yaml     # Dữ liệu hạt giống đối chiếu nguồn cho demo
├── docs/
│   ├── CONTENT.md            # Mục lục và lộ trình đọc tài liệu
│   ├── DATABASE.txt          # Lược đồ 20 bảng (18 baseline + hai phần mở rộng)
│   ├── requirement.md        # Đề bài môn học gốc (chỉ đọc)
│   ├── product/              # Ý tưởng, quyết định kỹ thuật (D-01..D-19), đặc tả và phân công
│   ├── design/               # Thiết kế kiến trúc, CSDL, contracts, giao diện, RAG và an toàn
│   ├── use-cases/            # Đặc tả chi tiết hành vi và điều kiện chấp nhận UC-01..UC-07
│   ├── quality/              # Kế hoạch đánh giá (evaluation) và quan sát (observability)
│   ├── plans/                # Kế hoạch triển khai chi tiết các phase P1, P2, P3
│   └── traces/               # Các file trace JSONL mẫu đã che mờ dữ liệu nhạy cảm cho từng UC
├── evals/
│   ├── fixtures/             # Dữ liệu đầu vào kiểm thử tự động (cases, destinations, trip requests)
│   └── gold/                 # Đáp án chuẩn chỉ dành riêng cho trình chấm eval runner
├── mocks/                    # Tài liệu hợp đồng cho dịch vụ mock và fault injection
├── scripts/
│   ├── check-secrets.sh      # Quét rò rỉ secret/credential trên git index và working tree
│   ├── run-ci.sh             # Pipeline CI: secrets → backend → mobile (--all thêm integration tests)
│   ├── run-dev.sh            # Khởi động đồng thời FastAPI backend và Expo bundler
│   ├── run_eval.py           # Trình chạy eval (--case-id, --all, --uc, --suite, --list)
│   ├── eval_harness/         # Lõi khung eval: registry suite, adapter, chấm điểm, báo cáo
│   └── validate_sources.py   # Trình kiểm tra tính toàn vẹn của data/sources/inventory.yaml
└── skills/
    └── itinerary-planning/   # Skill khai báo có kiểm duyệt (SKILL.md + contract.json)
```
