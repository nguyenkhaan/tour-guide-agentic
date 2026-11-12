# Tour Guide Mobile (`apps/mobile`)

Ứng dụng di động **Expo + React Native + TypeScript** kết nối tới Backend FastAPI của dự án Tour Guide Agent.

---

## 1. Chuẩn bị trước khi chạy

### Bước 1.1: Đảm bảo Backend đã sẵn sàng (Cổng `4000`)
Trước khi chạy Mobile, mở một cửa sổ Terminal tại `apps/backend/`:
1. Tạo file `apps/backend/.env` từ `.env.example` (nếu chưa có).
2. Đảm bảo `ACCESS_SECRET` và `REFRESH_SECRET` trong `apps/backend/.env` khác nhau và mỗi biến có độ dài **tối thiểu 32 ký tự** và có biến `SUPPORTED_PROVIDERS=openrouter,openai,anthropic`.
3. Khởi động Backend:
   ```powershell
   cd apps/backend
   uv sync --locked
   uv run python main.py
   ```
   *(Server sẽ lắng nghe tại `http://0.0.0.0:4000`, xem tài liệu Swagger UI tại `http://127.0.0.1:4000/docs`).*

### Bước 1.2: Cài đặt thư viện cho Mobile
> **Quy định:** Dự án chỉ sử dụng **`bun`** (không dùng `npm` hay `yarn`).

Mở một cửa sổ Terminal thứ hai tại `apps/mobile/`:
```powershell
cd apps/mobile
bun install --frozen-lockfile
cp .env.example .env
```

> **Bảo mật:** Ứng dụng chỉ giữ bearer token trong bộ nhớ tạm (in-memory), tuyệt đối không lưu token hay secret của backend vào `.env` hoặc bộ nhớ bền vững.

---

## 2. Hướng dẫn 3 cách chạy ứng dụng Mobile

> **Lưu ý quan trọng:** Mỗi khi chỉnh sửa giá trị `EXPO_PUBLIC_API_BASE_URL` trong file `apps/mobile/.env`, bạn cần tắt Expo (`Ctrl + C`) và chạy lại với cờ **`-c`** (`bun run start -c`) để xóa cache và nạp biến môi trường mới.

### Cách 1: Chạy bằng Máy ảo Android (Android Studio Emulator)

1. **Cấu hình `apps/mobile/.env`:**
   ```env
   EXPO_PUBLIC_API_BASE_URL=http://10.0.2.2:4000
   ```
   *(Địa chỉ `10.0.2.2` là cổng nội bộ cố định giúp Android Emulator gọi thẳng vào `127.0.0.1` của máy tính host. Nếu bạn đang để IP LAN của máy tính trong `.env` thì máy ảo cũng vẫn chạy được bình thường).*

2. **Bật máy ảo trên Android Studio:**
   - Mở **Android Studio** -> mở **Device Manager** (biểu tượng hình chiếc điện thoại ở thanh công cụ bên phải, hoặc vào menu **More Actions** -> **Virtual Device Manager**).
   - Nhấn nút **Play (`▶`)** cạnh máy ảo (ví dụ *Medium Phone* hoặc *Pixel*) và đợi máy ảo khởi động lên màn hình chính.

3. **Khởi chạy từ Terminal `apps/mobile`:**
   ```powershell
   bun run start -c
   ```
   Khi mã QR hiện ra, nhấn phím **`a`** (`open Android`) trên cửa sổ Terminal. Expo sẽ tự động cài đặt Expo Go vào máy ảo và mở ứng dụng.

---

### Cách 2: Chạy trên Điện thoại thật qua Wi-Fi (Quét mã QR bằng Expo Go)

1. Cài ứng dụng **Expo Go** trên điện thoại (từ Google Play hoặc App Store) và kết nối điện thoại vào **cùng mạng Wi-Fi** với máy tính.
2. Tại thư mục `apps/mobile`, chạy:
   ```powershell
   bun run start
   ```
3. Nhìn dòng địa chỉ ngay bên dưới mã QR trên Terminal để lấy **IP LAN của máy tính**, ví dụ:
   `Metro waiting on exp://192.168.100.107:8081` -> IP LAN là `192.168.100.107`.
4. Mở file `apps/mobile/.env` và điền IP LAN đó kèm cổng `4000` của Backend:
   ```env
   EXPO_PUBLIC_API_BASE_URL=http://192.168.100.107:4000
   ```
5. Khởi động lại Expo kèm xóa cache để nhận `.env` mới:
   ```powershell
   bun run start -c
   ```
6. Mở ứng dụng **Expo Go** trên điện thoại (hoặc ứng dụng Camera trên iOS) và **quét mã QR** trên Terminal.
   *(Nếu Windows Defender Firewall hiện thông báo hỏi quyền mạng cho Python/Bun, hãy tích chọn cả **Private** và **Public networks** rồi nhấn **Allow access**).*

---

### Cách 3: Chạy trên Điện thoại Android thật qua cáp USB (Không phụ thuộc Wi-Fi)

Cách này rất hữu ích khi Wi-Fi công cộng (trường học, quán cà phê) chặn kết nối giữa các thiết bị trong mạng LAN:

1. Trên điện thoại Android, bật **Tùy chọn nhà phát triển (Developer Options)** -> bật **Gỡ lỗi USB (USB Debugging)**, sau đó cắm cáp USB nối điện thoại với máy tính (chọn *Allow USB Debugging* trên điện thoại nếu được hỏi).
2. Trong file `apps/mobile/.env`, đặt:
   ```env
   EXPO_PUBLIC_API_BASE_URL=http://127.0.0.1:4000
   ```
3. Mở Terminal và chạy lệnh nối cổng qua cáp USB (`adb` nằm trong `Android\Sdk\platform-tools`):
   ```powershell
   adb reverse tcp:4000 tcp:4000
   ```
4. Chạy `bun run start -c` rồi nhấn phím **`a`** (hoặc quét mã QR bằng Expo Go). Khi đó mọi request gọi tới `127.0.0.1:4000` trên điện thoại sẽ đi thẳng qua dây cáp USB vào cổng `4000` của máy tính.

---

## 3. Kiểm tra khi kết nối thành công

Khi ứng dụng mở lên lần đầu tại màn hình `StatusScreen`:
- Nếu hiện **"Cần đăng nhập (Authentication required)"** (màu vàng) hoặc **"Dịch vụ đã sẵn sàng"** (màu xanh): **Ứng dụng Mobile đã kết nối thành công tới Backend FastAPI!**
- Nếu hiện **"Dịch vụ tạm thời không khả dụng | Không thể kết nối máy chủ"** (màu đỏ): Kiểm tra lại xem Backend đã chạy ở cổng `4000` chưa và địa chỉ IP trong `apps/mobile/.env` đã khớp với phương thức đang dùng (Cách 1, 2 hay 3) chưa.

---

## 4. Đồng bộ OpenAPI Contract & Kiểm thử

Chạy tại thư mục `apps/mobile`:

```powershell
# Tự động xuất openapi.json từ FastAPI và sinh TypeScript types vào src/api/generated/schema.ts
bun run api:generate

# Kiểm tra xem schema.ts có bị lệch với Backend không (dùng trong CI)
bun run api:check-generated

# Kiểm tra ESLint và TypeScript
bun run lint
bun run typecheck

# Chạy Unit Test giao diện (Jest)
bun run test

# Chạy Integration Test (tự động bật FastAPI local và test kết nối thật)
bun run test:integration
```
