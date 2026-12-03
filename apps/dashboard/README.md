# Tour Guide Agent — Eval Dashboard

Dashboard React và API proxy được triển khai trong một Cloudflare Worker. Worker chuyển các yêu cầu `/api/*` tới FastAPI; backend thực thi eval và trả về tiến độ, kết quả cho giao diện.

## Chuẩn bị

- Cài Bun và chạy FastAPI riêng theo hướng dẫn của dự án. Backend cần truy cập được các thư mục `evals/`, `scripts/eval_harness/`, `data/` và `skills/` tại vị trí hiện tại trong repository.
- Chạy các lệnh dưới đây từ thư mục `apps/dashboard/`.

```bash
bun install --frozen-lockfile
cp .env.example .env
```

Mở `.env` và đặt `BACKEND_URL` thành origin của FastAPI, gồm giao thức, tên host và cổng nếu cần; không thêm đường dẫn. Với `wrangler dev`, địa chỉ backend phải truy cập được từ máy đang chạy Worker. Để chạy Vite riêng, đặt thêm `VITE_API_PROXY_TARGET` nếu backend không dùng địa chỉ mặc định của Vite.

## Chạy trên máy

```bash
bun run worker:dev
```

Lệnh build giao diện rồi chạy Worker bằng Wrangler. Mở địa chỉ Wrangler hiển thị trong terminal. Chạy backend trước để tải danh mục và thực thi eval. Muốn phát triển giao diện bằng Vite với tự động cập nhật, dùng `bun run dev`.

```bash
bun run test       # kiểm tra Worker proxy
bun run build      # kiểm tra TypeScript và build giao diện
```

## Deploy lên Cloudflare

Thiết lập `BACKEND_URL` trong cấu hình Worker trên Cloudflare, trỏ tới backend đã host và có thể truy cập từ Cloudflare. Sau đó đăng nhập Wrangler và chạy:

```bash
bunx wrangler login
bun run worker:deploy
```

`.env` chỉ được Wrangler đọc khi chạy local, không tự tải lên khi deploy. Nếu muốn tải các biến trong `.env` dưới dạng secrets cùng bản deploy, chạy `bun run build` rồi `bunx wrangler deploy --secrets-file .env`. Không đưa secrets vào biến Vite hay mã frontend. Cấu hình Cloudflare Access cho hostname của dashboard trên Cloudflare.

## Giới hạn hiện tại

Lịch sử và tiến độ eval được lưu trong PostgreSQL qua backend. Job đang chạy bị gián đoạn nếu backend restart và không tự chạy lại; bản ghi có thể vẫn hiện trạng thái đang chạy. Các báo cáo cũ chưa được nhập vào database. Giao diện hiện theo dõi các lần chạy eval; chưa có màn hình xem toàn bộ trace của agent production.
