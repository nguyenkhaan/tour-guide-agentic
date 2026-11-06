import os
import unittest
from unittest.mock import MagicMock, patch

from scripts.check_qdrant import main as check_qdrant_main
from src.configs.setting import Settings, get_settings
from src.tools.qdrant import check_qdrant_connection, get_qdrant_client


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
        mock_client.get_collections.side_effect = Exception(
            "Connection refused to https://secret-key:cluster.qdrant.tech"
        )

        ok, msg = check_qdrant_connection(client=mock_client)
        self.assertFalse(ok)
        self.assertNotIn("secret-key", msg)
        self.assertIn("Qdrant connection failed", msg)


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


if __name__ == "__main__":
    unittest.main()
