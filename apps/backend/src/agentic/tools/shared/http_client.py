# Gọi HTTP tới endpoint provider trong allowlist với timeout và tối đa một lần retry.
import asyncio
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from src.agentic.tools.shared.contract import ToolError

ALLOWED_ENDPOINTS = frozenset(
    {
        ("GET", "api.open-meteo.com", "/v1/forecast"),
        ("POST", "api.heigit.org", "/openrouteservice/v2/directions/foot-walking"),
        ("POST", "api.heigit.org", "/openrouteservice/v2/directions/driving-car"),
        ("POST", "api.heigit.org", "/openrouteservice/v2/matrix/foot-walking"),
        ("POST", "api.heigit.org", "/openrouteservice/v2/matrix/driving-car"),
        ("POST", "routes.googleapis.com", "/directions/v2:computeRoutes"),
    }
)


class ProviderHttpClient:
    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep=asyncio.sleep,
    ) -> None:
        self._transport = transport
        self._sleep = sleep

    async def request(
        self,
        method: str,
        url: str,
        *,
        source: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        parsed = urlsplit(url)

        if (
            parsed.scheme != "https"
            or parsed.port not in (None, 443)
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or (method.upper(), parsed.hostname, parsed.path) not in ALLOWED_ENDPOINTS
        ):
            raise ToolError("permission_denied", source)

        async with httpx.AsyncClient(
            transport=self._transport,
            timeout=10,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            for attempt in range(2):
                try:
                    response = await client.request(
                        method,
                        url,
                        timeout=10,
                        **kwargs,
                    )
                except httpx.TimeoutException:
                    if attempt == 0:
                        continue

                    raise ToolError(
                        "timeout",
                        source,
                        retryable=True,
                    ) from None
                except httpx.RequestError:
                    if attempt == 0:
                        continue

                    raise ToolError(
                        "unavailable",
                        source,
                        retryable=True,
                    ) from None

                transient = response.status_code == 429 or response.status_code in {
                    500,
                    502,
                    503,
                    504,
                }

                if transient and attempt == 0:
                    delay = self._retry_delay(response.headers.get("Retry-After"))

                    if delay > 10:
                        raise ToolError(
                            "unavailable",
                            source,
                            retryable=True,
                        )

                    await self._sleep(delay)
                    continue

                if response.status_code != 200:
                    raise ToolError(
                        "unavailable",
                        source,
                        retryable=transient,
                    )

                try:
                    payload = response.json()

                    if not isinstance(payload, dict):
                        raise ValueError("Invalid provider response")

                    return payload
                except ValueError:
                    raise ToolError(
                        "invalid_data",
                        source,
                    ) from None

        raise ToolError(
            "unavailable",
            source,
            retryable=True,
        )

    @staticmethod
    def _retry_delay(value: str | None) -> float:
        if value is None:
            return 0.0

        try:
            return max(0.0, float(value))
        except ValueError:
            try:
                return max(
                    0.0,
                    (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds(),
                )
            except (
                ValueError,
                TypeError,
                OverflowError,
            ):
                return 0.0


## Kết quả: trả về JSON object của provider hoặc ToolError an toàn, không trả raw response.
