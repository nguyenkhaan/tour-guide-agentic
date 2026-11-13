"""Booking use cases for a trip: search, hold, issue approval, confirm, cancel.

Owner always comes from the authenticated JWT ``sub``. The mock gateway keeps
hold/idempotency/expiry state in memory; ``approval_records`` (through
``TripService``) enforces the single-use human approval gate. No real payment
or OTA is ever called, and an approval token never reaches a trace payload.
"""

import uuid
from time import perf_counter
from typing import Any

from fastapi import HTTPException
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.api.dtos.trip_state import TripState
from src.models.trip_states import TripStateModel
from src.modules.booking.booking_dto import (
    ApprovalResponse,
    BookingOptionResponse,
    BookingRecordResponse,
    CancelBookingRequest,
    ConfirmBookingRequest,
    HoldBookingRequest,
    HoldBookingResponse,
    IssueApprovalRequest,
    PriceChanged,
    SearchAvailabilityRequest,
    SearchAvailabilityResponse,
)
from src.modules.mocks.mock_booking import (
    BookingHold,
    BookingOperationRecord,
    MockBooking,
    MockBookingGateway,
    mock_booking_gateway,
)
from src.modules.trip.trip_service import TripService

_TOOL_ERROR_STATUS = {
    "conflict": http_status.HTTP_409_CONFLICT,
    "not_found": http_status.HTTP_404_NOT_FOUND,
    "invalid_data": http_status.HTTP_422_UNPROCESSABLE_CONTENT,
}
_TOOL_ERROR_DETAIL = {
    "conflict": "Booking hold expired or price changed",
    "not_found": "Booking record not found for this trip",
    "invalid_data": "Booking request is invalid",
}


def _confirmed_cost(trip_state: TripState) -> int:
    return sum(
        int(item.get("price_vnd", 0))
        for item in trip_state.bookings
        if item.get("status") == "confirmed"
    )


def _budget_remaining(trip_state: TripState, planned_cost_vnd: int) -> int | None:
    total = trip_state.profile.budget_vnd.total if trip_state.profile is not None else None
    if total is None:
        return None
    return max(0, total - planned_cost_vnd)


class BookingService:
    def __init__(
        self,
        db: AsyncSession | None = None,
        trips: TripService | None = None,
        gateway: MockBookingGateway | None = None,
    ) -> None:
        self._db = db
        self._trips = trips or (TripService(db) if db is not None else None)
        self._gateway = gateway or mock_booking_gateway

    @property
    def db(self) -> AsyncSession:
        if self._db is None:
            raise RuntimeError("BookingService requires an active database session")
        return self._db

    @property
    def trips(self) -> TripService:
        if self._trips is None:
            raise RuntimeError("BookingService requires an active TripService")
        return self._trips

    async def search_availability(
        self, user_id: str, trip_id: uuid.UUID, body: SearchAvailabilityRequest
    ) -> SearchAvailabilityResponse:
        del body  # One synthetic stay option per destination.
        if self._trips is not None:
            trip = await self._trips.get_trip(user_id, trip_id)
            destination_id = self._destination(trip)
            trip_state = self._trip_state(trip)
            planned_cost = _confirmed_cost(trip_state)
            budget_remaining = _budget_remaining(trip_state, planned_cost)
            if self._db is not None:
                await self._db.rollback()
        else:
            destination_id = "da-lat"
            planned_cost = 0
            budget_remaining = None
        options = self._gateway.search_availability(destination_id)
        return SearchAvailabilityResponse(
            trip_id=trip_id,
            destination_id=destination_id,
            items=[
                BookingOptionResponse(
                    option_id=option.option_id,
                    name=option.name,
                    price_vnd=option.price_vnd,
                    cancellation_policy=option.cancellation_policy,
                )
                for option in options
            ],
            total_planned_cost_vnd=planned_cost,
            budget_remaining_vnd=budget_remaining,
        )

    async def hold_booking(
        self, user_id: str, trip_id: uuid.UUID, body: HoldBookingRequest
    ) -> HoldBookingResponse:
        if self._trips is not None:
            trip = await self._trips.get_trip(user_id, trip_id)
            destination_id = self._destination(trip)
            trip_state = self._trip_state(trip)
        else:
            destination_id = body.option_id.split(":")[0] if ":" in body.option_id else "da-lat"
            trip_state = TripState()
        option = self._gateway.search_availability(destination_id)[0]
        try:
            hold = self._gateway.hold_booking(
                destination_id,
                body.option_id,
                body.idempotency_key,
                user_id=user_id,
                trip_id=str(trip_id),
            )
        except ToolError as error:
            if self._db is not None:
                await self._db.rollback()
            raise self._http_error(error) from None
        if self._db is not None:
            await self._db.rollback()
        planned_cost = _confirmed_cost(trip_state) + hold.price_vnd
        budget_remaining = _budget_remaining(trip_state, planned_cost)
        over_budget = (
            trip_state.profile is not None
            and trip_state.profile.budget_vnd.total is not None
            and planned_cost > trip_state.profile.budget_vnd.total
        )
        return HoldBookingResponse(
            trip_id=trip_id,
            destination_id=destination_id,
            hold_id=hold.hold_id,
            option_id=hold.option_id,
            price_vnd=hold.price_vnd,
            cancellation_policy=option.cancellation_policy,
            total_planned_cost_vnd=planned_cost,
            budget_remaining_vnd=budget_remaining,
            over_budget=over_budget,
            price_changed=self._price_changed(current=option.price_vnd, previous=hold.price_vnd),
            expires_at=hold.expires_at,
        )

    async def issue_approval(
        self, user_id: str, trip_id: uuid.UUID, body: IssueApprovalRequest
    ) -> ApprovalResponse:
        if body.action == "confirm" and body.hold_id is None:
            raise HTTPException(
                http_status.HTTP_422_UNPROCESSABLE_CONTENT, "A hold_id is required to confirm"
            )
        if body.action == "cancel" and body.booking_id is None:
            raise HTTPException(
                http_status.HTTP_422_UNPROCESSABLE_CONTENT, "A booking_id is required to cancel"
            )
        trip = await self.trips.get_trip(user_id, trip_id)
        destination_id = self._destination(trip)
        try:
            if body.action == "confirm":
                assert body.hold_id is not None
                hold = self._gateway.get_hold(
                    body.hold_id, destination_id, user_id=user_id, trip_id=str(trip_id)
                )
                price_vnd = hold.price_vnd
                if price_vnd != self._gateway.search_availability(destination_id)[0].price_vnd:
                    raise ToolError("conflict", "mock_booking")
            else:
                assert body.booking_id is not None
                booking = self._gateway.get_booking(
                    body.booking_id, destination_id, user_id=user_id, trip_id=str(trip_id)
                )
                if booking.status != "confirmed":
                    raise ToolError("conflict", "mock_booking")
                price_vnd = booking.price_vnd
            if price_vnd != body.displayed_price_vnd:
                raise ToolError("conflict", "mock_booking")
        except ToolError as error:
            await self.db.rollback()
            raise self._http_error(error) from None
        approval = await self.trips.create_approval(
            user_id,
            trip_id,
            action=body.action,
            displayed_price_vnd=body.displayed_price_vnd,
            idempotency_key=body.idempotency_key,
            hold_id=body.hold_id,
            booking_id=body.booking_id,
        )
        return ApprovalResponse(
            approval_id=approval.approval_id,
            action=body.action,
            hold_id=approval.hold_id,
            booking_id=approval.booking_id,
            displayed_price_vnd=approval.displayed_price_vnd,
            expires_at=approval.expires_at,
        )

    async def confirm_booking(
        self, user_id: str, trip_id: uuid.UUID, body: ConfirmBookingRequest
    ) -> BookingRecordResponse:
        trip = await self.trips.get_trip(user_id, trip_id)
        destination_id = self._destination(trip)
        trip_state = self._trip_state(trip)
        version = trip.version

        # Idempotency check: repeating with the same key returns identical result.
        cached = self._gateway.get_confirm_idempotency(
            destination_id, body.idempotency_key, user_id=user_id, trip_id=str(trip_id)
        )
        if cached is not None:
            if cached.booking.hold_id != body.hold_id or cached.approval_id != str(
                body.approval_id
            ):
                await self.db.rollback()
                raise HTTPException(
                    http_status.HTTP_409_CONFLICT,
                    "Idempotency key was already used for a different booking approval",
                )
            await self.db.rollback()
            return BookingRecordResponse(
                trip_id=trip_id,
                destination_id=destination_id,
                booking_id=cached.booking.booking_id,
                hold_id=cached.booking.hold_id,
                status=cached.booking.status,  # type: ignore[arg-type]
                price_vnd=cached.booking.price_vnd,
                total_planned_cost_vnd=cached.total_planned_cost_vnd,
                budget_remaining_vnd=cached.budget_remaining_vnd,
                over_budget=cached.over_budget,
            )

        hold = await self._guarded_hold(destination_id, body.hold_id, user_id, trip_id)
        current_option = self._gateway.search_availability(destination_id)[0]
        if hold.price_vnd != current_option.price_vnd:
            new_price = current_option.price_vnd
            self._gateway.update_hold_price(hold.hold_id, new_price)
            new_planned = _confirmed_cost(trip_state) + new_price
            new_remaining = _budget_remaining(trip_state, new_planned)
            is_over = (
                trip_state.profile is not None
                and trip_state.profile.budget_vnd.total is not None
                and new_planned > trip_state.profile.budget_vnd.total
            )
            price_change = self._price_changed(current=new_price, previous=hold.price_vnd)
            await self.db.rollback()
            detail = (
                f"Booking price changed ({price_change}): "
                f"new_price_vnd={new_price}, "
                f"total_planned_cost_vnd={new_planned}, "
                f"budget_remaining_vnd={new_remaining}, "
                f"over_budget={str(is_over).lower()}"
            )
            raise HTTPException(http_status.HTTP_409_CONFLICT, detail)

        booking: MockBooking | None = None
        try:
            await self._consume(
                user_id,
                trip_id,
                body.approval_id,
                "confirm",
                hold.price_vnd,
                hold_id=body.hold_id,
            )
            booking = self._gateway.confirm_booking(
                body.hold_id,
                destination_id,
                hold.price_vnd,
                user_id=user_id,
                trip_id=str(trip_id),
                idempotency_key=body.idempotency_key,
            )
            response = await self._persist(
                user_id, trip_id, destination_id, version, trip_state, booking
            )
            self._gateway.record_confirm_idempotency(
                destination_id,
                body.idempotency_key,
                BookingOperationRecord(
                    booking=booking,
                    approval_id=str(body.approval_id),
                    total_planned_cost_vnd=response.total_planned_cost_vnd,
                    budget_remaining_vnd=response.budget_remaining_vnd,
                    over_budget=response.over_budget,
                ),
                user_id=user_id,
                trip_id=str(trip_id),
            )
            return response
        except Exception as error:
            await self.db.rollback()
            if booking is not None:
                self._gateway.restore_booking(
                    booking.booking_id,
                    booking,
                    None,
                    idempotency_key=body.idempotency_key,
                    action="confirm",
                )
            if isinstance(error, ToolError):
                raise self._http_error(error) from None
            raise

    async def cancel_booking(
        self, user_id: str, trip_id: uuid.UUID, body: CancelBookingRequest
    ) -> BookingRecordResponse:
        trip = await self.trips.get_trip(user_id, trip_id)
        destination_id = self._destination(trip)
        trip_state = self._trip_state(trip)
        version = trip.version

        # Idempotency check: repeating with the same key returns identical result.
        cached = self._gateway.get_cancel_idempotency(
            destination_id, body.idempotency_key, user_id=user_id, trip_id=str(trip_id)
        )
        if cached is not None:
            if cached.booking.booking_id != body.booking_id or cached.approval_id != str(
                body.approval_id
            ):
                await self.db.rollback()
                raise HTTPException(
                    http_status.HTTP_409_CONFLICT,
                    "Idempotency key was already used for a different booking cancellation",
                )
            await self.db.rollback()
            return BookingRecordResponse(
                trip_id=trip_id,
                destination_id=destination_id,
                booking_id=cached.booking.booking_id,
                hold_id=cached.booking.hold_id,
                status=cached.booking.status,  # type: ignore[arg-type]
                price_vnd=cached.booking.price_vnd,
                total_planned_cost_vnd=cached.total_planned_cost_vnd,
                budget_remaining_vnd=cached.budget_remaining_vnd,
                over_budget=cached.over_budget,
            )

        previous: MockBooking | None = None
        cancelled: MockBooking | None = None
        try:
            previous = self._gateway.get_booking(
                body.booking_id, destination_id, user_id=user_id, trip_id=str(trip_id)
            )
            if previous.status != "confirmed":
                raise ToolError("conflict", "mock_booking")
            await self._consume(
                user_id,
                trip_id,
                body.approval_id,
                "cancel",
                previous.price_vnd,
                booking_id=body.booking_id,
            )
            cancelled = self._gateway.cancel_booking(
                body.booking_id,
                destination_id,
                user_id=user_id,
                trip_id=str(trip_id),
                idempotency_key=body.idempotency_key,
            )
            response = await self._persist(
                user_id, trip_id, destination_id, version, trip_state, cancelled
            )
            self._gateway.record_cancel_idempotency(
                destination_id,
                body.idempotency_key,
                BookingOperationRecord(
                    booking=cancelled,
                    approval_id=str(body.approval_id),
                    total_planned_cost_vnd=response.total_planned_cost_vnd,
                    budget_remaining_vnd=response.budget_remaining_vnd,
                    over_budget=response.over_budget,
                ),
                user_id=user_id,
                trip_id=str(trip_id),
            )
            return response
        except Exception as error:
            await self.db.rollback()
            if cancelled is not None and previous is not None:
                self._gateway.restore_booking(
                    cancelled.booking_id,
                    cancelled,
                    previous,
                    idempotency_key=body.idempotency_key,
                    action="cancel",
                )
            if isinstance(error, ToolError):
                raise self._http_error(error) from None
            raise

    # ------------------------------------------------------------------ helpers

    def _destination(self, trip: TripStateModel) -> str:
        if trip.destination_id is None:
            raise HTTPException(http_status.HTTP_409_CONFLICT, "Trip has no destination yet")
        return trip.destination_id

    def _trip_state(self, trip: TripStateModel) -> TripState:
        return TripState.model_validate(dict(trip.state_json or {}))

    async def _guarded_hold(
        self, destination_id: str, hold_id: str, user_id: str, trip_id: uuid.UUID
    ) -> BookingHold:
        try:
            return self._gateway.get_hold(
                hold_id, destination_id, user_id=user_id, trip_id=str(trip_id)
            )
        except ToolError as error:
            await self.db.rollback()
            raise self._http_error(error) from None

    async def _consume(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        approval_id: uuid.UUID,
        action: str,
        price_vnd: int,
        *,
        hold_id: str | None = None,
        booking_id: str | None = None,
    ) -> None:
        try:
            await self.trips.consume_approval(
                user_id,
                trip_id,
                approval_id,
                action=action,  # type: ignore[arg-type]
                current_price_vnd=price_vnd,
                hold_id=hold_id,
                booking_id=booking_id,
                commit=False,
            )
        except HTTPException:
            await self.db.rollback()
            raise

    async def _persist(
        self,
        user_id: str,
        trip_id: uuid.UUID,
        destination_id: str,
        version: int,
        trip_state: TripState,
        booking: MockBooking,
    ) -> BookingRecordResponse:
        others = [
            item for item in trip_state.bookings if item.get("booking_id") != booking.booking_id
        ]
        bookings = [
            *others,
            {
                "booking_id": booking.booking_id,
                "hold_id": booking.hold_id,
                "price_vnd": booking.price_vnd,
                "status": booking.status,
                "synthetic": True,
            },
        ]
        updated_state = trip_state.model_copy(
            update={"bookings": bookings, "actual_spend_vnd": _confirmed_cost_from(bookings)}
        )
        await self.trips.update_trip_state(
            user_id,
            trip_id,
            expected_version=version,
            state_json=updated_state.model_dump(mode="json"),
            commit=False,
        )
        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination_id
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        await TraceRecorder(context, buffer).record(
            node="approval",
            event_type="approval_decision",
            started=perf_counter(),
            status="success",
            metadata={"action": booking.status, "rule": "mock_booking"},
        )
        sink = DatabaseTraceSink(self.db, user_id)
        for event in events:
            await sink(event)
        await self.db.commit()
        planned_cost = _confirmed_cost_from(bookings)
        budget_remaining = _budget_remaining(trip_state, planned_cost)
        return BookingRecordResponse(
            trip_id=trip_id,
            destination_id=destination_id,
            booking_id=booking.booking_id,
            hold_id=booking.hold_id,
            status=booking.status,  # type: ignore[arg-type]
            price_vnd=booking.price_vnd,
            total_planned_cost_vnd=planned_cost,
            budget_remaining_vnd=budget_remaining,
            over_budget=(
                trip_state.profile is not None
                and trip_state.profile.budget_vnd.total is not None
                and planned_cost > trip_state.profile.budget_vnd.total
            ),
        )

    def _http_error(self, error: ToolError) -> HTTPException:
        return HTTPException(
            _TOOL_ERROR_STATUS.get(error.code, http_status.HTTP_503_SERVICE_UNAVAILABLE),
            _TOOL_ERROR_DETAIL.get(error.code, "Booking service is unavailable"),
        )

    @staticmethod
    def _price_changed(current: int, previous: int) -> PriceChanged:
        if current > previous:
            return "increased"
        if current < previous:
            return "decreased"
        return "none"


def _confirmed_cost_from(bookings: list[dict[str, Any]]) -> int:
    return sum(
        int(item.get("price_vnd") or 0) for item in bookings if item.get("status") == "confirmed"
    )
