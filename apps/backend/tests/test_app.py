import unittest

from fastapi.testclient import TestClient

from src import app as app_module


class AppTestCase(unittest.TestCase):
    def test_health_check(self) -> None:
        self.assertTrue(hasattr(app_module, "app"), "FastAPI app is missing")
        response = TestClient(app_module.app).get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), "Cloudian Love Cloud")
