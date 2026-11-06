import unittest
from unittest.mock import AsyncMock, MagicMock

from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class SafetyGateTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_safety_gate_raises_when_schema_is_public(self) -> None:
        case = IsolatedSupabaseIntegrationTestCase()
        mock_conn = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchone.return_value = ("public", "postgres")
        mock_conn.execute.return_value = mock_result

        with self.assertRaises(RuntimeError) as ctx:
            await case._verify_schema_safety(mock_conn)
        self.assertIn("SAFETY ABORT", str(ctx.exception))

    async def test_safety_gate_passes_when_schema_is_integration_test(self) -> None:
        case = IsolatedSupabaseIntegrationTestCase()
        mock_conn = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchone.return_value = ("integration_test", "app_test_role")
        mock_conn.execute.return_value = mock_result

        # Should not raise
        await case._verify_schema_safety(mock_conn)


if __name__ == "__main__":
    unittest.main()
