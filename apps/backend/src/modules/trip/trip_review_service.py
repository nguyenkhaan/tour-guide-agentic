"""Owner-scoped read boundary for UC-06 reports persisted with trip state."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripService
from src.shared.review_dto import (
    MAX_REVIEW_ROUNDS,
    REVIEWER_NAMES,
    ReviewReportResponse,
    ReviewStatusResponse,
)


class TripReviewService:
    def __init__(self, session: AsyncSession) -> None:
        self._trips = TripService(session)

    async def get_status(self, user_id: str, trip_id: uuid.UUID) -> ReviewStatusResponse:
        return self.from_trip(await self._trips.get_trip(user_id, trip_id))

    @staticmethod
    def from_trip(trip: TripStateModel) -> ReviewStatusResponse:
        if trip.destination_id is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Trip has no destination yet")
        state = trip.state_json or {}
        try:
            round_number = state.get("review_round", 0)
            if not isinstance(round_number, int) or not 0 <= round_number <= MAX_REVIEW_ROUNDS:
                raise ValueError
            reports = tuple(
                ReviewReportResponse.model_validate(item)
                for item in state.get("review_reports", ())
            )
            if len({report.reviewer for report in reports}) != len(reports):
                raise ValueError
        except (TypeError, ValueError):
            raise HTTPException(status.HTTP_409_CONFLICT, "Trip review state is invalid") from None
        reported = {report.reviewer for report in reports}
        missing = tuple(reviewer for reviewer in REVIEWER_NAMES if reviewer not in reported)
        return ReviewStatusResponse(
            trip_id=trip.trip_id,
            destination_id=trip.destination_id,
            version=trip.version,
            review_round=round_number,
            completion_status="complete" if round_number and not missing else "incomplete",
            reports=reports,
            missing_reviewers=missing,
            has_high_findings=any(
                f.severity == "high" for report in reports for f in report.findings
            ),
        )
