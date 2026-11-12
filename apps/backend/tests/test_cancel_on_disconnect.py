# Huỷ lập lịch: client ngắt kết nối thì task planner bị huỷ ngay, không chờ model chạy xong.
import asyncio
import unittest

from src.modules.trip.cancel_on_disconnect import run_until_disconnected


class FakeRequest:
    def __init__(self, disconnect_after: int | None) -> None:
        self.disconnect_after = disconnect_after
        self.polls = 0

    async def is_disconnected(self) -> bool:
        self.polls += 1
        return self.disconnect_after is not None and self.polls >= self.disconnect_after


class CancelOnDisconnectTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_result_while_client_stays_connected(self) -> None:
        async def operation() -> str:
            await asyncio.sleep(0.03)
            return "planned"

        result = await run_until_disconnected(
            FakeRequest(None),
            operation(),
            poll_seconds=0.01,  # type: ignore[arg-type]
        )

        self.assertEqual(result, "planned")

    async def test_disconnect_cancels_running_operation(self) -> None:
        state = {"cancelled": False, "finished": False}

        async def operation() -> str:
            try:
                await asyncio.sleep(10)
            except asyncio.CancelledError:
                state["cancelled"] = True
                raise
            state["finished"] = True
            return "planned"

        loop = asyncio.get_running_loop()
        started = loop.time()
        result = await run_until_disconnected(
            FakeRequest(2),
            operation(),
            poll_seconds=0.01,  # type: ignore[arg-type]
        )

        self.assertIsNone(result)
        self.assertTrue(state["cancelled"])
        self.assertFalse(state["finished"])
        self.assertLess(loop.time() - started, 1)

    async def test_operation_errors_propagate(self) -> None:
        async def operation() -> str:
            raise ValueError("planner failed")

        with self.assertRaises(ValueError):
            await run_until_disconnected(
                FakeRequest(None),
                operation(),
                poll_seconds=0.01,  # type: ignore[arg-type]
            )


if __name__ == "__main__":
    unittest.main()
