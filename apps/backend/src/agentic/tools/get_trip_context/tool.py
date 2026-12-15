from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_trip_context.contract import TripContextOutput
from src.agentic.tools.shared.contract import ToolError
from src.models.trip_states import TripStateModel
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult
from src.shared.trip_state_dto import TripState


class GetTripContextTool:
    """Load the authenticated user's active trip context without exposing ownership IDs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __call__(self, context: AuthenticatedRunContext) -> TripContextOutput:
        if context.trip_id is None or context.destination_id is None:
            raise ToolError("not_found", "get_trip_context")

        stmt = select(TripStateModel).where(
            TripStateModel.trip_id == context.trip_id,
            TripStateModel.user_id == context.user_id,
            TripStateModel.destination_id == context.destination_id,
            TripStateModel.deleted_at.is_(None),
            TripStateModel.expires_at > func.now(),
        )
        row = (await self._session.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise ToolError("not_found", "get_trip_context")

        try:
            state = TripState.model_validate(row.state_json)
        except ValidationError:
            raise ToolError("invalid_data", "get_trip_context") from None

        if state.profile is None or (
            state.profile.destination_id is not None
            and state.profile.destination_id != context.destination_id
        ):
            raise ToolError("not_found", "get_trip_context")

        raw_itin = state.itinerary or {}
        try:
            itinerary = (
                ItineraryDTO.model_validate(raw_itin["itinerary"])
                if "itinerary" in raw_itin and raw_itin["itinerary"] is not None
                else None
            )
            validation = (
                ValidationResult.model_validate(raw_itin["validation"])
                if "validation" in raw_itin and raw_itin["validation"] is not None
                else None
            )
        except ValidationError:
            raise ToolError("invalid_data", "get_trip_context") from None

        return TripContextOutput(
            version=row.version,
            destination_id=context.destination_id,
            profile=state.profile,
            itinerary=itinerary,
            validation=validation,
            itinerary_confirmation=state.itinerary_confirmation or "none",
            completed_slot_ids=tuple(state.completed_slot_ids),
        )
