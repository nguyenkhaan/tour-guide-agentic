import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from src.app import app
from tests.auth_helpers import use_synthetic_auth


class HealthEndpointTestCase(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.client = TestClient(app)

    def test_liveness_endpoint_remains_intact(self) -> None:
        response = self.client.get("/api/health/liveness")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"status": "ok", "message": "Cloudian 💙 Cloud"},
        )

    @patch("src.modules.health.health_router._get_latest_migration", new_callable=AsyncMock)
    @patch("src.modules.health.health_router.check_qdrant_connection")
    @patch("src.modules.health.health_router.check_database_connection", new_callable=AsyncMock)
    def test_readiness_healthy_returns_200(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: MagicMock,
        mock_latest_migration: AsyncMock,
    ) -> None:
        mock_check_db.return_value = (True, "Connected successfully. Scalar result: 1")
        mock_check_qdrant.return_value = (True, "Connected successfully. Collections count: 1")
        mock_latest_migration.return_value = "0004_empty_migration"

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("timestamp", body)
        self.assertEqual(body["version"], "0.1.0")
        self.assertEqual(body["environment"], "development")

        # Database checks
        self.assertEqual(body["database"]["status"], "ok")
        self.assertEqual(body["database"]["message"], "Connected successfully. Scalar result: 1")
        self.assertIsInstance(body["database"]["latency_ms"], (int, float))
        self.assertEqual(body["database"]["latest_migration"], "0004_empty_migration")

        # Qdrant checks
        self.assertEqual(body["qdrant"]["status"], "ok")
        self.assertEqual(body["qdrant"]["message"], "Connected successfully. Collections count: 1")
        self.assertIsInstance(body["qdrant"]["latency_ms"], (int, float))

        # Auth checks
        self.assertEqual(body["auth"]["status"], "ok")
        self.assertIn("JWT authentication configured", body["auth"]["message"])

    @patch("src.modules.health.health_router._get_latest_migration", new_callable=AsyncMock)
    @patch("src.modules.health.health_router.check_qdrant_connection")
    @patch("src.modules.health.health_router.check_database_connection", new_callable=AsyncMock)
    def test_readiness_database_failure_returns_503(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: MagicMock,
        mock_latest_migration: AsyncMock,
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
        self.assertIsNone(body["database"]["latest_migration"])
        self.assertEqual(body["qdrant"]["status"], "ok")
        mock_latest_migration.assert_not_called()

    @patch("src.modules.health.health_router._get_latest_migration", new_callable=AsyncMock)
    @patch("src.modules.health.health_router.check_qdrant_connection")
    @patch("src.modules.health.health_router.check_database_connection", new_callable=AsyncMock)
    def test_readiness_qdrant_failure_returns_503(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: MagicMock,
        mock_latest_migration: AsyncMock,
    ) -> None:
        mock_check_db.return_value = (True, "Connected successfully. Scalar result: 1")
        mock_check_qdrant.return_value = (
            False,
            "Qdrant connection failed: timeout",
        )
        mock_latest_migration.return_value = "0004_empty_migration"

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "unavailable")
        self.assertEqual(body["database"]["status"], "ok")
        self.assertEqual(body["qdrant"]["status"], "unavailable")
        self.assertEqual(body["qdrant"]["message"], "Qdrant connection failed: timeout")

    @patch("src.modules.health.health_router._get_latest_migration", new_callable=AsyncMock)
    @patch("src.modules.health.health_router.check_qdrant_connection")
    @patch("src.modules.health.health_router.check_database_connection", new_callable=AsyncMock)
    def test_readiness_auth_short_secret_returns_503_degraded(
        self,
        mock_check_db: AsyncMock,
        mock_check_qdrant: MagicMock,
        mock_latest_migration: AsyncMock,
    ) -> None:
        os.environ["ACCESS_SECRET"] = "short-secret"
        mock_check_db.return_value = (True, "Connected successfully. Scalar result: 1")
        mock_check_qdrant.return_value = (True, "Connected successfully. Collections count: 1")
        mock_latest_migration.return_value = "0004_empty_migration"

        response = self.client.get("/api/health/readiness")
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual(body["status"], "degraded")
        self.assertEqual(body["auth"]["status"], "unavailable")
        self.assertIn("insecurely short", body["auth"]["message"])
        self.assertIn("ACCESS_SECRET", body["auth"]["message"])

    def test_readiness_documented_in_openapi(self) -> None:
        schema = self.client.get("/openapi.json").json()
        self.assertIn("/api/health/readiness", schema["paths"])
        get_op = schema["paths"]["/api/health/readiness"]["get"]
        self.assertIn("200", get_op["responses"])
        self.assertIn("ReadinessResponse", schema["components"]["schemas"])
        self.assertIn("DatabaseHealth", schema["components"]["schemas"])
        self.assertIn("ComponentHealth", schema["components"]["schemas"])


if __name__ == "__main__":
    unittest.main()
