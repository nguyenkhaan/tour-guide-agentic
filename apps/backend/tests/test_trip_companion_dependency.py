"""D-27: provider clients outlive a cancelled companion graph long enough for worker threads."""

import asyncio
import unittest

from src.modules.trip_companion.companion_dependency import close_later


class CloseLaterTests(unittest.IsolatedAsyncioTestCase):
    async def test_close_is_deferred_until_the_delay(self) -> None:
        closed: list[str] = []

        close_later(lambda: closed.append("qdrant"), lambda: closed.append("http"), delay=0.05)

        self.assertEqual(closed, [])
        await asyncio.sleep(0.1)
        self.assertEqual(closed, ["qdrant", "http"])

    async def test_a_failing_close_does_not_stop_the_others(self) -> None:
        closed: list[str] = []

        def broken() -> None:
            raise RuntimeError("already closed")

        close_later(broken, lambda: closed.append("http"), delay=0)
        await asyncio.sleep(0.01)

        self.assertEqual(closed, ["http"])


if __name__ == "__main__":
    unittest.main()
