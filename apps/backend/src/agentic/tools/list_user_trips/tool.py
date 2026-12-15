from collections.abc import Awaitable, Callable

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.list_user_trips.contract import (
    ListUserTripsInput,
    ListUserTripsOutput,
    UserTripSummary,
)
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_state_dto import TripState

NAME = "list_user_trips"
TripSelectionPublisher = Callable[[str, tuple[UserTripSummary, ...]], Awaitable[None]]


def trip_summary(row: object) -> UserTripSummary:
    state: TripState | None = None
    raw_state = getattr(row, "state_json", None)
    if isinstance(raw_state, dict):
        try:
            state = TripState.model_validate(raw_state)
        except ValidationError:
            state = None
    itinerary = state.itinerary if state is not None else None
    days = itinerary.get("itinerary", {}).get("days", ()) if itinerary else ()
    if not isinstance(days, (list, tuple)):
        days = ()
    stop_count = sum(len(day.get("slots", ())) for day in days if isinstance(day, dict))
    budget = None
    if state is not None and state.profile is not None and state.profile.budget_vnd is not None:
        budget = state.profile.budget_vnd.total
    return UserTripSummary(
        trip_id=getattr(row, "trip_id"),
        title=getattr(row, "title", None),
        destination_id=getattr(row, "destination_id", None),
        start_date=getattr(row, "start_date", None),
        end_date=getattr(row, "end_date", None),
        status=str(getattr(row, "status", "draft")),
        version=int(getattr(row, "version", 1)),
        itinerary_confirmation=state.itinerary_confirmation if state is not None else None,
        day_count=len(days),
        stop_count=stop_count,
        budget_total_vnd=budget,
    )


class ListUserTripsTool:
    """Read-only trip lookup bound to the JWT owner; never accepts ownership input."""

    def __init__(
        self,
        destinations: DestinationRegistry,
        session: AsyncSession,
        *,
        on_multiple: TripSelectionPublisher | None = None,
    ) -> None:
        self._destinations = destinations
        self._session = session
        self._on_multiple = on_multiple

    async def __call__(
        self, context: AuthenticatedRunContext, arguments: ListUserTripsInput
    ) -> ListUserTripsOutput:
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
            rows, _ = await TripService(self._session).list_trips(
                context.user_id, limit=50, destination_id=destination
            )
            items = tuple(trip_summary(row) for row in rows)
        except HTTPException as error:
            if error.status_code == 404:
                raise ToolError("not_found", NAME) from None
            raise ToolError("unavailable", NAME) from None
        finally:
            await self._session.rollback()
        if items and self._on_multiple is not None:
            await self._on_multiple(context.user_id, items)
        return ListUserTripsOutput(
            items=items,
            count=len(items),
            destination_id=destination,
        )


__all__ = ["ListUserTripsTool", "NAME", "TripSelectionPublisher", "trip_summary"]
