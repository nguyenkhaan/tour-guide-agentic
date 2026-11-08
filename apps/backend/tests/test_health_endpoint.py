import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from src.app import app


class HealthEndpointTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_liveness_endpoint_remains_intact(self) -> None:
        response = self.client.get("/api/health/liveness")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "message": "Cloudian 💙 Cloud"},
        )

    @patch("src.api.routes.health.check_qdrant_connection")
    @patch("src.api.routes.health.check_database_connection", new_callable=AsyncMock)
    def test_readiness_healthy_returns_200(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: patch,
    ) -> None:
        mock_check_db.return_value = (True, "Connected successfully. Scalar result: 1")
        mock_check_qdrant.return_value = (True, "Connected successfully. Collections count: 1")

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["database"]["status"], "ok")
        self.assertEqual(body["database"]["message"], "Connected successfully. Scalar result: 1")
        self.assertEqual(body["qdrant"]["status"], "ok")
        self.assertEqual(body["qdrant"]["message"], "Connected successfully. Collections count: 1")

    @patch("src.api.routes.health.check_qdrant_connection")
    @patch("src.api.routes.health.check_database_connection", new_callable=AsyncMock)
    def test_readiness_database_failure_returns_503(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: patch,
    ) -> None:
        mock_check_db.return_value = (
            False,
            "Database connection failed: connection to server at [REDACTED]@db failed",
        )
        mock_check_qdrant.return_value = (True, "Connected successfully. Collections count: 1")

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "unavailable")
        self.assertEqual(body["database"]["status"], "unavailable")
        self.assertIn("[REDACTED]", body["database"]["message"])
        self.assertEqual(body["qdrant"]["status"], "ok")

    @patch("src.api.routes.health.check_qdrant_connection")
    @patch("src.api.routes.health.check_database_connection", new_callable=AsyncMock)
    def test_readiness_qdrant_failure_returns_503(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: patch,
    ) -> None:
        mock_check_db.return_value = (True, "Connected successfully. Scalar result: 1")
        mock_check_qdrant.return_value = (
            False,
            "Qdrant connection failed: timeout",
        )

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "unavailable")
        self.assertEqual(body["database"]["status"], "ok")
        self.assertEqual(body["qdrant"]["status"], "unavailable")
        self.assertEqual(body["qdrant"]["message"], "Qdrant connection failed: timeout")

    def test_readiness_documented_in_openapi(self) -> None:
        schema = self.client.get("/openapi.json").json()
        self.assertIn("/api/health/readiness", schema["paths"])
        get_op = schema["paths"]["/api/health/readiness"]["get"]
        self.assertIn("200", get_op["responses"])
        self.assertIn("ReadinessResponse", schema["components"]["schemas"])


if __name__ == "__main__":
    unittest.main()
