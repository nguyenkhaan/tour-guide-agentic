# Tour Guide Agent

Ứng dụng trợ lý du lịch thông minh trên di động, giúp du khách Việt và quốc tế (nhóm 1–6 người, chuyến đi 1–5 ngày) tự động lập kế hoạch, khám phá điểm đến và ứng phó sự cố linh hoạt với dữ liệu có kiểm chứng. Phiên bản hiện tại khởi điểm hỗ trợ **Đà Lạt** và **Nha Trang** (song ngữ Việt – Anh).

**Tài khoản demo số 1**: nguyenkhaan@gmail.com | password: cloudian123

**Tài khoản demo số 2:** 24520059@gm.uit.edu.vn| password: cloudian123!

**Lưu ý**: Chức năng Login by Facebook, Google, ... chưa được hoàn thiện. Hiện tại chỉ dùng được chức năng login bằng tài khoản + password.

---

## 1. Giới thiệu

Khi tự lập kế hoạch du lịch, du khách thường mất nhiều thời gian tổng hợp thông tin rời rạc, khó xử lý tình huống phát sinh trên đường đi và dễ gặp rủi ro khi công cụ AI bịa đặt giá vé, giờ mở cửa hoặc lịch trình thiếu thực tế. **Tour Guide Agent** được xây dựng để giải quyết các bài toán đó bằng những tính năng chính sau:

- **Thu thập nhu cầu & tạo hồ sơ chuyến đi:** Hỗ trợ chọn điểm đến và khai báo nhu cầu qua biểu mẫu hoặc hội thoại tự nhiên; tự động hỏi làm rõ khi thiếu hoặc mâu thuẫn thông tin và gợi ý địa điểm phù hợp.
- **Lập lịch trình nhiều ngày có kiểm chứng:** Xây dựng lịch trình theo từng khung giờ dựa trên giờ mở cửa, dự báo thời tiết thực tế, thời gian di chuyển, vùng hạn chế và ngân sách; tự động kiểm tra và sửa lỗi tối đa 4 vòng, gắn nhãn minh bạch mọi dữ liệu chưa xác minh.
- **Rà soát lịch trình đa tác tử:** Ba tác tử chỉ đọc (chuyên gia địa phương, kiểm tra ngân sách, đánh giá an toàn) cùng kiểm tra lịch trình để chỉ ra các cảnh báo cụ thể trước khi người dùng xác nhận.
- **Bản đồ tương tác & theo dõi hành trình:** Hiển thị các điểm dừng và lộ trình theo ngày trên bản đồ OpenStreetMap/vệ tinh; hỗ trợ chỉnh sửa, tối ưu lại lịch trình, đánh dấu hoạt động hoàn thành và xem tổng kết sau chuyến đi.
- **Cẩm nang, hỏi đáp & thuyết minh song ngữ có nguồn (RAG):** Tra cứu thông tin Việt – Anh, hỏi đáp bằng văn bản hoặc giọng nói, so sánh địa điểm, gợi ý địa điểm gần đây và nghe đọc thuyết minh tự động kèm trích dẫn nguồn đã kiểm duyệt; từ chối suy đoán khi kho dữ liệu chưa có bằng chứng.
- **Trợ lý đồng hành & xử lý sự cố:** Giải đáp nhanh điểm đến tiếp theo, thời tiết, đường đi trong suốt hành trình; hỗ trợ báo sự cố (mưa lớn, trễ giờ, đóng cửa, mệt mỏi) để nhận 1–3 phương án điều chỉnh khả thi và tiếp tục xử lý ngay cả khi bị ngắt phiên.
- **Ghi nhớ sở thích & kiểm soát quyền riêng tư:** Cá nhân hóa chuyến đi sau theo từng người dùng và điểm đến; yêu cầu đồng thuận riêng cho thông tin sức khỏe nhạy cảm, cho phép xem/sửa/xóa toàn bộ bộ nhớ và tự động hết hạn dữ liệu theo chính sách.
- **Đặt chỗ giả lập có cổng phê duyệt:** Mô phỏng quy trình tìm kiếm, giữ chỗ, xác nhận và hủy đặt chỗ gắn với ngân sách chuyến đi, yêu cầu người dùng đối chiếu giá và xác nhận phê duyệt dùng một lần (không kết nối thanh toán thật).
- **Minh bạch tiến trình AI & bảng đánh giá:** Hiển thị tóm tắt các bước xử lý của trợ lý ngay trên ứng dụng và cung cấp trang web quản trị hỗ trợ chạy, theo dõi bộ đánh giá chất lượng AI tự động.

---

## 2. Kiến trúc & Công nghệ chính

| Thành phần                         | Thư mục              | Công nghệ chính                                                                                                                                                 |
| ------------------------------------ | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Ứng dụng di động**       | `apps/mobile/`       | React Native, Expo, TypeScript, React Navigation, Bun, Leaflet (OpenStreetMap), Expo Speech / Speech Recognition / Location                                        |
| **Máy chủ API & AI**         | `apps/backend/`      | Python 3.12, FastAPI, Pydantic, SQLAlchemy (async), PyJWT, LangGraph, LangChain (OpenRouter / OpenAI / Anthropic / Groq), Google Gemini Embedding 2                |
| **Dữ liệu & Lưu trữ**      | Cloud / Local          | PostgreSQL (Supabase), Qdrant Cloud (Vector DB cho RAG), MinIO / Object Storage tương thích S3                                                                  |
| **Dịch vụ ngoài**           | Tích hợp từ Backend | Open-Meteo (thời tiết), openrouteservice / Google Routes (lộ trình), OpenStreetMap, CARTO Voyager & Esri World Imagery (bản đồ), SMTP / Mailpit (OTP email) |
| **Web quản trị đánh giá** | `apps/dashboard/`    | React, Vite, TypeScript, Cloudflare Workers (Wrangler)                                                                                                             |

---

## 3. Yêu cầu môi trường

Trước khi cài đặt trên máy cá nhân, cần chuẩn bị:

- **Python `3.12`** và **`uv`** (quản lý gói và môi trường ảo Python)
- **Bun `1.3.14`** (dùng cho cả ứng dụng di động và web dashboard; không dùng Node.js/npm)
- **Git** và **`ripgrep` (`rg`)** (dùng cho lệnh kiểm tra rò rỉ khóa bảo mật)
- **Môi trường chạy ứng dụng di động:** Android Emulator, iOS Simulator, hoặc điện thoại thật cài ứng dụng **Expo Go**
- **Khóa dịch vụ cần thiết:**
  - Cơ sở dữ liệu PostgreSQL (khuyến nghị Supabase Postgres đã chạy migration trong `apps/backend/migrations/`)
  - API key cho nhà cung cấp mô hình ngôn ngữ (mặc định dùng OpenRouter; hỗ trợ thêm OpenAI, Anthropic, Groq)
  - *Nếu dùng tính năng hỏi đáp/thuyết minh có nguồn (RAG):* Qdrant Cloud và Google Gemini API key (cho mô hình embedding)

---

## 4. Hướng dẫn cài đặt và chạy Local

### Bước 1: Tải mã nguồn

```bash
git clone <url-repository>
cd nhom-41
```

### Bước 2: Cài đặt thư viện

Cài đặt cho **Backend**:

```bash
cd apps/backend
uv sync --locked
```

Cài đặt cho **Mobile**:

```bash
cd apps/mobile
bun install --frozen-lockfile
```

*(Tùy chọn)* Cài đặt cho **Web Dashboard đánh giá**:

```bash
cd apps/dashboard
bun install --frozen-lockfile
```

### Bước 3: Cấu hình biến môi trường

#### 3.1. Backend (`apps/backend/.env`)

Tạo tệp `.env` từ tệp mẫu:

```bash
cd apps/backend
cp .env.example .env
```

Điền các biến **bắt buộc** để chạy ứng dụng:

| Biến môi trường      | Mô tả                                                                                                                   |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`         | Chuỗi kết nối PostgreSQL (Supabase Postgres)                                                                           |
| `ACCESS_SECRET`        | Chuỗi bí mật ký access token JWT (tối thiểu 32 ký tự)                                                             |
| `REFRESH_SECRET`       | Chuỗi bí mật ký refresh token JWT (khác `ACCESS_SECRET`, tối thiểu 32 ký tự)                                   |
| `JWT_ALGORITHM`        | Thuật toán ký JWT (mặc định `HS256`)                                                                              |
| `CORS_ALLOWED_ORIGINS` | Danh sách origin được phép gọi API (ví dụ `http://localhost:8081,http://localhost:19006,http://localhost:5173`) |
| `AGENT_MODEL_PROVIDER` | Nhà cung cấp LLM (`openrouter`, `openai`, `anthropic`...)                                                         |
| `AGENT_MODEL`          | Tên mô hình sử dụng (ví dụ `openrouter/free`)                                                                    |
| `AGENT_API_KEY`        | API key của nhà cung cấp LLM tương ứng                                                                              |

Các biến **tùy chọn theo tính năng** (có thể bổ sung khi cần dùng):

| Nhóm tính năng             | Biến môi trường                                                                                                                         | Ghi chú                                                                                                     |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Hỏi đáp & thuyết minh RAG | `GEMINI_API_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`                                                                                      | Nhúng vector bằng `gemini-embedding-2` (768 chiều) và truy xuất từ Qdrant Cloud                      |
| Tính lộ trình trực tiếp  | `ORS_API_KEY` hoặc `GOOGLE_MAPS_API_KEY`                                                                                               | Nếu bỏ trống, hệ thống dùng ma trận thời gian dự phòng còn hạn hoặc đánh dấu chưa xác minh |
| Khôi phục mật khẩu OTP    | `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`                                        | Môi trường phát triển có thể dùng Mailpit cục bộ (`127.0.0.1:1025`)                              |
| Lưu trữ tệp media          | `STORAGE_PROVIDER`, `STORAGE_ENDPOINT_URL`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`, `STORAGE_BUCKET_NAME`, `STORAGE_REGION` | Tương thích MinIO / S3                                                                                    |

#### 3.2. Mobile (`apps/mobile/.env`)

Tạo tệp `.env` từ tệp mẫu:

```bash
cd apps/mobile
cp .env.example .env
```

Cấu hình địa chỉ Backend API:

| Biến môi trường                 | Giá trị gợi ý                                                                                                                                               |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `EXPO_PUBLIC_API_BASE_URL`        | `http://10.0.2.2:4000` (Android Emulator) · `http://127.0.0.1:4000` (iOS Simulator) · `http://<IP-LAN-may-tinh>:4000` (điện thoại thật cùng Wi-Fi) |
| `EXPO_PUBLIC_GOOGLE_MAPS_API_KEY` | Để trống để sử dụng bản đồ Leaflet thay cho Google Maps                                                                                               |
| `EXPO_PUBLIC_CARTO_MAPS_API_KEY`  | Client key công khai cho CARTO Voyager; nếu để trống dùng OpenStreetMap                                                                                   |

> **Lưu ý bảo mật:** Không đưa tệp `.env`, khóa API hoặc chuỗi kết nối cơ sở dữ liệu lên Git.

### Bước 4: Khởi động ứng dụng

#### Cách 1: Chạy đồng thời Backend và Mobile (Khuyến nghị)

Từ thư mục gốc của dự án:

```bash
./scripts/run-dev.sh
```

Lệnh này sẽ khởi chạy đồng thời máy chủ FastAPI ở cổng `4000` và Expo Bundler. Nhấn `Ctrl + C` để dừng cả hai tiến trình.

#### Cách 2: Chạy riêng lẻ từng dịch vụ

**1. Khởi động Backend API (cổng 4000):**

```bash
cd apps/backend
uv run python main.py
```

Kiểm tra máy chủ đã sẵn sàng:

- Liveness: `http://127.0.0.1:4000/api/health/liveness`
- Readiness: `http://127.0.0.1:4000/api/health/readiness`

**2. Khởi động ứng dụng Mobile:**

```bash
cd apps/mobile
bun run start
```

Sau khi Expo khởi động, nhấn `a` để mở Android Emulator, `i` để mở iOS Simulator, hoặc quét mã QR bằng **Expo Go** trên điện thoại.

`bun run start` chạy Expo CLI bằng Bun với `--go --offline`. Expo vẫn phục vụ qua LAN để quét QR trên điện thoại cùng Wi-Fi; `--offline` chỉ tắt các yêu cầu trực tuyến của CLI, tránh lời nhắc đăng nhập và lỗi mở trình duyệt trên Windows. Backend và các API ngoài vẫn dùng mạng bình thường. Không ghép `--offline` với `--lan`, `--localhost` hoặc `--tunnel` vì Expo coi chúng là các lựa chọn loại trừ nhau. Khi đổi Wi-Fi, kiểm tra lại `EXPO_PUBLIC_API_BASE_URL` theo IP LAN hiện tại của máy tính và khởi động lại Expo.

---

## 5. Cấu trúc thư mục

```text
.
├── apps/
│   ├── backend/        # Máy chủ FastAPI, luồng AI LangGraph, database migrations và test
│   ├── mobile/         # Ứng dụng di động React Native (Expo) và client API sinh từ OpenAPI
│   └── dashboard/      # Trang web quản trị và theo dõi đánh giá chất lượng AI
├── data/
│   ├── destinations/   # Dữ liệu điểm đến (Đà Lạt, Nha Trang): địa điểm, vùng hạn chế, kho tri thức
│   └── sources/        # Danh mục nguồn dữ liệu và giấy phép sử dụng
├── docs/               # Tài liệu thiết kế chi tiết (xem bắt đầu tại docs/CONTENT.md)
├── evals/              # Bộ dữ liệu kiểm thử và kết quả đánh giá năng lực AI
├── scripts/            # Script hỗ trợ chạy dev, CI, quét bảo mật và chạy eval
└── skills/             # Đặc tả kỹ năng khai báo cho tác tử lập và điều chỉnh lịch trình
```
