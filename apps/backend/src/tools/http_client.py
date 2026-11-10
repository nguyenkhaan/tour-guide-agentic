import asyncio
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

from src.tools.contracts import ToolError

ALLOWED_ENDPOINTS = frozenset(
    {
        ("api.open-meteo.com", "/v1/forecast"),
        (
            "generativelanguage.googleapis.com",
            "/v1beta/models/gemini-3.1-flash-lite:generateContent",
        ),
    }
)


class ProviderHttpClient:
    def __init__(
        self, transport: httpx.AsyncBaseTransport | None = None, sleep=asyncio.sleep
    ) -> None:
        self._transport = transport
        self._sleep = sleep

    async def request(self, method: str, url: str, *, source: str, **kwargs) -> dict:
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.port not in (None, 443)
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (parsed.hostname, parsed.path) not in ALLOWED_ENDPOINTS
        ):
            raise ToolError("permission_denied", source)
        async with httpx.AsyncClient(
            transport=self._transport, timeout=10, follow_redirects=False, trust_env=False
        ) as client:
            for attempt in range(2):
                try:
                    response = await client.request(method, url, timeout=10, **kwargs)
                except httpx.TimeoutException:
                    if attempt == 0:
                        continue
                    raise ToolError("timeout", source, True) from None
                except httpx.RequestError:
                    if attempt == 0:
                        continue
                    raise ToolError("unavailable", source, True) from None
                transient = response.status_code == 429 or response.status_code in {
                    500,
                    502,
                    503,
                    504,
                }
                if transient and attempt == 0:
                    delay = self._retry_delay(response.headers.get("Retry-After"))
                    if delay > 10:
                        raise ToolError("unavailable", source, True)
                    await self._sleep(delay)
                    continue
                if response.status_code != 200:
                    raise ToolError("unavailable", source, transient)
                try:
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError("Invalid provider response")
                    return payload
                except ValueError:
                    raise ToolError("invalid_data", source) from None
        raise ToolError("unavailable", source, True)

    @staticmethod
    def _retry_delay(value: str | None) -> float:
        if value is None:
            return 0.0
        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                return max(0.0, (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                return 0.0
