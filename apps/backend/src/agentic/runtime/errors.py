# Chuẩn hóa lỗi model/provider thành mã lỗi an toàn và xác định lỗi nào được phép retry.
import httpx
from pydantic import ValidationError

from src.agentic.tools.shared.contract import ToolError

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
AUTH_STATUS_CODES = frozenset({401, 403})
CONNECTION_MARKERS = ("connection", "noresponse", "network")
INVALID_OUTPUT_MARKERS = ("outputparser", "validation", "schema")


def _status_code(error: Exception) -> int | None:
    status = getattr(error, "status_code", None)
    if isinstance(status, int) and not isinstance(status, bool):
        return status
    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    return status if isinstance(status, int) and not isinstance(status, bool) else None


def map_model_error(error: Exception) -> ToolError:
    """Map provider SDK errors (OpenAI, Anthropic, OpenRouter, httpx) without leaking messages."""
    if isinstance(error, ToolError):
        return error

    error_name = type(error).__name__.lower()
    if isinstance(error, (TimeoutError, httpx.TimeoutException)) or "timeout" in error_name:
        return ToolError("timeout", "model", retryable=True)

    status = _status_code(error)
    if status is not None:
        if status == 408:
            return ToolError("timeout", "model", retryable=True)
        if status in RETRYABLE_STATUS_CODES or status >= 500:
            return ToolError("unavailable", "model", retryable=True)
        if status in AUTH_STATUS_CODES:
            return ToolError("permission_denied", "model", retryable=False)
        return ToolError("unavailable", "model", retryable=False)

    if isinstance(error, ValidationError) or any(
        marker in error_name for marker in INVALID_OUTPUT_MARKERS
    ):
        return ToolError("invalid_data", "model", retryable=False)

    if isinstance(error, (ConnectionError, httpx.TransportError)) or any(
        marker in error_name for marker in CONNECTION_MARKERS
    ):
        return ToolError("unavailable", "model", retryable=True)

    return ToolError("unavailable", "model", retryable=False)


## Kết quả: chỉ timeout, lỗi kết nối, 429 và 5xx là retryable; sai key/quyền và lỗi khác không retry.
