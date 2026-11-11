import os
import unittest

import jwt
from fastapi.testclient import TestClient

from src.app import app


class AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["JWT_SECRET"] = "test-only-secret-with-at-least-32-bytes"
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
                token = jwt.encode(
                    {"sub": subject},
                    os.environ["JWT_SECRET"],
                    algorithm="HS256",
                )
                response = self.client.get(
                    "/api/auth/session", headers={"Authorization": f"Bearer {token}"}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"user_id": subject})

    def test_session_rejects_subject_with_surrounding_whitespace(self) -> None:
        token = jwt.encode(
            {"sub": " test-user-a "},
            os.environ["JWT_SECRET"],
            algorithm="HS256",
        )
        response = self.client.get(
            "/api/auth/session", headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(response.status_code, 401)

    def test_session_rejects_an_insecurely_short_jwt_secret(self) -> None:
        os.environ["JWT_SECRET"] = "short-secret"

        response = self.client.get(
            "/api/auth/session", headers={"Authorization": "Bearer not-used-with-bad-server-config"}
        )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], "Authentication service is not configured")


if __name__ == "__main__":
    unittest.main()
