# Chạy một tác vụ dài (planner) và huỷ ngay khi client ngắt kết nối, ví dụ người dùng bấm "Hủy".
import asyncio
from collections.abc import Coroutine
from contextlib import suppress
from typing import Any, Protocol, TypeVar

T = TypeVar("T")
DISCONNECT_POLL_SECONDS = 0.5
CLIENT_CLOSED_REQUEST = 499


class DisconnectAware(Protocol):
    async def is_disconnected(self) -> bool: ...


async def run_until_disconnected(
    request: DisconnectAware,
    operation: Coroutine[Any, Any, T],
    *,
    poll_seconds: float = DISCONNECT_POLL_SECONDS,
) -> T | None:
    """Return the operation's result, or None after cancelling it because the client left."""
    task = asyncio.ensure_future(operation)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=poll_seconds)
            if done:
                return task.result()
            if await request.is_disconnected():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                return None
    except asyncio.CancelledError:
        task.cancel()
        raise


## Kết quả: kết quả planner khi client còn chờ; None khi client đã ngắt và task đã bị huỷ.
