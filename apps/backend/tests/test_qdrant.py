import os
import unittest
from unittest.mock import MagicMock, patch

from scripts.check_qdrant import main as check_qdrant_main
from src.core.qdrant import check_qdrant_connection, get_qdrant_client
from src.core.setting import Settings, get_settings


class QdrantSettingsTestCase(unittest.TestCase):
    def test_settings_loads_qdrant_config(self) -> None:
        os.environ["QDRANT_URL"] = "https://example-qdrant.cloud:6333"
        os.environ["QDRANT_API_KEY"] = "test-api-key-12345"
        os.environ["QDRANT_COLLECTION_NAME"] = "narration_uc03_v2"
        os.environ["QDRANT_COLLECTION_VERSION"] = "v2"
        try:
            settings = get_settings()
            self.assertEqual(settings.qdrant_url, "https://example-qdrant.cloud:6333")
            self.assertEqual(settings.qdrant_api_key, "test-api-key-12345")
            self.assertEqual(settings.qdrant_collection_name, "narration_uc03_v2")
            self.assertEqual(settings.qdrant_collection_version, "v2")
        finally:
            os.environ.pop("QDRANT_URL", None)
            os.environ.pop("QDRANT_API_KEY", None)
            os.environ.pop("QDRANT_COLLECTION_NAME", None)
            os.environ.pop("QDRANT_COLLECTION_VERSION", None)

    def test_settings_defaults_qdrant_config_to_none(self) -> None:
        os.environ.pop("QDRANT_URL", None)
        os.environ.pop("QDRANT_API_KEY", None)
        settings = get_settings()
        self.assertIsNone(settings.qdrant_url)
        self.assertIsNone(settings.qdrant_api_key)
        self.assertEqual(settings.qdrant_collection_name, "narration_uc03_v1")
        self.assertEqual(settings.qdrant_collection_version, "v1")


class QdrantClientTestCase(unittest.TestCase):
    def test_get_qdrant_client_raises_when_unconfigured(self) -> None:
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            qdrant_url=None,
            qdrant_api_key=None,
        )
        with self.assertRaises(ValueError) as ctx:
            get_qdrant_client(settings)
        self.assertIn("QDRANT_URL is not configured", str(ctx.exception))

    @patch("src.core.qdrant.QdrantClient")
    def test_get_qdrant_client_success(self, mock_client_cls: MagicMock) -> None:
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            qdrant_url="https://my-cluster.cloud.qdrant.io:6333",
            qdrant_api_key="my-key",
        )
        client = get_qdrant_client(settings)
        mock_client_cls.assert_called_once_with(
            url="https://my-cluster.cloud.qdrant.io:6333",
            api_key="my-key",
            timeout=5.0,
        )
        self.assertEqual(client, mock_client_cls.return_value)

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
        mock_client.get_collections.side_effect = Exception(
            "Connection refused to https://user:secret-key-123@my-cluster.cloud.qdrant.io:6333 "
            "with header api-key: secret-key-456, Authorization: Bearer bearer-secret-789, "
            "and ?api_key=secret-key-999"
        )
        redacted_value = "custom-known-key"
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            qdrant_url="https://my-cluster.cloud.qdrant.io:6333",
            qdrant_api_key=redacted_value,
        )

        ok, msg = check_qdrant_connection(client=mock_client, settings=settings)
        self.assertFalse(ok)
        self.assertIn("my-cluster.cloud.qdrant.io:6333", msg)
        self.assertNotIn("secret-key-123", msg)
        self.assertNotIn("secret-key-456", msg)
        self.assertNotIn("bearer-secret-789", msg)
        self.assertNotIn("secret-key-999", msg)
        self.assertNotIn("custom-known-key", msg)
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
