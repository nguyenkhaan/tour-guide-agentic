import os
import unittest

from src.configs.setting import get_settings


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


if __name__ == "__main__":
    unittest.main()
