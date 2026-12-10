import os
import unittest
from collections.abc import AsyncIterator, Callable
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from main import should_reload
from src.app import app, settings
from src.db import get_db
from tests.auth_helpers import make_access_token, use_synthetic_auth


def _unavailable_db(error: Exception) -> Callable[[], AsyncIterator[AsyncSession]]:
    """Build a get_db override that fails the way an unreachable Supabase does."""

    async def unavailable_db() -> AsyncIterator[AsyncSession]:
        raise error
        yield  # pragma: no cover - makes this an async generator dependency

    return unavailable_db


class AppTestCase(unittest.TestCase):
    def test_memory_write_preflight_allows_contract_idempotency_header(self) -> None:
        origin = (
            next(value for value in settings.cors_allowed_origins if value != "*")
            if "*" not in settings.cors_allowed_origins
            else "http://localhost:8081"
        )
        response = TestClient(app).options(
            "/api/memory/synthetic-memory",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("idempotency-key", response.headers["access-control-allow-headers"].lower())

    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.client = TestClient(app)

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
        response_schema = schema["paths"]["/api/health/liveness"]["get"]["responses"]["200"][
            "content"
        ]["application/json"]["schema"]

        self.assertEqual(response_schema["$ref"], "#/components/schemas/LivenessResponse")

    def test_legacy_health_route_is_not_registered(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 404)

    def test_openapi_documents_the_auth_error_envelope(self) -> None:
        document = self.client.get("/openapi.json").json()
        responses = document["paths"]["/api/auth/session"]["get"]["responses"]

        self.assertEqual(
            responses["401"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorEnvelope",
        )
        self.assertEqual(
            responses["503"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/ErrorEnvelope",
        )

    def test_session_rejects_requests_without_a_bearer_token(self) -> None:
        response = self.client.get("/api/auth/session")

        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertEqual(body["path"], "/api/auth/session")
        self.assertEqual(body["detail"], "Authentication required")
        self.assertIn("timestamp", body)

    def test_session_returns_the_jwt_subject_without_exposing_the_token(self) -> None:
        for subject in ("test-user-a", "test-user-b"):
            with self.subTest(subject=subject):
                token = make_access_token(subject)
                response = self.client.get(
                    "/api/auth/session", headers={"Authorization": f"Bearer {token}"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"user_id": subject})

    def test_session_rejects_subject_with_surrounding_whitespace(self) -> None:
        token = make_access_token(" test-user-a ")
        response = self.client.get(
            "/api/auth/session", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 401)

    def test_session_rejects_insecure_jwt_secret_configuration(self) -> None:
        strong = "x" * 40
        for env in (
            {"ACCESS_SECRET": "short-secret", "REFRESH_SECRET": strong},
            {"ACCESS_SECRET": strong, "REFRESH_SECRET": "short-secret"},
            {"ACCESS_SECRET": strong, "REFRESH_SECRET": strong},
            {"ACCESS_SECRET": "", "REFRESH_SECRET": strong},
        ):
            with self.subTest(env=sorted(k for k, v in env.items() if len(v) < 32)):
                with patch.dict(os.environ, env):
                    response = self.client.get(
                        "/api/auth/session",
                        headers={"Authorization": "Bearer not-used-with-bad-server-config"},
                    )
                self.assertEqual(response.status_code, 503)
                self.assertEqual(
                    response.json()["detail"], "Authentication service is not configured"
                )

    def test_unreachable_database_returns_503_without_local_fallback(self) -> None:
        failures: tuple[Exception, ...] = (
            ConnectionRefusedError("connection refused"),
            OperationalError("SELECT 1", {}, Exception("server closed the connection")),
        )
        token = make_access_token("test-user-a")
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                app.dependency_overrides[get_db] = _unavailable_db(failure)
                try:
                    response = self.client.get(
                        "/api/trips", headers={"Authorization": f"Bearer {token}"}
                    )
                finally:
                    app.dependency_overrides.pop(get_db, None)

                self.assertEqual(response.status_code, 503)
                body = response.json()
                self.assertEqual(body["detail"], "Database service is unavailable")
                self.assertEqual(body["path"], "/api/trips")
                self.assertIn("timestamp", body)

    def test_openapi_documents_trip_routes_with_the_error_envelope(self) -> None:
        paths = self.client.get("/openapi.json").json()["paths"]
        for path in (
            "/api/trips",
            "/api/trips/{trip_id}",
            "/api/trips/{trip_id}/reviews",
            "/api/trips/{trip_id}/alerts",
            "/api/trips/{trip_id}/alerts/{trip_alert_id}/resolve",
            "/api/trips/{trip_id}/summary",
        ):
            with self.subTest(path=path):
                self.assertIn(path, paths)
                for operation in paths[path].values():
                    self.assertEqual(
                        operation["responses"]["401"]["content"]["application/json"]["schema"][
                            "$ref"
                        ],
                        "#/components/schemas/ErrorEnvelope",
                    )

    def test_main_should_reload_defaults_by_environment_and_respects_cli_flags(self) -> None:
        self.assertTrue(should_reload([], app_env="development"))
        self.assertTrue(should_reload([], app_env="local"))
        self.assertFalse(should_reload([], app_env="production"))
        self.assertFalse(should_reload([], app_env="staging"))
        self.assertFalse(should_reload(["--no-reload"], app_env="development"))
        self.assertTrue(should_reload(["--reload"], app_env="production"))


if __name__ == "__main__":
    unittest.main()
