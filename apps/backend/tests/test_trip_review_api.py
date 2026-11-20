"""Offline API contract tests for the owner-scoped UC-06 review status endpoint."""

import unittest
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from fastapi.testclient import TestClient
from pydantic import ValidationError

from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.modules.trip.trip_dependency import get_trip_review_service
from src.shared.review_dto import ReviewStatusResponse


class FakeTripReviewService:
    def __init__(self, response: ReviewStatusResponse | HTTPException) -> None:
        self._response = response
        self.calls: list[tuple[str, UUID]] = []

    async def get_status(self, user_id: str, trip_id: UUID) -> ReviewStatusResponse:
        self.calls.append((user_id, trip_id))
        if isinstance(self._response, HTTPException):
            raise self._response
        return self._response


def _status(trip_id: UUID) -> ReviewStatusResponse:
    return ReviewStatusResponse(
        trip_id=trip_id,
        destination_id="da-lat",
        version=3,
        review_round=1,
        completion_status="incomplete",
        reports=(
            {
                "reviewer": "safety_reviewer",
                "verdict": "request_changes",
                "findings": (
                    {
                        "slot_ref": "slot-1",
                        "severity": "high",
                        "rule": "restricted_area",
                        "message": "The restricted area is active.",
                        "suggestion": "Choose a verified alternative.",
                    },
                ),
            },
        ),
        missing_reviewers=("local_expert", "budget_checker"),
        has_high_findings=True,
    )


class TripReviewApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.trip_id = uuid4()
        self.client = TestClient(app)
        self.addCleanup(app.dependency_overrides.clear)

    def _override(self, service: FakeTripReviewService, *, user_id: str = "user-from-jwt") -> None:
        app.dependency_overrides[auth_middleware] = lambda: AuthenticatedUser(
            user_id=user_id, role="traveler", jti="test-jti"
        )
        app.dependency_overrides[get_trip_review_service] = lambda: service

    def test_returns_owner_scoped_reports_and_no_owner_field(self) -> None:
        service = FakeTripReviewService(_status(self.trip_id))
        self._override(service)

        response = self.client.get(f"/api/trips/{self.trip_id}/reviews")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(service.calls, [("user-from-jwt", self.trip_id)])
        body = response.json()
        self.assertEqual(body["trip_id"], str(self.trip_id))
        self.assertEqual(body["reports"][0]["reviewer"], "safety_reviewer")
        self.assertEqual(body["missing_reviewers"], ["local_expert", "budget_checker"])
        self.assertTrue(body["has_high_findings"])
        self.assertNotIn("user_id", body)

    def test_foreign_or_missing_trip_returns_404_error_envelope(self) -> None:
        service = FakeTripReviewService(
            HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trip not found")
        )
        self._override(service, user_id="different-jwt-subject")

        response = self.client.get(f"/api/trips/{self.trip_id}/reviews")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(service.calls, [("different-jwt-subject", self.trip_id)])
        self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})
        self.assertEqual(response.json()["path"], f"/api/trips/{self.trip_id}/reviews")

    def test_requires_authenticated_subject(self) -> None:
        service = FakeTripReviewService(_status(self.trip_id))
        app.dependency_overrides[get_trip_review_service] = lambda: service

        response = self.client.get(f"/api/trips/{self.trip_id}/reviews")

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(service.calls, [])

    def test_openapi_exposes_review_status_and_standard_errors(self) -> None:
        schema = app.openapi()
        operation = schema["paths"]["/api/trips/{trip_id}/reviews"]["get"]

        response_schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(response_schema["$ref"].rsplit("/", 1)[-1], "ReviewStatusResponse")
        self.assertTrue(operation["security"])
        for code in ("401", "404", "409", "422", "503"):
            self.assertEqual(
                operation["responses"][code]["content"]["application/json"]["schema"]["$ref"],
                "#/components/schemas/ErrorEnvelope",
            )
        destination = schema["components"]["schemas"]["ReviewStatusResponse"]["properties"][
            "destination_id"
        ]
        self.assertEqual(destination["maxLength"], 64)

    def test_destination_id_rejects_values_longer_than_64_characters(self) -> None:
        with self.assertRaises(ValidationError):
            ReviewStatusResponse(
                trip_id=self.trip_id,
                destination_id="a" * 65,
                version=1,
                review_round=0,
                completion_status="incomplete",
                missing_reviewers=("local_expert", "budget_checker", "safety_reviewer"),
                has_high_findings=False,
            )


if __name__ == "__main__":
    unittest.main()
