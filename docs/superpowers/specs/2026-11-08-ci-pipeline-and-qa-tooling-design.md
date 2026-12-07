# Thiết kế Pipeline CI, Bộ Công cụ QA & Khởi động Dự án (PS1.1.6 / D-12)

**Ngày:** 2026-11-08  
**Trạng thái:** Chờ Duyệt (Pending Approval)  
**Chủ sở hữu:** QA / CI Foundation (PS1.1.6 - Phối hợp giữa Minh và Khánh)  
**Tài liệu liên quan:** `docs/product/decisions.md` (D-12, D-16), `docs/product/spec.md` (Mục 4), `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (PS1.1.6), `apps/backend/AGENTS.md`, `docs/superpowers/specs/2026-11-07-supabase-test-isolation-design.md`, `README.md`.

---

## 1. Intent and Why

Tại bước **PS1.1.6** ([01-khoi-tao-nen-tang.md](file:///home/phamhoangthai/Documents/project/agentic-nhom-41/docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md#L76)), dự án đặt ra các yêu cầu nền tảng về kiểm soát chất lượng:
1. Cấu hình linter, type checker và test runner cho Python (backend) và TypeScript/React Native (mobile). Formatter ruff cho backend.
2. Tạo pipeline CI chạy kiểm tra backend, mobile và quét secret trên mọi pull request.
3. Đảm bảo CI dừng ngay với exit code khác 0 (`exit code != 0`) khi bất kỳ bước lint, type check hoặc test bị lỗi.
4. Chạy từng lệnh chuẩn từ từng thư mục (`apps/backend`, `apps/mobile`) và cập nhật bộ lệnh dev/test/start chính thức vào D-12 và tài liệu root.

### Bối cảnh và Thách thức cốt lõi:
- **Không sử dụng GitHub Actions:** Nhóm không có cloud runner chạy ephemeral database container (như đã ghi nhận trong [supabase-test-isolation-design.md](file:///home/phamhoangthai/Documents/project/agentic-nhom-41/docs/superpowers/specs/2026-11-07-supabase-test-isolation-design.md#L17)). Trong khi giải pháp CI cloud thay thế đang được nghiên cứu, hệ thống cần một pipeline **độc lập nền tảng (platform-agnostic)** có thể chạy cục bộ, tích hợp vào Git Hook (`pre-push`), và sẵn sàng cắm vào bất kỳ nền tảng CI nào (GitLab CI, Woodpecker, Jenkins, v.v.) chỉ bằng một lệnh duy nhất.
- **Ranh giới Unit Test vs Integration Test (D-15 & AGENTS.md):** CI mặc định phải chạy hoàn toàn **hermetic (offline, <1s, 0 database calls ngoài)** để không gây xung đột (race condition) xóa dữ liệu trên Supabase shared dev khi nhiều developer chạy cùng lúc. Các integration test (Supabase isolation và Mobile–FastAPI) được hỗ trợ kích hoạt qua cờ `--all` hoặc lệnh chuyên biệt.

---

## 2. Goals, Non-goals, and Anti-goals

### Goals
- **Chuẩn hóa công cụ kiểm tra Backend (`apps/backend`):**
  - Tích hợp `ruff` làm linter và formatter siêu tốc; thêm cấu hình vào `pyproject.toml`.
  - Tích hợp `mypy` làm type checker cho Python 3.12; cấu hình strict/explicit package bases.
  - Khắc phục triệt để 4 lỗi typing hiện tại trong `src/core/migrations.py`, `src/tools/qdrant.py`, `src/api/routes/health.py` để `mypy src` đạt 0 lỗi.
  - Phân tách lệnh Unit Test offline (`tests.test_app ...`) và Integration Test database (`tests/integration`).
- **Chuẩn hóa công cụ kiểm tra Mobile (`apps/mobile`):**
  - Loại bỏ dòng ghi đè `"jsx": "react"` trong `tsconfig.json` để kế thừa trực tiếp cấu hình chuẩn `"jsx": "react-jsx"` từ `expo/tsconfig.base`, giúp `bunx tsc --noEmit` đạt 0 lỗi.
  - Cấu hình ESLint chuẩn cho Expo / React Native.
  - Thêm các scripts vào `package.json`: `typecheck`, `lint`, `lint:fix`.
- **Pipeline CI Độc lập Nền tảng (`scripts/run-ci.sh`):**
  - Script bash sử dụng `set -euo pipefail`, tự động dừng ngay lập tức với exit code khác 0 khi bất kỳ bước nào thất bại.
  - Mặc định chạy hermetic:
    1. Secret scanning (`scripts/check-secrets.sh`)
    2. Backend checks: `ruff check`, `ruff format --check`, `mypy src`, unit tests offline.
    3. Mobile checks: `typecheck`, `lint`, contract check (`api:check-generated`), `jest` unit test.
  - Hỗ trợ cờ `--all` để chạy thêm cả integration tests (Mobile–FastAPI và Supabase isolation).
  - Cung cấp Git pre-push hook mẫu tại `.githooks/pre-push` và hướng dẫn kích hoạt (`git config core.hooksPath .githooks`).
- **Lệnh Khởi Động & Đồng Bộ D-12:**
  - Hỗ trợ chạy từng dịch vụ: `cd apps/backend && uv run python main.py` và `cd apps/mobile && bun run start`.
  - Cung cấp script khởi động đồng thời cả 2 dịch vụ: `./scripts/run-dev.sh` (trap SIGINT để tắt sạch cả 2 process).
  - Cập nhật ma trận lệnh check / fix chi tiết vào `docs/product/decisions.md` (D-12), `docs/product/spec.md` (Bảng 4), và viết tài liệu hướng dẫn đầy đủ tại `README.md` root.

### Non-goals
- Không phụ thuộc vào GitHub Actions cloud runner.
- Không cài đặt Prettier cho mobile (theo yêu cầu tối giản, ESLint và TypeScript đã đủ).
- Không can thiệp sửa đổi các generated types trong `apps/mobile/src/api/generated/` bằng tay.
- Không để integration test chạy tự động trong luồng pre-push mặc định mà không có chỉ định (tránh phá hủy dữ liệu test dùng chung).

### Anti-goals
- Tuyệt đối không để CI nuốt lỗi hoặc bỏ qua exit code khác 0.
- Không commit file cấu hình chứa token, secret hoặc connection string thật.
- Không thêm dependencies không cần thiết ngoài phạm vi QA/CI.

---

## 3. Constraints

- **Backend:** Python 3.12, quản lý gói bằng `uv` (`pyproject.toml` và `uv.lock`).
- **Mobile:** Bun 1.3.14 (engine), React Native 0.88.1, Expo 58, TypeScript ~6.0.3.
- **Tuân thủ D-12:** Chỉ đưa vào tài liệu D-12 và `spec.md` các lệnh đã thực thi thành công từ root hoặc từ thư mục chỉ định.
- **An toàn bảo mật:** Script quét secret `scripts/check-secrets.sh` luôn chạy đầu tiên.

---

## 4. Approaches Considered

1. **Phương án 1 (Đã chọn): Platform-Agnostic Script (`scripts/run-ci.sh`) kết hợp Git Pre-push Hook.**
   - *Ưu điểm:* Hoạt động 100% độc lập với nền tảng cloud. Developer có thể tự kiểm tra nhanh trước khi push. Khi nhóm chốt được nền tảng CI mới (GitLab CI, Drone CI, Woodpecker, Jenkins), cấu hình pipeline của nền tảng đó chỉ cần đúng một lệnh `./scripts/run-ci.sh`.
   - *Đánh đổi:* Cần developer chủ động kích hoạt Git Hook hoặc chạy script trước khi gửi PR (trong giai đoạn chưa có server CI tập trung).

2. **Phương án 2: Đóng gói Docker / Docker Compose cho CI runner.**
   - *Đánh đổi:* Yêu cầu cài Docker daemon trên mọi máy dev, tốn thời gian build container và cache layer lớn, không tận dụng được tốc độ cực nhanh của `uv` và `bun` cục bộ.

3. **Phương án 3: Chờ chốt nền tảng CI cloud rồi mới cấu hình công cụ.**
   - *Đánh đổi:* Làm nghẽn tiến độ của P1.1 và P1.2; code mới push lên không được kiểm soát chất lượng lint/typing.

---

## 5. Detailed Design & Interface

### 5.1. Backend Tooling (`apps/backend`)

#### Cấu hình `pyproject.toml`
Bổ sung `ruff` và `mypy` vào `dev` dependency group:
```toml
[dependency-groups]
dev = [
    "mypy>=1.15.0",
    "ruff>=0.9.9",
]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "W"]
ignore = []

[tool.mypy]
python_version = "3.12"
explicit_package_bases = true
warn_unused_configs = true
disallow_untyped_defs = false
check_untyped_defs = true
```

#### Sửa 4 lỗi type annotation:
1. `src/core/migrations.py`: Khai báo `down_path: Path | None = ...`.
2. `src/tools/qdrant.py`: Đổi `timeout=5.0` thành `timeout=5`.
3. `src/api/routes/health.py`: Khai báo kiểu `Literal["ok", "unavailable", "unconfigured"]` cho `auth_status` và `Literal["ok", "degraded", "unavailable"]` cho `overall_status`.

#### Lệnh thực thi từ `apps/backend`:
- Lint check: `uv run --locked ruff check .`
- Lint fix: `uv run --locked ruff check --fix .`
- Format check: `uv run --locked ruff format --check .`
- Format fix: `uv run --locked ruff format .`
- Type check: `uv run --locked mypy --explicit-package-bases src`
- Unit tests (offline): `uv run --locked python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations`
- Integration tests (database): `uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v`
- Khởi động backend API: `uv run python main.py`

---

### 5.2. Mobile Tooling (`apps/mobile`)

#### Cấu hình `tsconfig.json`
Bỏ dòng ghi đè `"jsx": "react"` trong `compilerOptions` để tự động kế thừa `"jsx": "react-jsx"` từ `expo/tsconfig.base`. Không gây tác dụng phụ, khôi phục đúng chuẩn của Expo 58 và loại bỏ 17 lỗi UMD global của TypeScript.

```json
{
  "extends": "expo/tsconfig.base",
  "compilerOptions": {
    "strict": true,
    "types": ["bun", "jest", "node"]
  },
  "include": ["App.tsx", "src", "tests"]
}
```

#### Cấu hình `package.json` scripts
```json
{
  "scripts": {
    "start": "expo start",
    "typecheck": "tsc --noEmit",
    "lint": "eslint . --max-warnings=0",
    "lint:fix": "eslint . --fix",
    "api:export": "cd ../backend && uv run python scripts/export_openapi.py ../mobile/openapi.json",
    "api:generate": "bun run api:export && bunx openapi-typescript openapi.json -o src/api/generated/schema.ts",
    "api:check-generated": "bun run api:generate && git diff --exit-code -- openapi.json src/api/generated",
    "test": "jest --runInBand",
    "test:integration": "bun test tests/api.integration.bun.test.ts"
  }
}
```

---

### 5.3. Pipeline CI Runner (`scripts/run-ci.sh`) & Dev Runner (`scripts/run-dev.sh`)

#### `scripts/run-ci.sh`
Điều phối toàn bộ quy trình kiểm tra với cờ `set -euo pipefail`:
```bash
#!/usr/bin/env bash
set -euo pipefail

RUN_INTEGRATION=false
if [[ "${1:-}" == "--all" || "${1:-}" == "--integration" ]]; then
    RUN_INTEGRATION=true
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "=== [1/3] Quét rò rỉ Secret ==="
./scripts/check-secrets.sh "$REPO_ROOT"

echo "=== [2/3] Kiểm tra Backend ==="
cd "$REPO_ROOT/apps/backend"
echo "-> Ruff Format Check..."
uv run --locked ruff format --check .
echo "-> Ruff Lint Check..."
uv run --locked ruff check .
echo "-> Mypy Type Check..."
uv run --locked mypy --explicit-package-bases src
echo "-> Backend Unit Tests (offline)..."
uv run --locked python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations

if [ "$RUN_INTEGRATION" = true ]; then
    echo "-> Backend Database Integration Tests..."
    uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v
fi

echo "=== [3/3] Kiểm tra Mobile ==="
cd "$REPO_ROOT/apps/mobile"
echo "-> TypeScript Check..."
bun run typecheck
echo "-> ESLint Check..."
bun run lint
echo "-> OpenAPI Contract Drift Check..."
bun run api:check-generated
echo "-> Mobile Unit Tests..."
bun run test

if [ "$RUN_INTEGRATION" = true ]; then
    echo "-> Mobile Integration Tests..."
    bun run test:integration
fi

echo "✅ TOÀN BỘ CÁC BƯỚC CI ĐÃ THÀNH CÔNG!"
```

#### `scripts/run-dev.sh`
Khởi động đồng thời Backend API và Expo Metro Bundler:
```bash
#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

trap 'kill $(jobs -p) 2>/dev/null || true' EXIT SIGINT SIGTERM

echo "Khởi động Backend API trên cổng 4000..."
(cd "$REPO_ROOT/apps/backend" && uv run python main.py) &

echo "Khởi động Mobile Expo Bundler..."
(cd "$REPO_ROOT/apps/mobile" && bun run start) &

wait
```

#### Git Pre-push Hook (`.githooks/pre-push`)
```bash
#!/usr/bin/env bash
set -e
echo "Đang chạy CI checks trước khi push..."
./scripts/run-ci.sh
```

---

### 5.4. Đồng bộ Quyết định D-12 & Tài liệu Root

#### Cập nhật `docs/product/decisions.md` (D-12) & `docs/product/spec.md`:
Ghi nhận đầy đủ các lệnh đã kiểm chứng thành công từ repository root:
- Cài backend: `cd apps/backend && uv sync --locked`
- Backend format check: `cd apps/backend && uv run --locked ruff format --check .`
- Backend format fix: `cd apps/backend && uv run --locked ruff format .`
- Backend lint check: `cd apps/backend && uv run --locked ruff check .`
- Backend lint fix: `cd apps/backend && uv run --locked ruff check --fix .`
- Backend type check: `cd apps/backend && uv run --locked mypy --explicit-package-bases src`
- Backend unit test: `cd apps/backend && uv run --locked python -m unittest tests.test_app tests.test_db tests.test_models tests.test_retention tests.test_qdrant tests.test_mock_services_and_eval tests.test_setup_test_db tests.test_health_endpoint tests.test_migrations`
- Backend integration test: `cd apps/backend && uv run --locked python -m unittest discover -s tests/integration -t . -p "test_*.py" -v`
- Khởi động backend API: `cd apps/backend && uv run python main.py`
- Cài mobile: `cd apps/mobile && bun install --frozen-lockfile`
- Mobile lint check: `cd apps/mobile && bun run lint`
- Mobile lint fix: `cd apps/mobile && bun run lint:fix`
- Mobile type check: `cd apps/mobile && bun run typecheck`
- Mobile contract check: `cd apps/mobile && bun run api:check-generated`
- Mobile component test: `cd apps/mobile && bun run test`
- Mobile integration test: `cd apps/mobile && bun run test:integration`
- Khởi động mobile app: `cd apps/mobile && bun run start`
- Quét secret: `./scripts/check-secrets.sh`
- Pipeline CI kiểm tra toàn bộ: `./scripts/run-ci.sh` (hoặc `./scripts/run-ci.sh --all` kèm integration)
- Khởi động toàn bộ dev: `./scripts/run-dev.sh`

#### Cập nhật `README.md` root:
Cung cấp hướng dẫn đầy đủ từ yêu cầu hệ thống, cấu hình biến môi trường, các lệnh dev/test/lint cho từng phần và cách sử dụng script CI / dev chung.

---

## 6. What's Left to the Builder

- Cài đặt và lock chính xác các dependencies dev của Python (`ruff`, `mypy`) và mobile (`eslint`).
- Format lại code backend để đạt chuẩn `ruff format`.
- Khắc phục 4 lỗi type annotation cụ thể trong backend và xóa dòng `"jsx": "react"` trong `tsconfig.json`.
- Tạo script thực thi `scripts/run-ci.sh`, `scripts/run-dev.sh`, `.githooks/pre-push` và cấp quyền `chmod +x`.
- Xác nhận toàn bộ chuỗi lệnh chạy thành công từ root repo trước khi cập nhật D-12, `spec.md` và `README.md`.
