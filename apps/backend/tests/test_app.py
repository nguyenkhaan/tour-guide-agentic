import unittest

from fastapi.testclient import TestClient

from src import app as app_module


class AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(hasattr(app_module, "app"), "FastAPI app is missing")
        self.client = TestClient(app_module.app)

    def test_liveness_check(self) -> None:
        response = self.client.get("/api/health/liveness")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "message": "Cloudian 💙 Cloud"},
        )

    def test_liveness_response_is_documented_in_openapi(self) -> None:
        schema = self.client.get("/openapi.json").json()
        self.assertIn("/api/health/liveness", schema["paths"])
        response_schema = (
            schema["paths"]["/api/health/liveness"]["get"]["responses"]["200"]
            ["content"]["application/json"]["schema"]
        )

        self.assertEqual(response_schema["$ref"], "#/components/schemas/LivenessResponse")

    def test_legacy_health_route_is_not_registered(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 404)
