# Qdrant Cloud Client & Recreate Procedure Design Document (PS1.1.4 / D-05)

**Date:** 2026-11-06  
**Status:** Pending Approval  
**Owner:** Backend / Data Foundation (PS1.1.4, chuẩn bị cho P2.2 UC-03)  
**Related Specs & Decisions:** `docs/product/decisions.md` (D-03, D-05, D-12), `docs/design/rag.md`, `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md` (PS1.1.4), `docs/plans/P2.MoRongNangLuc/02-rag-va-uc03.md`.

---

## 1. Intent and Why

Quyết định **D-05** xác định **Qdrant Cloud Free** là vector store cho UC-03 (Thuyết minh song ngữ có trích dẫn) kết hợp cùng Gemini Embedding 2 (768 chiều). FastAPI (`apps/backend`) là dịch vụ duy nhất được phép kết nối trực tiếp với Qdrant Cloud qua HTTPS bằng API Key.

Vì cluster Qdrant Cloud Free có giới hạn tài nguyên và có thể bị tạm dừng (suspend) sau 1 tuần hoặc bị xóa hoàn toàn sau 4 tuần không hoạt động, Qdrant được xem là **index có thể dựng lại**, còn corpus và manifest trong repo mới là nguồn gốc. 

Bước **PS1.1.4** yêu cầu:
1. Cài đặt thư viện chính thức `qdrant-client`.
2. Lưu và nạp `QDRANT_URL` và `QDRANT_API_KEY` trong backend configuration/secret store.
3. Cung cấp cơ chế kiểm tra kết nối an toàn (FastAPI → Qdrant) không làm lộ secret.
4. Ghi quy trình chuẩn hóa để tạo lại (recreate) cluster và collection khi cluster bị xóa/tạm dừng.

---

## 2. Goals, Non-goals, and Anti-goals

### Goals
- Cài đặt thư viện chính thức `qdrant-client` trong `apps/backend/pyproject.toml` và cập nhật `uv.lock`.
- Bổ sung `qdrant_url` và `qdrant_api_key` vào `Settings` (`src/configs/setting.py`) và template `.env` của backend.
- Tạo module tiện ích `src/tools/qdrant.py` cung cấp client factory và hàm `check_qdrant_connection()` để kiểm tra kết nối an toàn, trả về trạng thái kết nối và danh sách collections mà không để lộ secret.
- Tạo script CLI `apps/backend/scripts/check_qdrant.py` để kiểm tra kết nối nhanh từ terminal.
- Viết tài liệu quy trình recreate cluster chi tiết vào `apps/backend/README.md`.
- Viết Unit Test độc lập (`apps/backend/tests/test_qdrant.py`) đạt độ phủ 100% cho cấu hình, client factory, các trường hợp lỗi kết nối / thiếu cấu hình / sai xác thực mà không gọi ra network ngoài.
- Cập nhật checklist trong `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`.

### Non-goals
- Không ingest tài liệu corpus thật hay embed vector ở giai đoạn này (thuộc phạm vi PS2.2.1 và PS2.2.2).
- Không tạo collection production khi chưa chốt corpus manifest ở P2.2.

### Anti-goals
- Tuyệt đối không commit API key hoặc URL chứa thông tin nhạy cảm vào Git hay log.
- Không để việc thiếu cấu hình Qdrant hoặc lỗi tạm thời từ Qdrant làm crash ứng dụng FastAPI khi khởi động.
- Không để lộ secret trong exception payload hoặc response.

---

## 3. Constraints
- **Python 3.12** với `uv` package manager (D-02, D-16).
- Kết nối tới Qdrant Cloud thông qua HTTPS với API key header (D-05).
- Phải duy trì toàn bộ test hiện có chạy thành công (`uv run python -m unittest discover -s tests -v`).

---

## 4. Approaches Considered

1. **Phương án 1: Dùng HTTP client (`httpx`) sẵn có trong FastAPI.**
   - *Ưu điểm:* Không thêm dependency ngoài.
   - *Đánh đổi:* Ở phase P2.2 khi thực hiện upsert vectors, payload indexing, batch retrieval và filtered search, vẫn sẽ cần viết nhiều boilerplate code hoặc cuối cùng vẫn cần `qdrant-client`.

2. **Phương án 2 (Đã chọn): Cài đặt thư viện chính thức `qdrant-client`.**
   - *Ưu điểm:* Chuẩn bị sẵn SDK chuẩn cho toàn bộ pipeline Ingestion & Retrieval ở P2.2 (hỗ trợ cả Async và Sync client, typed models, query filters, payload indexing).
   - *Đánh đổi:* Tăng dependency trong `pyproject.toml` và cập nhật `uv.lock`.

---

## 5. Detailed Design & Interface

### 5.1. Configuration Layer (`apps/backend/src/configs/setting.py`)
Mở rộng `Settings`:
```python
@dataclass(frozen=True)
class Settings:
    jwt_secret: str | None
    jwt_algorithm: str
    cors_allowed_origins: tuple[str, ...]
    database_url: str | None
    qdrant_url: str | None
    qdrant_api_key: str | None
```
Trong `get_settings()`:
- Đọc `QDRANT_URL` và `QDRANT_API_KEY` từ biến môi trường.

### 5.2. Qdrant Client Factory & Connection Check (`apps/backend/src/tools/qdrant.py`)
- `get_qdrant_client(settings: Settings | None = None) -> QdrantClient`:
  - Khởi tạo client với `url` và `api_key`.
  - Nếu thiếu URL, raise `ValueError("QDRANT_URL is not configured")`.
- `check_qdrant_connection(client: QdrantClient | None = None) -> tuple[bool, str]`:
  - Gọi `client.get_collections()` với timeout ngắn (5s).
  - Trả về `(True, f"Connected successfully. Collections count: {len(collections.collections)}")` khi thành công.
  - Bắt các lỗi `ResponseHandlingException`, `UnexpectedResponse`, `Exception` và trả về `(False, "Error message mà không chứa API key")`.

### 5.3. CLI Verification Script (`apps/backend/scripts/check_qdrant.py`)
Script chạy từ root repo hoặc backend directory:
```sh
uv run python scripts/check_qdrant.py
```
- Đọc settings từ môi trường.
- Gọi `check_qdrant_connection()`.
- Log trạng thái an toàn:
  - Thành công: exit code 0.
  - Thất bại: log lỗi rõ ràng (redacted) và exit code 1.

### 5.4. Quy trình Recreate Cluster (`apps/backend/README.md`)
Bổ sung mục `## Vector Store (Qdrant Cloud)` với 5 bước chuẩn hóa:
1. Tạo cluster mới trên Qdrant Cloud (Free tier) và tạo API key.
2. Lưu `QDRANT_URL` và `QDRANT_API_KEY` vào file `.env` (local) và Secret Store (CI/Cloud).
3. Kiểm tra kết nối bằng lệnh `uv run python scripts/check_qdrant.py`.
4. Quy chuẩn cấu hình collection: `vectors_config=VectorParams(size=768, distance=Distance.COSINE)` tương thích với `gemini-embedding-2`.
5. Tạo payload index bắt buộc cho: `destination_id` (keyword), `poi_id` (keyword), `lang` (keyword), `doc_id` (keyword).
6. Khôi phục dữ liệu: chạy script re-ingest từ `data/destinations/<destination_id>/...` (khi hoàn thiện ở P2.2).

### 5.5. Unit Test Suite (`apps/backend/tests/test_qdrant.py`)
Bao phủ các ca kiểm thử:
1. `test_settings_loads_qdrant_config`: Kiểm tra `get_settings()` nạp đúng `qdrant_url` và `qdrant_api_key`.
2. `test_get_qdrant_client_raises_when_unconfigured`: Kiểm tra báo lỗi khi thiếu `QDRANT_URL`.
3. `test_check_qdrant_connection_success`: Mock client trả về danh sách collection, verify trả về `True`.
4. `test_check_qdrant_connection_failure`: Mock client ném exception kết nối, verify trả về `False` và thông báo lỗi an toàn.
5. `test_check_qdrant_connection_does_not_leak_key`: Đảm bảo dù URL hay exception có chứa API key, output trả về cũng đã được che hoặc không in key.
6. `test_cli_check_script`: Kiểm tra script CLI chạy thành công (exit 0) và thất bại (exit 1) khi mock client.

---

## 6. What's Left for Future Phases (Handoff)
- **Phase 2.2 (Data/RAG Owner: Nhân - UC-03):** Viết script ingestion đọc corpus, gọi Gemini Embedding 2 (768 dims) và batch upsert vectors vào Qdrant Cloud kèm payload index.
