"""Owner-scoped persistence boundary for UC-06 review state."""

import uuid
from collections.abc import Mapping
from typing import Any

from fastapi import HTTPException
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.state.review import (
    ReviewBoardState,
    validate_finding_slot_refs,
)
from src.api.dtos.review import ReviewReportResponse, ReviewStatusResponse
from src.models.trip_states import TripStateModel
from src.modules.trip.trip_service import TripService


class TripReviewService:
    """Read/write UC-06 reports stored inside an owner-scoped trip state.

    The caller supplies ``user_id`` exclusively from the validated JWT subject.
    Writes delegate to ``TripService.update_trip_state`` so review changes use
    the existing optimistic-concurrency and destination-isolation rules.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._trips = TripService(session)

    async def get_status(self, user_id: str, trip_id: uuid.UUID) -> ReviewStatusResponse:
        trip = await self._trips.get_trip(user_id, trip_id)
        return self._status_from_trip(trip)

    async def persist_reports(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        *,
        expected_version: int,
        review_round: int,
        reports: tuple[ReviewReportResponse, ...],
    ) -> ReviewStatusResponse:
        """Validate and atomically persist one bounded review round.

        Reviewer execution itself belongs to the LangGraph workflow.  This
        deterministic boundary verifies all model output before it can change
        persisted trip state.
        """

        trip = await self._trips.get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        if review_round < 1:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Review round must start at 1",
            )

        board = ReviewBoardState(review_round=review_round, review_reports=reports)
        state_json = dict(trip.state_json)
        itinerary = state_json.get("itinerary")
        if not isinstance(itinerary, Mapping):
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no itinerary to review",
            )
        try:
            validate_finding_slot_refs(reports, itinerary)
        except ValueError as exc:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None

        state_json["review_round"] = board.review_round
        state_json["review_reports"] = [
            report.model_dump(mode="json") for report in board.review_reports
        ]
        updated = await self._trips.update_trip_state(
            user_id,
            trip_id,
            expected_version=expected_version,
            state_json=state_json,
        )
        return self._status_from_trip(updated)

    @staticmethod
    def _status_from_trip(trip: TripStateModel) -> ReviewStatusResponse:
        if trip.destination_id is None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip has no destination yet",
            )
        state_json: Mapping[str, Any] = trip.state_json
        try:
            board = ReviewBoardState(
                review_round=state_json.get("review_round", 0),
                review_reports=state_json.get("review_reports", ()),
            )
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="Trip review state is invalid",
            ) from exc
        return ReviewStatusResponse(
            trip_id=trip.trip_id,
            destination_id=trip.destination_id,
            version=trip.version,
            review_round=board.review_round,
            completion_status="complete" if board.is_complete else "incomplete",
            reports=board.review_reports,
            missing_reviewers=board.missing_reviewers,
            has_high_findings=board.has_high_findings,
        )
