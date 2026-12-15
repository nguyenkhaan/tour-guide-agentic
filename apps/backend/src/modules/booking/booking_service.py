"""Mock booking backed by the owning trip's transactional PostgreSQL state."""

import logging
import uuid
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.models.trip_states import TripStateModel
from src.modules.booking.booking_dto import (
    ApprovalResponse,
    BookingHistoryResponse,
    BookingOptionResponse,
    BookingRecordResponse,
    CancelBookingRequest,
    ConfirmBookingRequest,
    HoldBookingRequest,
    HoldBookingResponse,
    IssueApprovalRequest,
    PriceChanged,
    RefreshHoldRequest,
    ReleaseHoldRequest,
    ReleaseHoldResponse,
    SearchAvailabilityRequest,
    SearchAvailabilityResponse,
)
from src.modules.mocks.mock_booking import (
    HOLD_TTL,
    BookingOption,
    MockBookingGateway,
    mock_booking_gateway,
)
from src.modules.trip.trip_service import TripService
from src.shared.trip_state_dto import TripState


def _planned_cost(state: TripState) -> int:
    itinerary_cost = 0
    if state.itinerary is not None:
        validation = state.itinerary.get("validation")
        summary = validation.get("summary") if isinstance(validation, dict) else None
        amount = summary.get("total_cost_vnd") if isinstance(summary, dict) else None
        if type(amount) is not int or amount < 0:
            raise HTTPException(409, "Itinerary cost is unavailable; refresh the trip")
        itinerary_cost = amount
    return itinerary_cost + sum(
        item["price_vnd"] for item in state.bookings if item.get("status") == "confirmed"
    )


def _budget(state: TripState, planned: int) -> tuple[int | None, bool]:
    limit = state.profile.budget_vnd.total if state.profile is not None else None
    return (max(0, limit - planned), planned > limit) if limit is not None else (None, False)


class BookingService:
    def __init__(
        self,
        db: AsyncSession | None = None,
        trips: TripService | None = None,
        gateway: MockBookingGateway | None = None,
    ) -> None:
        self.db = db
        self.trips = trips or (TripService(db) if db is not None else None)
        self.gateway = gateway or mock_booking_gateway

    def _session(self) -> AsyncSession:
        if self.db is None:
            raise RuntimeError("BookingService requires an active database session")
        return self.db

    def _trip_service(self) -> TripService:
        if self.trips is None:
            raise RuntimeError("BookingService requires an active TripService")
        return self.trips

    async def _locked_trip(self, user_id: str, trip_id: uuid.UUID) -> TripStateModel:
        trip = await self._session().scalar(
            select(TripStateModel)
            .where(
                TripStateModel.trip_id == trip_id,
                TripStateModel.user_id == user_id,
                TripStateModel.deleted_at.is_(None),
                TripStateModel.expires_at > func.now(),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if trip is None:
            raise HTTPException(404, "Trip not found")
        if trip.destination_id is None:
            raise HTTPException(409, "Trip has no destination yet")
        return trip

    @staticmethod
    def _state(trip: TripStateModel) -> TripState:
        return TripState.model_validate(dict(trip.state_json or {}))

    @staticmethod
    def _destination(trip: TripStateModel) -> str:
        if trip.destination_id is None:
            raise HTTPException(409, "Trip has no destination yet")
        return trip.destination_id

    @staticmethod
    def _hold(state: TripState, hold_id: str) -> dict[str, Any]:
        hold = next((h for h in state.booking_holds if h["hold_id"] == hold_id), None)
        if hold is None:
            raise HTTPException(404, "Booking hold not found for this trip")
        if datetime.fromisoformat(hold["expires_at"]) <= datetime.now(UTC):
            raise HTTPException(409, "Booking hold expired; create a new hold")
        return hold

    @staticmethod
    def _booking(state: TripState, booking_id: str) -> dict[str, Any]:
        booking = next((b for b in state.bookings if b.get("booking_id") == booking_id), None)
        if booking is None:
            raise HTTPException(404, "Booking record not found for this trip")
        return booking

    @staticmethod
    def _operation(
        state: TripState, action: str, key: str, target: str, approval_id: uuid.UUID
    ) -> BookingRecordResponse | None:
        operation = next((op for op in state.booking_operations if op["key"] == key), None)
        if operation is None:
            return None
        if (operation["action"], operation["target"], operation["approval_id"]) != (
            action,
            target,
            str(approval_id),
        ):
            raise HTTPException(409, "Idempotency key was already used for another booking action")
        return BookingRecordResponse.model_validate(operation["response"])

    @staticmethod
    def _price_changed(current: int, previous: int) -> PriceChanged:
        if current > previous:
            return "increased"
        if current < previous:
            return "decreased"
        return "none"

    def _option(self, destination_id: str) -> BookingOption:
        try:
            return self.gateway.search_availability(destination_id)[0]
        except ToolError as error:
            raise HTTPException(
                404 if error.code == "not_found" else 503, "Booking option unavailable"
            ) from None

    def _hold_response(
        self,
        trip_id: uuid.UUID,
        destination_id: str,
        state: TripState,
        hold: dict[str, Any],
        option: BookingOption,
        previous_price: int | None = None,
    ) -> HoldBookingResponse:
        planned = _planned_cost(state) + hold["price_vnd"]
        remaining, over_budget = _budget(state, planned)
        return HoldBookingResponse(
            trip_id=trip_id,
            destination_id=destination_id,
            hold_id=hold["hold_id"],
            option_id=hold["option_id"],
            price_vnd=hold["price_vnd"],
            cancellation_policy=option.cancellation_policy,
            total_planned_cost_vnd=planned,
            budget_remaining_vnd=remaining,
            over_budget=over_budget,
            price_changed=self._price_changed(
                hold["price_vnd"] if previous_price is not None else option.price_vnd,
                previous_price if previous_price is not None else hold["price_vnd"],
            ),
            expires_at=datetime.fromisoformat(hold["expires_at"]),
        )

    async def booking_history(self, user_id: str, trip_id: uuid.UUID) -> BookingHistoryResponse:
        trip = await self._trip_service().get_trip(user_id, trip_id)
        destination_id = self._destination(trip)
        state = self._state(trip)
        planned = _planned_cost(state)
        remaining, over_budget = _budget(state, planned)
        items = [
            BookingRecordResponse(
                trip_id=trip_id,
                destination_id=destination_id,
                booking_id=booking["booking_id"],
                hold_id=booking["hold_id"],
                status=booking["status"],
                price_vnd=booking["price_vnd"],
                total_planned_cost_vnd=planned,
                budget_remaining_vnd=remaining,
                over_budget=over_budget,
            )
            for booking in state.bookings
            if "booking_id" in booking
        ]
        await self._session().rollback()
        return BookingHistoryResponse(trip_id=trip_id, destination_id=destination_id, items=items)

    async def search_availability(
        self, user_id: str, trip_id: uuid.UUID, body: SearchAvailabilityRequest
    ) -> SearchAvailabilityResponse:
        del body
        trip = await self._trip_service().get_trip(user_id, trip_id)
        if trip.destination_id is None:
            raise HTTPException(409, "Trip has no destination yet")
        destination_id = trip.destination_id
        state = self._state(trip)
        planned = _planned_cost(state)
        remaining, _ = _budget(state, planned)
        option = self._option(destination_id)
        await self._session().rollback()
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
            ],
            total_planned_cost_vnd=planned,
            budget_remaining_vnd=remaining,
        )

    async def hold_booking(
        self, user_id: str, trip_id: uuid.UUID, body: HoldBookingRequest
    ) -> HoldBookingResponse:
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            destination_id = self._destination(trip)
            option = self._option(destination_id)
            if body.option_id != option.option_id:
                raise HTTPException(422, "Booking option is invalid")
            hold = next(
                (h for h in state.booking_holds if h["idempotency_key"] == body.idempotency_key),
                None,
            )
            if hold is not None:
                if hold["option_id"] != body.option_id:
                    raise HTTPException(409, "Idempotency key was already used for another hold")
                self._hold(state, hold["hold_id"])
            else:
                hold = {
                    "hold_id": f"hold:{option.option_id}:{uuid.uuid4().hex[:8]}",
                    "option_id": option.option_id,
                    "price_vnd": option.price_vnd,
                    "expires_at": (datetime.now(UTC) + HOLD_TTL).isoformat(),
                    "idempotency_key": body.idempotency_key,
                }
                state = state.model_copy(update={"booking_holds": [*state.booking_holds, hold]})
                await self._save(user_id, trip, state)
            response = self._hold_response(trip_id, destination_id, state, hold, option)
            await self._session().commit()
            return response
        except Exception:
            await self._session().rollback()
            raise

    async def refresh_hold(
        self, user_id: str, trip_id: uuid.UUID, body: RefreshHoldRequest
    ) -> HoldBookingResponse:
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            hold = self._hold(state, body.hold_id)
            destination_id = self._destination(trip)
            option = self._option(destination_id)
            previous = hold["price_vnd"]
            if previous != option.price_vnd:
                updated = {**hold, "price_vnd": option.price_vnd}
                state = state.model_copy(
                    update={
                        "booking_holds": [
                            updated if h["hold_id"] == body.hold_id else h
                            for h in state.booking_holds
                        ]
                    }
                )
                hold = updated
                await self._save(user_id, trip, state)
            response = self._hold_response(
                trip_id, destination_id, state, hold, option, previous_price=previous
            )
            await self._session().commit()
            return response
        except Exception:
            await self._session().rollback()
            raise

    async def release_hold(
        self, user_id: str, trip_id: uuid.UUID, body: ReleaseHoldRequest
    ) -> ReleaseHoldResponse:
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            destination_id = self._destination(trip)
            hold = next((h for h in state.booking_holds if h["hold_id"] == body.hold_id), None)
            if hold is None:
                raise HTTPException(404, "Booking hold not found for this trip")
            remaining_holds = [h for h in state.booking_holds if h["hold_id"] != body.hold_id]
            state = state.model_copy(update={"booking_holds": remaining_holds})
            await self._save(user_id, trip, state)
            await self._session().commit()
            return ReleaseHoldResponse(
                trip_id=trip_id,
                destination_id=destination_id,
                hold_id=body.hold_id,
                released=True,
            )
        except Exception:
            await self._session().rollback()
            raise

    async def issue_approval(
        self, user_id: str, trip_id: uuid.UUID, body: IssueApprovalRequest
    ) -> ApprovalResponse:
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            if body.action == "confirm":
                if body.hold_id is None or body.booking_id is not None:
                    raise HTTPException(422, "A hold_id is required to confirm")
                hold = self._hold(state, body.hold_id)
                if hold["price_vnd"] != self._option(self._destination(trip)).price_vnd:
                    raise HTTPException(
                        409, "Price changed; POST /booking/refresh-hold and review the new quote"
                    )
                price = hold["price_vnd"]
                total = _planned_cost(state) + price
                if body.displayed_total_planned_cost_vnd is None:
                    raise HTTPException(422, "Displayed total planned cost is required")
                if total != body.displayed_total_planned_cost_vnd:
                    raise HTTPException(409, "Trip cost changed; review the hold and approve again")
            else:
                if body.booking_id is None or body.hold_id is not None:
                    raise HTTPException(422, "A booking_id is required to cancel")
                booking = self._booking(state, body.booking_id)
                if booking["status"] != "confirmed":
                    raise HTTPException(409, "Booking is no longer confirmed")
                price = booking["price_vnd"]
                total = _planned_cost(state)
                if (
                    body.displayed_total_planned_cost_vnd is not None
                    and body.displayed_total_planned_cost_vnd != total
                ):
                    raise HTTPException(
                        409, "Trip cost changed; review the booking and approve again"
                    )
            if price != body.displayed_price_vnd:
                raise HTTPException(409, "Booking price changed; review the quote")
            approval = await self._trip_service().create_approval(
                user_id,
                trip_id,
                action=body.action,
                displayed_price_vnd=price,
                idempotency_key=body.idempotency_key,
                hold_id=body.hold_id,
                booking_id=body.booking_id,
                commit=False,
            )
            ref = str(approval.approval_id)
            saved_total = state.booking_approvals.get(ref)
            if saved_total is not None and saved_total != total:
                raise HTTPException(409, "Approval is stale; request a new approval")
            if saved_total is None:
                state = state.model_copy(
                    update={"booking_approvals": {**state.booking_approvals, ref: total}}
                )
                await self._save(user_id, trip, state)
            await self._session().commit()
            return ApprovalResponse(
                approval_id=approval.approval_id,
                action=body.action,
                hold_id=approval.hold_id,
                booking_id=approval.booking_id,
                displayed_price_vnd=price,
                displayed_total_planned_cost_vnd=total,
                expires_at=approval.expires_at,
            )
        except Exception:
            await self._session().rollback()
            raise

    async def confirm_booking(
        self, user_id: str, trip_id: uuid.UUID, body: ConfirmBookingRequest
    ) -> BookingRecordResponse:
        approval_context = None
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            cached = self._operation(
                state, "confirm", body.idempotency_key, body.hold_id, body.approval_id
            )
            if cached is not None:
                await self._session().rollback()
                return cached
            hold = self._hold(state, body.hold_id)
            approval_context = AuthenticatedRunContext(
                user_id=user_id,
                trip_id=trip_id,
                destination_id=trip.destination_id,
                feature="booking",
            )
            if hold["price_vnd"] != self._option(self._destination(trip)).price_vnd:
                raise HTTPException(
                    409, "Price changed; POST /booking/refresh-hold and approve again"
                )
            total = _planned_cost(state) + hold["price_vnd"]
            if state.booking_approvals.get(str(body.approval_id)) != total:
                raise HTTPException(409, "Trip cost changed; review the hold and approve again")
            await self._trip_service().consume_approval(
                user_id,
                trip_id,
                body.approval_id,
                action="confirm",
                current_price_vnd=hold["price_vnd"],
                hold_id=body.hold_id,
                commit=False,
            )
            approval_context = None
            booking_id = body.hold_id.replace("hold:", "booking:", 1)
            if any(b.get("booking_id") == booking_id for b in state.bookings):
                raise HTTPException(409, "Booking was already confirmed")
            booking = {
                "booking_id": booking_id,
                "hold_id": body.hold_id,
                "price_vnd": hold["price_vnd"],
                "status": "confirmed",
                "synthetic": True,
            }
            state = state.model_copy(update={"bookings": [*state.bookings, booking]})
            return await self._persist(
                user_id, trip, state, booking, "confirm", body.idempotency_key, body.approval_id
            )
        except Exception as exc:
            await self._session().rollback()
            if approval_context and isinstance(exc, HTTPException) and exc.status_code == 409:
                await self._record_approval_denial(approval_context, "confirm")
            raise

    async def cancel_booking(
        self, user_id: str, trip_id: uuid.UUID, body: CancelBookingRequest
    ) -> BookingRecordResponse:
        approval_context = None
        try:
            trip = await self._locked_trip(user_id, trip_id)
            state = self._state(trip)
            cached = self._operation(
                state, "cancel", body.idempotency_key, body.booking_id, body.approval_id
            )
            if cached is not None:
                await self._session().rollback()
                return cached
            previous = self._booking(state, body.booking_id)
            if previous["status"] != "confirmed":
                raise HTTPException(409, "Booking is no longer confirmed")
            approval_context = AuthenticatedRunContext(
                user_id=user_id,
                trip_id=trip_id,
                destination_id=trip.destination_id,
                feature="booking",
            )
            if state.booking_approvals.get(str(body.approval_id)) != _planned_cost(state):
                raise HTTPException(409, "Trip cost changed; review the booking and approve again")
            await self._trip_service().consume_approval(
                user_id,
                trip_id,
                body.approval_id,
                action="cancel",
                current_price_vnd=previous["price_vnd"],
                booking_id=body.booking_id,
                commit=False,
            )
            approval_context = None
            booking = {**previous, "status": "cancelled"}
            state = state.model_copy(
                update={
                    "bookings": [
                        booking if b.get("booking_id") == body.booking_id else b
                        for b in state.bookings
                    ]
                }
            )
            return await self._persist(
                user_id, trip, state, booking, "cancel", body.idempotency_key, body.approval_id
            )
        except Exception as exc:
            await self._session().rollback()
            if approval_context and isinstance(exc, HTTPException) and exc.status_code == 409:
                await self._record_approval_denial(approval_context, "cancel")
            raise

    async def _record_approval_denial(self, context: AuthenticatedRunContext, action: str) -> None:
        # Persist the denial after rolling back the rejected booking transaction.
        try:
            await TraceRecorder(
                context, DatabaseTraceSink(self._session(), context.user_id)
            ).record(
                node="approval",
                event_type="guardrail",
                started=perf_counter(),
                status="error",
                metadata={
                    "action": action,
                    "decision": "denied",
                    "rule": "mock_booking",
                    "code": "approval_required",
                },
            )
            await self._session().commit()
        except Exception:
            await self._session().rollback()
            logging.getLogger(__name__).warning("Failed to record booking approval denial")

    async def _save(self, user_id: str, trip: TripStateModel, state: TripState) -> None:
        await self._trip_service().update_trip_state(
            user_id,
            trip.trip_id,
            expected_version=trip.version,
            state_json=state.model_dump(mode="json"),
            commit=False,
        )

    async def _persist(
        self,
        user_id: str,
        trip: TripStateModel,
        state: TripState,
        booking: dict[str, Any],
        action: str,
        key: str,
        approval_id: uuid.UUID,
    ) -> BookingRecordResponse:
        planned = _planned_cost(state)
        remaining, over_budget = _budget(state, planned)
        response = BookingRecordResponse(
            trip_id=trip.trip_id,
            destination_id=self._destination(trip),
            booking_id=booking["booking_id"],
            hold_id=booking["hold_id"],
            status=booking["status"],
            price_vnd=booking["price_vnd"],
            total_planned_cost_vnd=planned,
            budget_remaining_vnd=remaining,
            over_budget=over_budget,
        )
        state = state.model_copy(
            update={
                "booking_operations": [
                    *state.booking_operations,
                    {
                        "action": action,
                        "key": key,
                        "target": booking["hold_id"]
                        if action == "confirm"
                        else booking["booking_id"],
                        "approval_id": str(approval_id),
                        "response": response.model_dump(mode="json"),
                    },
                ]
            }
        )
        await self._save(user_id, trip, state)
        context = AuthenticatedRunContext(
            user_id=user_id,
            trip_id=trip.trip_id,
            destination_id=trip.destination_id,
            feature="booking",
        )
        events: list[TraceEvent] = []

        async def buffer(event: TraceEvent) -> None:
            events.append(event)

        await TraceRecorder(context, buffer).record(
            node="approval",
            event_type="approval_decision",
            started=perf_counter(),
            status="success",
            metadata={"action": booking["status"], "rule": "mock_booking"},
        )
        sink = DatabaseTraceSink(self._session(), user_id)
        for event in events:
            await sink(event)
        await self._session().commit()
        return response
