from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_user_trip_detail.contract import (
    GetUserTripDetailInput,
    GetUserTripDetailOutput,
    UserTripDetail,
)
from src.agentic.tools.list_user_trips.tool import trip_summary
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_state_dto import TripState

NAME = "get_user_trip_detail"


class GetUserTripDetailTool:
    """Read one owned trip by server-issued UUID; foreign rows become not_found."""

    def __init__(self, destinations: DestinationRegistry, session: AsyncSession) -> None:
        self._destinations = destinations
        self._session = session

    async def __call__(
        self, context: AuthenticatedRunContext, arguments: GetUserTripDetailInput
    ) -> GetUserTripDetailOutput:
        if context.actor != "chatbot":
            raise ToolError("permission_denied", NAME)
        destination = arguments.destination_id or context.destination_id
        if destination is not None:
            try:
                self._destinations.get(destination)
            except ValueError:
                raise ToolError("invalid_data", NAME) from None
        from src.modules.trip.trip_service import TripService

        try:
            row = await TripService(self._session).get_trip(
                context.user_id, arguments.trip_id, destination_id=destination
            )
            summary = trip_summary(row)
            itinerary: dict[str, object] | None = None
            validation_status: str | None = None
            completed: tuple[str, ...] = ()
            try:
                state = TripState.model_validate(dict(row.state_json or {}))
            except ValidationError:
                state = None
            if state is not None:
                if state.itinerary is not None:
                    raw_itinerary = state.itinerary.get("itinerary", state.itinerary)
                    if isinstance(raw_itinerary, dict):
                        itinerary = raw_itinerary
                    raw_validation = state.itinerary.get("validation")
                    if isinstance(raw_validation, dict):
                        validation_status = str(raw_validation.get("status") or "")
                completed = tuple(sorted(state.completed_slot_ids))
            created_at = getattr(row, "created_at", None)
            updated_at = getattr(row, "updated_at", None)
            result = GetUserTripDetailOutput(
                trip=UserTripDetail(
                    **summary.model_dump(),
                    created_at=created_at.isoformat() if created_at is not None else None,
                    updated_at=updated_at.isoformat() if updated_at is not None else None,
                    itinerary=itinerary,
                    validation_status=validation_status,
                    completed_slot_ids=completed,
                )
            )
        except HTTPException as error:
            if error.status_code == 404:
                raise ToolError("not_found", NAME) from None
            raise ToolError("unavailable", NAME) from None
        finally:
            await self._session.rollback()
        return result


__all__ = ["GetUserTripDetailTool", "NAME"]
