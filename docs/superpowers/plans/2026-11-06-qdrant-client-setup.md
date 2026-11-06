# Qdrant Client Setup & Recreate Procedure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cài đặt `qdrant-client`, nạp cấu hình Qdrant URL/Key an toàn, tạo module kết nối và kiểm tra health check, tạo CLI check script, viết tài liệu quy trình recreate cluster trong README.md và cập nhật checklist PS1.1.4.

**Architecture:** Mở rộng `Settings` với `qdrant_url` và `qdrant_api_key`. Cung cấp client factory và hàm `check_qdrant_connection()` trong `src/tools/qdrant.py` sử dụng thư viện chính thức `qdrant-client` với cơ chế bắt lỗi an toàn (không lộ secret). Bổ sung CLI script `scripts/check_qdrant.py` và quy trình vận hành recreate cluster trong `apps/backend/README.md`.

**Tech Stack:** Python 3.12, FastAPI, `qdrant-client`, `uv`, `unittest`.

**Spec:** [docs/superpowers/specs/2026-11-06-qdrant-client-setup-design.md](file:///home/phamhoangthai/Documents/project/agentic-nhom-41/docs/superpowers/specs/2026-11-06-qdrant-client-setup-design.md)

## Global Constraints

- Python 3.12 với package manager `uv` (`apps/backend/`).
- Qdrant Cloud Free cluster với kết nối HTTPS và API key header (D-05).
- Tuyệt đối không commit API key hoặc URL chứa thông tin nhạy cảm vào Git hay log.
- Không để lỗi kết nối Qdrant làm crash server FastAPI khi khởi động.
- Mọi unit test phải cô lập, không gọi network thật ra ngoài.
- Toàn bộ test suite phải pass: `cd apps/backend && uv run python -m unittest discover -s tests -v`.

## Review Focus

- Trường hợp thiếu `QDRANT_URL`: `get_qdrant_client()` phải raise `ValueError` có thông điệp rõ ràng, không crash ngầm.
- Trường hợp exception chứa API key (ví dụ trong URL hoặc headers của traceback): `check_qdrant_connection()` phải che hoặc chỉ trả thông báo lỗi chuẩn, không làm lộ secret.
- Trường hợp timeout hoặc mạng không thể kết nối tới Qdrant: trả về `(False, ...)` an toàn kèm thông tin lỗi ngắn gọn.
- CLI script `check_qdrant.py`: trả mã thoát (exit code) 0 khi kết nối thành công, 1 khi thất bại.
- Toàn bộ checklist PS1.1.4 liên quan tới Qdrant phải được cập nhật nhất quán.

---

### Task 1: Add `qdrant-client` dependency and configure `Settings` & `.env`

**Files:**
- Modify: `apps/backend/pyproject.toml`
- Modify: `apps/backend/uv.lock`
- Modify: `apps/backend/src/configs/setting.py`
- Modify: `apps/backend/.env`
- Test: `apps/backend/tests/test_qdrant.py`

**Interfaces:**
- Produces: `Settings.qdrant_url: str | None`, `Settings.qdrant_api_key: str | None` từ `get_settings()`

- [ ] **Step 1: Write the failing test for Settings Qdrant configuration**

```python
# apps/backend/tests/test_qdrant.py
import os
import unittest
from src.configs.setting import get_settings


class QdrantSettingsTestCase(unittest.TestCase):
    def test_settings_loads_qdrant_config(self) -> None:
        os.environ["QDRANT_URL"] = "https://example-qdrant.cloud:6333"
        os.environ["QDRANT_API_KEY"] = "test-api-key-12345"
        try:
            settings = get_settings()
            self.assertEqual(settings.qdrant_url, "https://example-qdrant.cloud:6333")
            self.assertEqual(settings.qdrant_api_key, "test-api-key-12345")
        finally:
            os.environ.pop("QDRANT_URL", None)
            os.environ.pop("QDRANT_API_KEY", None)

    def test_settings_defaults_qdrant_config_to_none(self) -> None:
        os.environ.pop("QDRANT_URL", None)
        os.environ.pop("QDRANT_API_KEY", None)
        settings = get_settings()
        self.assertIsNone(settings.qdrant_url)
        self.assertIsNone(settings.qdrant_api_key)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: FAIL (`AttributeError: 'Settings' object has no attribute 'qdrant_url'`)

- [ ] **Step 3: Add `qdrant-client` to `pyproject.toml` and update `setting.py` & `.env`**

Run: `cd apps/backend && uv add qdrant-client`  
Update `apps/backend/src/configs/setting.py`:
- Add `qdrant_url: str | None` and `qdrant_api_key: str | None` to dataclass `Settings`.
- In `get_settings()`: read `getenv("QDRANT_URL")` and `getenv("QDRANT_API_KEY")`.
Ensure `apps/backend/.env` has `QDRANT_URL=` and `QDRANT_API_KEY=` template keys.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: PASS

---

### Task 2: Implement Qdrant Client Factory and Safe Connection Check

**Files:**
- Create: `apps/backend/src/tools/qdrant.py`
- Modify: `apps/backend/tests/test_qdrant.py`

**Interfaces:**
- Consumes: `Settings` từ `src.configs.setting`
- Produces:
  - `get_qdrant_client(settings: Settings | None = None) -> QdrantClient`
  - `check_qdrant_connection(client: QdrantClient | None = None, settings: Settings | None = None) -> tuple[bool, str]`

- [ ] **Step 1: Write failing tests for client factory and connection check**

Add to `apps/backend/tests/test_qdrant.py`:
```python
from unittest.mock import MagicMock, patch
from src.configs.setting import Settings
from src.tools.qdrant import get_qdrant_client, check_qdrant_connection

class QdrantClientTestCase(unittest.TestCase):
    def test_get_qdrant_client_raises_when_unconfigured(self) -> None:
        settings = Settings(
            jwt_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            qdrant_url=None,
            qdrant_api_key=None,
        )
        with self.assertRaises(ValueError) as ctx:
            get_qdrant_client(settings)
        self.assertIn("QDRANT_URL is not configured", str(ctx.exception))

    def test_check_qdrant_connection_success(self) -> None:
        mock_client = MagicMock()
        mock_collections = MagicMock()
        mock_collections.collections = [MagicMock(name="da-lat-v1")]
        mock_client.get_collections.return_value = mock_collections

        ok, msg = check_qdrant_connection(client=mock_client)
        self.assertTrue(ok)
        self.assertIn("Connected successfully", msg)
        self.assertIn("1", msg)

    def test_check_qdrant_connection_failure_redacts_secret(self) -> None:
        mock_client = MagicMock()
        # Simulate exception that might contain secret
        mock_client.get_collections.side_effect = Exception("Connection refused to https://secret-key:cluster.qdrant.tech")

        ok, msg = check_qdrant_connection(client=mock_client)
        self.assertFalse(ok)
        self.assertNotIn("secret-key", msg)
        self.assertIn("Qdrant connection failed", msg)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'src.tools.qdrant'`)

- [ ] **Step 3: Implement `src/tools/qdrant.py`**

Implement `get_qdrant_client` and `check_qdrant_connection`:
- `get_qdrant_client(settings=None)`: checks `settings.qdrant_url`, creates `QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=5.0)`.
- `check_qdrant_connection(client=None, settings=None)`: invokes `client.get_collections()`, catches exceptions, redacts URL/secrets, returns `(bool, message)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: PASS

---

### Task 3: Implement CLI Verification Script

**Files:**
- Create: `apps/backend/scripts/check_qdrant.py`
- Modify: `apps/backend/tests/test_qdrant.py`

**Interfaces:**
- Consumes: `check_qdrant_connection` từ `src.tools.qdrant`
- Produces: CLI execution with exit code 0 on success, 1 on error

- [ ] **Step 1: Write failing test for CLI script**

Add to `apps/backend/tests/test_qdrant.py`:
```python
from scripts.check_qdrant import main as check_qdrant_main

class QdrantCliTestCase(unittest.TestCase):
    @patch("scripts.check_qdrant.check_qdrant_connection")
    def test_cli_success_returns_zero(self, mock_check: MagicMock) -> None:
        mock_check.return_value = (True, "Connected successfully. Collections: 0")
        exit_code = check_qdrant_main()
        self.assertEqual(exit_code, 0)

    @patch("scripts.check_qdrant.check_qdrant_connection")
    def test_cli_failure_returns_one(self, mock_check: MagicMock) -> None:
        mock_check.return_value = (False, "Qdrant connection failed: timeout")
        exit_code = check_qdrant_main()
        self.assertEqual(exit_code, 1)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'scripts.check_qdrant'`)

- [ ] **Step 3: Implement `apps/backend/scripts/check_qdrant.py`**

- Set up logger and safe formatting.
- Call `check_qdrant_connection()`.
- Log info on success and return 0; log error on failure and return 1.
- Support `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd apps/backend && uv run python -m unittest tests/test_qdrant.py -v`  
Expected: PASS

---

### Task 4: Documentation (README.md) & Checklist Update

**Files:**
- Modify: `apps/backend/README.md`
- Modify: `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`

- [ ] **Step 1: Add Qdrant Cloud section and Recreate Procedure to `apps/backend/README.md`**

Add section:
- How to get `QDRANT_URL` and `QDRANT_API_KEY`.
- Step-by-step recreate runbook:
  1. Create new cluster on Qdrant Cloud Free.
  2. Obtain URL & API key, update `.env` and secret store.
  3. Verify connection via `uv run python scripts/check_qdrant.py`.
  4. Collection specifications: 768 dimensions (`Distance.COSINE`) for `gemini-embedding-2`.
  5. Required payload index fields: `destination_id`, `poi_id`, `lang`, `doc_id`.
  6. Re-ingest procedure from `data/destinations/<destination_id>/...` (P2.2).

- [ ] **Step 2: Update checklist in `docs/plans/P1.Boostrap/01-khoi-tao-nen-tang.md`**

Mark task as completed:
`- [X] Tạo Qdrant Cloud dev cluster; lưu URL/key trong backend secret store và ghi quy trình recreate cluster.`

- [ ] **Step 3: Run entire test suite to verify no regressions**

Run: `cd apps/backend && uv run python -m unittest discover -s tests -v`  
Expected: All tests PASS.
