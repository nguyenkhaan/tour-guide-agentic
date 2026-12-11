# Hướng dẫn Deploy Production (Backend PaaS + Cloudflare R2 & Mobile APK trên GitHub Release)

Tài liệu này chia rõ 3 phần:

1. **Các file source code cần cập nhật** (chính xác file nào, sửa đoạn nào).
2. **Các biến cần cập nhật trong 2 file `.env.production`** (bỏ qua bước tạo Supabase và Qdrant vì bạn đã thiết lập xong).
3. **Trình tự các bước deploy**: Deploy Backend trước → Release APK lên GitHub Release sau, kèm đầy đủ lệnh chạy.

> **Lưu ý kiến trúc bắt buộc:**
>
> - **Root Directory / Docker context phải là thư mục gốc repo (`.`)** vì backend đọc `data/` và `skills/` ngoài `apps/backend/`.
> - **Uvicorn bắt buộc chạy `--workers 1`** vì các background polling job (`CHAT_PLAN_JOBS`, `NARRATION_RUNS`, `_run_store`, companion runs) đang lưu trong RAM process.

---

## Phần A — Tổng hợp các vị trí cần cập nhật Source Code

Chỉ cần cập nhật **4 file** dưới đây (thêm `Dockerfile` nếu deploy bằng Docker):

| # | File                                 | Bắt buộc?                                                            | Nội dung cần cập nhật                                                                                                                                                             |
| - | ------------------------------------ | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | `.gitignore`                       | **Bắt buộc**                                                   | Thêm `.env.production` và `*.env.production` để không commit nhầm 2 file env production.                                                                                    |
| 2 | `apps/backend/src/core/storage.py` | **Khuyên dùng** *(hoặc dùng 2 biến `AWS_*` ở Phần B)* | Thêm `request_checksum_calculation="when_required"` và `response_checksum_validation="when_required"` vào `Config(...)` để `boto3>=1.44.1` tương thích Cloudflare R2. |
| 3 | `apps/mobile/app.json`             | **Bắt buộc mỗi lần release**                                 | Cập nhật `expo.version` và thêm `expo.android.versionCode` (số nguyên tăng dần: `1`, `2`, `3`...).                                                                  |
| 4 | `apps/mobile/eas.json`             | **Bắt buộc**                                                   | Thêm profile `production-apk` (`buildType: "apk"`, `environment: "production"`) để đọc biến từ EAS Environment Variables thay vì hardcode URL cũ.                      |
| 5 | `Dockerfile` *(ở root repo)*    | Chỉ khi deploy bằng Docker (Railway / Fly.io / Render Docker)        | Tạo mới Dockerfile đóng gói `apps/backend/`, `data/`, `skills/` và chạy `uvicorn --workers 1`.                                                                         |

> **Các file KHÔNG cần sửa code:** `apps/backend/src/core/setting.py`, `apps/backend/src/app.py`, `apps/backend/src/db.py`, `apps/backend/main.py` (production chạy thẳng `uvicorn src.app:app`, không chạy `main.py` vì có `reload=True`), và `apps/mobile/src/config/environment.ts` (đã đọc `EXPO_PUBLIC_*` và kiểm tra HTTPS sẵn).

### Chi tiết từng file source code cần sửa

#### 1. `.gitignore` (thêm vào cuối file)

```gitignore
# Production env files (never commit)
.env.production
*.env.production
```

#### 2. `apps/backend/src/core/storage.py` (tương thích `boto3>=1.44.1` với Cloudflare R2)

Tại **2 chỗ** khởi tạo `Config(...)` trong `_get_client()` (dòng 108–114) và `_get_presign_client()` (dòng 187–193), bổ sung 2 tham số checksum:

```python
config=Config(
    signature_version="s3v4",
    s3={"addressing_style": "path"},
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
    connect_timeout=5,
    read_timeout=15,
    retries={"max_attempts": 2, "mode": "standard"},
),
```

*(Nếu chưa muốn sửa `storage.py`, bạn có thể bỏ qua file này và khai báo 2 biến `AWS_REQUEST_CHECKSUM_CALCULATION=when_required` + `AWS_RESPONSE_CHECKSUM_VALIDATION=when_required` trong `apps/backend/.env.production` ở Phần B.)*

#### 3. `apps/mobile/app.json`

Cập nhật `version` và thêm `versionCode` trong mục `android`:

```json
{
  "expo": {
    "version": "0.1.0",
    "android": {
      "package": "com.nguyenkhanh23.tourguideagent",
      "versionCode": 1
    }
  }
}
```

#### 4. `apps/mobile/eas.json`

Thêm profile `production-apk` (giữ hoặc cập nhật lại `preview` nếu cần):

```json
{
  "cli": {
    "version": ">= 16.0.0"
  },
  "build": {
    "preview": {
      "distribution": "internal",
      "android": {
        "buildType": "apk"
      },
      "env": {
        "EXPO_PUBLIC_API_BASE_URL": "https://<your-backend-domain>"
      }
    },
    "production-apk": {
      "distribution": "internal",
      "environment": "production",
      "android": {
        "buildType": "apk"
      }
    }
  }
}
```

#### 5. `Dockerfile` tại thư mục gốc repo *(chỉ tạo khi deploy bằng Docker trên Railway / Fly.io / Render Docker)*

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY apps/backend/pyproject.toml apps/backend/uv.lock apps/backend/
RUN cd apps/backend && uv sync --locked --no-dev

COPY data/ data/
COPY skills/ skills/
COPY apps/backend/ apps/backend/

WORKDIR /app/apps/backend
EXPOSE 4000

CMD ["sh", "-c", "uv run --no-sync uvicorn src.app:app --host 0.0.0.0 --port ${PORT:-4000} --workers 1"]
```

---

## Phần B — Tổng hợp các biến cần cập nhật trong 2 file `.env.production`

### 1. File `apps/backend/.env.production` (KHÔNG commit)

#### Nhóm 1 — Các biến PHẢI CẬP NHẬT / THÊM MỚI so với `.env` local

| Biến                                      | Giá trị local cũ                        | Giá trị Production cần cập nhật                | Ghi chú                                                                                                                                          |
| ------------------------------------------ | ------------------------------------------ | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `APP_ENV`                                | `development`                            | `production`                                      | Bật chế độ production (ép SMTP bảo mật, gắn nhãn readiness).                                                                             |
| `CORS_ALLOWED_ORIGINS`                   | `http://localhost:...`                   | `https://<web-domain-neu-co>`                     | Mobile APK không bị chặn CORS; chỉ cần điền domain web nếu có dùng web.                                                                 |
| `ACCESS_SECRET`                          | secret dev                                 | `<chuoi-ngau-nhien-moi-toi-thieu-32-ky-tu>`       | Bắt buộc khác `REFRESH_SECRET`, sinh mới riêng cho production.                                                                             |
| `REFRESH_SECRET`                         | secret dev                                 | `<chuoi-ngau-nhien-moi-khac-access-secret>`       | Bắt buộc khác `ACCESS_SECRET`, dài ≥ 32 byte.                                                                                              |
| `SUPPORTED_PROVIDERS`                    | *(hay bị quên)*                        | `openrouter,openai,anthropic`                     | **Bắt buộc phải có** (`setting.py` không có default, thiếu sẽ crash lúc start).                                                  |
| `AGENT_MODEL_PROVIDER`                   | `openrouter`                             | `openrouter` *(hoặc `openai`/`anthropic`)* | Phải nằm trong `SUPPORTED_PROVIDERS`.                                                                                                         |
| `AGENT_MODEL`                            | `openrouter/free`                        | `<pinned-model-slug>`                             | Ghim model cố định (không dùng `openrouter/free` ở production theo D-03).                                                                 |
| `AGENT_API_KEY`                          | key dev                                    | `<your-production-llm-api-key>`                   | Key tương ứng với `AGENT_MODEL_PROVIDER`.                                                                                                   |
| `AGENT_TIMEOUT_MS`                       | `10000`                                  | `20000`                                           | Tránh timeout sớm khi model phản hồi chậm.                                                                                                   |
| `AGENT_MAX_OUTPUT_TOKENS`                | `1024`                                   | `2048`                                            | Đủ dung lượng cho lịch trình/nhiều ngày.                                                                                                  |
| `AGENT_CONTEXT_WINDOW_TOKENS`            | *(trống)*                               | `128000` *(theo model)*                         | Bắt buộc có để context compaction (D-13) hoạt động.                                                                                       |
| `RAG_RETRIEVAL_MODE`                     | *(trống)*                               | `dense` *(hoặc `hybrid_bm25_rrf`)*           | **Không** đặt `hybrid_bm25_rrf_rerank` vì PaaS không có CUDA GPU.                                                                   |
| `STORAGE_PROVIDER`                       | `minio`                                  | `s3`                                              | `storage.py` dùng `s3` cho Cloudflare R2.                                                                                                    |
| `STORAGE_ENDPOINT_URL`                   | `http://localhost:9000`                  | `https://<account-id>.r2.cloudflarestorage.com`   | S3 API Endpoint của Cloudflare R2.                                                                                                               |
| `STORAGE_ACCESS_KEY`                     | `minioadmin`                             | `<your-r2-access-key-id>`                         | Tạo trong Cloudflare R2 → Manage R2 API Tokens.                                                                                                 |
| `STORAGE_SECRET_KEY`                     | `minioadmin123`                          | `<your-r2-secret-access-key>`                     | Tạo cùng R2 API Token (quyền Object Read & Write).                                                                                             |
| `STORAGE_BUCKET_NAME`                    | `tour-guide-media`                       | `tour-guide-media`                                | Tạo sẵn bucket tên này trên Cloudflare R2.                                                                                                   |
| `STORAGE_REGION`                         | `us-east-1`                              | `auto`                                            | Giá trị bắt buộc cho Cloudflare R2.                                                                                                           |
| `STORAGE_PUBLIC_URL_PREFIX`              | `http://localhost:9000/tour-guide-media` | `https://<account-id>.r2.cloudflarestorage.com`   | **Phải trùng `STORAGE_ENDPOINT_URL`** (hoặc để trống); **không** điền `pub-xxx.r2.dev` để presigned URL S3v4 hợp lệ. |
| `AWS_REQUEST_CHECKSUM_CALCULATION`       | *(chưa có)*                            | `when_required`                                   | Chống lỗi checksum của `boto3>=1.44.1` với R2 (an toàn kể cả khi đã sửa `storage.py`).                                              |
| `AWS_RESPONSE_CHECKSUM_VALIDATION`       | *(chưa có)*                            | `when_required`                                   | Đi cặp với biến trên cho Cloudflare R2.                                                                                                      |
| `SMTP_HOST`                              | `127.0.0.1` / Mailpit                    | `smtp.gmail.com` *(hoặc SMTP provider)*        | Bắt buộc nếu dùng tính năng quên mật khẩu ở `APP_ENV=production`.                                                                     |
| `SMTP_PORT`                              | `1025`                                   | `587` *(starttls)* hoặc `465` *(ssl)*      | Khớp với `SMTP_SECURITY`.                                                                                                                     |
| `SMTP_SECURITY`                          | `none`                                   | `starttls` *(hoặc `ssl`)*                    | `APP_ENV=production` **cấm** `none`.                                                                                                   |
| `SMTP_USERNAME`                          | *(trống)*                               | `<your-smtp-email>`                               | Tài khoản SMTP thật.                                                                                                                           |
| `SMTP_PASSWORD`                          | *(trống)*                               | `<your-smtp-app-password>`                        | App Password / mật khẩu SMTP.                                                                                                                   |
| `SMTP_FROM`                              | `no-reply@tourguide.test`                | `<your-smtp-from-email>`                          | Địa chỉ người gửi hiển thị trên email OTP.                                                                                               |
| `PYTHON_VERSION` *(chỉ trên Render)* | *(chưa có)*                            | `3.12.8`                                          | Khóa đúng Python 3.12 trên Render Python native.                                                                                              |

#### Nhóm 2 — Các biến GIỮ NGUYÊN (copy trực tiếp giá trị bạn đã có sang `apps/backend/.env.production`)

- `DATABASE_URL` *(Supabase Postgres Pooler bạn đã setup)*
- `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION_NAME`, `QDRANT_COLLECTION_VERSION` *(Qdrant Cloud bạn đã setup)*
- `GEMINI_API_KEY` *(Gemini Embedding 2)*
- `JWT_ALGORITHM=HS256`, `AGENT_MAX_RETRIES=1`, `AGENT_TEMPERATURE=0`
- `GOOGLE_MAPS_API_KEY`, `ORS_API_KEY` *(tùy chọn cho routing)*

*(Không cần đưa `TEST_DATABASE_URL`, `TEST_DB_SCHEMA`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` lên môi trường production.)*

---

### 2. File `apps/mobile/.env.production` (KHÔNG commit)

| Biến                               | Giá trị local cũ      | Giá trị Production cần cập nhật                         | Ghi chú                                                                                                              |
| ----------------------------------- | ------------------------ | ------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| `EXPO_PUBLIC_API_BASE_URL`        | `http://10.0.2.2:4000` | `https://<your-backend-domain>`                            | **Bắt buộc `https://`**, không có `/` ở cuối. Cập nhật sau khi xong Giai đoạn 2 (Deploy Backend). |
| `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` | *(trống)*             | `<your-google-maps-js-client-key>` *(hoặc để trống)* | Để trống app tự dùng Leaflet + OpenStreetMap (D-06). Không đưa key server vào đây.                         |

---

## Phần C — Các bước thực hiện Deploy & Release

### Giai đoạn 1 — Chuẩn bị repo, Cloudflare R2 và `apps/backend/.env.production`

#### Bước 1.1: Cập nhật source code ở Phần A và kiểm tra `.gitignore`

Sau khi cập nhật `.gitignore` (và `apps/backend/src/core/storage.py` nếu chọn sửa code), chạy từ thư mục gốc repo:

```bash
# Xác nhận Git đã bỏ qua cả 2 file .env.production
git check-ignore -v apps/backend/.env.production apps/mobile/.env.production

# Kiểm tra CI & secret scan trước khi deploy
./scripts/run-ci.sh
```

#### Bước 1.2: Tạo bucket & API Token trên Cloudflare R2 (thay MinIO local)

1. Mở Cloudflare Dashboard → **R2 Object Storage** → **Create bucket** tên `tour-guide-media`.
2. Vào **Manage R2 API Tokens** → **Create API token** (quyền **Object Read & Write** cho bucket `tour-guide-media`).
3. Lấy 3 giá trị: **S3 API Endpoint** (`https://<account-id>.r2.cloudflarestorage.com`), **Access Key ID**, **Secret Access Key**.

#### Bước 1.3: Sinh JWT secrets mới & tạo `apps/backend/.env.production`

```bash
python3 -c "import secrets; print('ACCESS_SECRET=' + secrets.token_urlsafe(48)); print('REFRESH_SECRET=' + secrets.token_urlsafe(48))"
```

Điền đầy đủ các biến ở **Phần B mục 1** vào `apps/backend/.env.production`, sau đó kiểm tra nhanh kết nối từ máy local (vì `setting.py` chỉ tự đọc `.env` nên cần nạp rõ `.env.production` qua `source`):

```bash
(
  set -a
  source apps/backend/.env.production
  set +a
  cd apps/backend
  uv sync --locked
  uv run python scripts/check_db.py
  uv run python scripts/check_qdrant.py
  uv run python -c "from src.core.storage import create_storage_service; print(create_storage_service().check_connection())"
)
```

*(Kết quả mong đợi: DB, Qdrant và R2 đều báo `Connected successfully`.)*

---

### Giai đoạn 2 — Deploy Backend lên PaaS (Render / Railway / Fly.io)

#### Bước 2.1: Commit & push thay đổi source code chuẩn bị deploy

```bash
git status
./scripts/check-secrets.sh
git add .gitignore apps/backend/src/core/storage.py
# (Thêm Dockerfile nếu bạn dùng Docker)
git commit -m "chore: prepare backend production config"
git push origin main
```

#### Bước 2.2: Deploy Backend

**Cách 1 — Render Web Service (Python native, không cần Docker):**

1. Vào Render Dashboard → **New +** → **Web Service** → chọn repo GitHub, branch `main`.
2. Cấu hình:
   - **Root Directory**: *(để trống — dùng root repo `.`)*
   - **Build Command**:
     ```bash
     cd apps/backend && pip install --no-cache-dir uv && uv sync --locked --no-dev
     ```
   - **Start Command**:
     ```bash
     cd apps/backend && uv run --no-sync uvicorn src.app:app --host 0.0.0.0 --port ${PORT:-4000} --workers 1
     ```
   - **Health Check Path**: `/api/health/liveness`
3. Tab **Environment** → **Add from .env** → dán toàn bộ nội dung `apps/backend/.env.production` (nhớ có `PYTHON_VERSION=3.12.8`).
4. Bấm **Create Web Service** / **Manual Deploy** và lấy URL HTTPS (ví dụ `https://tour-guide-agentic.onrender.com`).

**Cách 2 — Railway hoặc Fly.io (dùng `Dockerfile` ở Phần A):**

- **Railway**: nạp nội dung `apps/backend/.env.production` vào Variables (Raw Editor) trên dashboard, rồi chạy:
  ```bash
  railway login
  railway link
  railway up
  ```
- **Fly.io**:
  ```bash
  fly launch --no-deploy --dockerfile Dockerfile
  fly secrets import < apps/backend/.env.production
  fly deploy
  ```

#### Bước 2.3: Xác minh Backend Production hoạt động

```bash
export BACKEND_URL="https://<your-backend-domain>"

# 1. Liveness (HTTP 200)
curl -i -fsS "$BACKEND_URL/api/health/liveness"

# 2. Readiness (HTTP 200, database/qdrant/auth đều status: "ok")
curl -i -fsS "$BACKEND_URL/api/health/readiness"

# 3. Kiểm tra đọc được data/destinations (da-lat, nha-trang)
curl -fsS "$BACKEND_URL/api/destinations"
```

---

### Giai đoạn 3 — Build Mobile APK (`apps/mobile/`) bằng EAS Build Cloud

#### Bước 3.1: Tạo `apps/mobile/.env.production` với URL Backend vừa deploy

Điền biến ở **Phần B mục 2** vào `apps/mobile/.env.production`:

```dotenv
EXPO_PUBLIC_API_BASE_URL=https://<your-backend-domain>
EXPO_PUBLIC_GOOGLE_MAPS_API_KEY=
```

#### Bước 3.2: Cập nhật `apps/mobile/app.json` & `apps/mobile/eas.json` rồi kiểm tra Mobile

Thực hiện sửa `app.json` và `eas.json` như **Phần A mục 3 & 4**, sau đó kiểm tra contract & build readiness:

```bash
cd apps/mobile
bun install --frozen-lockfile
bun run api:check-generated
bun run lint
bun run typecheck
bun run test
```

Commit & push thay đổi `apps/mobile/app.json` và `apps/mobile/eas.json` trước khi build:

```bash
cd ../..
./scripts/check-secrets.sh
git add apps/mobile/app.json apps/mobile/eas.json
git commit -m "chore(mobile): configure production APK release"
git push origin main
```

#### Bước 3.3: Đẩy biến từ `apps/mobile/.env.production` lên EAS & chạy Build APK

> Vì `apps/mobile/.env.production` bị `.gitignore` chặn, EAS Cloud không tự tải file này lên; bắt buộc đẩy lên EAS bằng `env:push`.

```bash
cd apps/mobile

# 1. Đăng nhập Expo (nếu chưa)
bunx eas-cli whoami || bunx eas-cli login

# 2. Đẩy biến từ .env.production lên EAS environment "production"
bunx eas-cli env:push --environment production --path .env.production
bunx eas-cli env:list --environment production

# 3. Build APK trên EAS Cloud
bunx eas-cli build --platform android --profile production-apk
```

#### Bước 3.4: Tải file APK, tạo SHA-256 và test cài trên Android thật

```bash
export RELEASE_VERSION="v0.1.0"
export APK_URL="<link-apk-tu-eas-build>"

mkdir -p /tmp/tour-guide-release
curl -fL "$APK_URL" -o "/tmp/tour-guide-release/tour-guide-agent-${RELEASE_VERSION}.apk"

(
  cd /tmp/tour-guide-release
  sha256sum "tour-guide-agent-${RELEASE_VERSION}.apk" > SHA256SUMS.txt
  cat SHA256SUMS.txt
)

# Cài thử qua USB/Emulator và kiểm tra đăng nhập, điểm đến, chat RAG, lập lịch, upload ảnh R2
adb install -r "/tmp/tour-guide-release/tour-guide-agent-${RELEASE_VERSION}.apk"
```

---

### Giai đoạn 4 — Phát hành APK lên GitHub Release

#### Bước 4.1: Quét secret, gắn Tag và đăng GitHub Release

```bash
# Đứng tại root repo
export RELEASE_VERSION="v0.1.0"

# 1. Đảm bảo không lọt .env.production hay .apk vào Git
git status
./scripts/check-secrets.sh

# 2. Đăng nhập GitHub CLI (nếu chưa)
gh auth status || gh auth login

# 3. Tạo & push tag
git tag -a "$RELEASE_VERSION" -m "Release $RELEASE_VERSION"
git push origin "$RELEASE_VERSION"

# 4. Tạo GitHub Release đính kèm APK và SHA256SUMS.txt
gh release create "$RELEASE_VERSION" \
  "/tmp/tour-guide-release/tour-guide-agent-${RELEASE_VERSION}.apk" \
  "/tmp/tour-guide-release/SHA256SUMS.txt" \
  --title "Tour Guide Agent ${RELEASE_VERSION}" \
  --notes "Android APK production release (${RELEASE_VERSION}). Tải file .apk trong mục Assets để cài đặt."

# 5. Xác minh release
gh release view "$RELEASE_VERSION"
```

---

## Troubleshooting nhanh

| Lỗi gặp phải                                                     | Nguyên nhân                                                          | Cách xử lý                                                                                                                                                              |
| ------------------------------------------------------------------- | ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `KeyError: 'Environment variable SUPPORTED_PROVIDERS is missing'` | Quên thêm `SUPPORTED_PROVIDERS` trên PaaS                         | Thêm `SUPPORTED_PROVIDERS=openrouter,openai,anthropic`.                                                                                                                 |
| `GET /api/destinations` lỗi `503`                              | Set Root Directory là `apps/backend` thay vì `.`                 | Đặt Root Directory là `.` (hoặc copy cả `data/` + `skills/` vào Docker).                                                                                       |
| Polling tạo lịch bị `404`                                      | Chạy Uvicorn `--workers > 1` hoặc instance bị restart             | Giữ `--workers 1` và dùng gói RAM ≥ 1 GB.                                                                                                                           |
| Upload R2 lỗi `XAmzContentSHA256Mismatch` / 400                  | `boto3>=1.44.1` gửi checksum header mới không hợp R2             | Cập nhật `storage.py` (Phần A mục 2) và/hoặc đặt 2 biến `AWS_REQUEST_CHECKSUM_CALCULATION=when_required`, `AWS_RESPONSE_CHECKSUM_VALIDATION=when_required`. |
| Ảnh R2 lỗi `403`/`400` khi mở trên mobile                   | Đặt `STORAGE_PUBLIC_URL_PREFIX` là `pub-xxx.r2.dev`             | Đặt `STORAGE_PUBLIC_URL_PREFIX` giống `STORAGE_ENDPOINT_URL` (`https://<account-id>.r2.cloudflarestorage.com`).                                                   |
| App báo `EXPO_PUBLIC_API_BASE_URL must use HTTPS`                | URL là `http://` hoặc quên `eas-cli env:push` trước khi build | Sửa URL thành `https://...` trong `apps/mobile/.env.production`, chạy lại `eas-cli env:push` rồi build lại APK.                                                |
