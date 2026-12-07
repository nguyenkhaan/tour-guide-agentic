# Tạo Qdrant client từ cấu hình backend và kiểm tra kết nối, che secret trong thông báo lỗi.
import re

from qdrant_client import QdrantClient

from src.core.setting import Settings, get_settings


def get_qdrant_client(settings: Settings | None = None) -> QdrantClient:
    cfg = settings or get_settings()
    if not cfg.qdrant_url:
        raise ValueError("QDRANT_URL is not configured")
    return QdrantClient(url=cfg.qdrant_url, api_key=cfg.qdrant_api_key, timeout=5)


def _redact_message(msg: str, secret: str | None = None) -> str:
    # Redact standard URL userinfo (http://user:password@host or http://token@host)
    cleaned = re.sub(r"://([^/@]+)@", "://[REDACTED]@", msg)
    # Redact API keys / tokens in query parameters
    cleaned = re.sub(
        r"(?i)(api[_-]?key|token|secret)=([^& \t\r\n]+)",
        r"\1=[REDACTED]",
        cleaned,
    )
    # Redact API keys / auth tokens in headers (including 'Bearer <token>')
    cleaned = re.sub(
        r"(?i)(api-key|authorization):\s*['\"]?(?:Bearer\s+)?([^'\",\s]+)['\"]?",
        r"\1: [REDACTED]",
        cleaned,
    )
    # Redact known secret value directly if provided
    if secret:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def check_qdrant_connection(
    client: QdrantClient | None = None, settings: Settings | None = None
) -> tuple[bool, str]:
    cfg = settings or get_settings()
    if client is None:
        try:
            client = get_qdrant_client(cfg)
        except ValueError as exc:
            return False, f"Qdrant configuration error: {exc}"

    try:
        collections = client.get_collections()
        count = len(getattr(collections, "collections", []))
        return True, f"Connected successfully. Collections count: {count}"
    except Exception as exc:
        safe_msg = _redact_message(str(exc), cfg.qdrant_api_key)
        return False, f"Qdrant connection failed: {safe_msg}"


## Kết quả: trả QdrantClient hoặc trạng thái kết nối đã che secret cho health check; RAG tool trong agentic/ sẽ import từ đây.
