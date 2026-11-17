"""Deterministic in-process price fixture and standalone gateway for offline tests.

The authenticated booking service persists holds, bookings and retries in trip_states.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import RLock

from src.agentic.tools.shared.contract import ToolError
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry

HOLD_TTL = timedelta(minutes=10)
OPTION_PRICE_VND = 900_000
CANCELLATION_POLICY = "Free cancellation before the synthetic hold expires"


@dataclass(frozen=True, slots=True)
class BookingOption:
    option_id: str
    name: str
    price_vnd: int
    cancellation_policy: str


@dataclass(frozen=True, slots=True)
class BookingHold:
    hold_id: str
    option_id: str
    destination_id: str
    user_id: str
    trip_id: str
    price_vnd: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class MockBooking:
    booking_id: str
    hold_id: str
    destination_id: str
    user_id: str
    trip_id: str
    price_vnd: int
    status: str


@dataclass(frozen=True, slots=True)
class BookingOperationRecord:
    booking: MockBooking
    approval_id: str
    total_planned_cost_vnd: int
    budget_remaining_vnd: int | None
    over_budget: bool


class MockBookingGateway:
    """Small deterministic mock; it never calls a real OTA or payment provider."""

    def __init__(self, registry: FixtureDestinationRegistry) -> None:
        self._registry = registry
        self._holds: dict[str, BookingHold] = {}
        self._hold_idempotency: dict[tuple[str, str, str, str], BookingHold] = {}
        self._bookings: dict[str, MockBooking] = {}
        self._confirm_idempotency: dict[tuple[str, str, str, str], BookingOperationRecord] = {}
        self._cancel_idempotency: dict[tuple[str, str, str, str], BookingOperationRecord] = {}
        self._option_prices: dict[str, int] = {}
        self._lock = RLock()

    def reset(self) -> None:
        """Drop in-memory state; tests call this between cases."""
        with self._lock:
            self._holds.clear()
            self._hold_idempotency.clear()
            self._bookings.clear()
            self._confirm_idempotency.clear()
            self._cancel_idempotency.clear()
            self._option_prices.clear()

    def set_price(self, destination_id: str, price_vnd: int) -> None:
        """Configure or simulate price changes for testing and dynamic pricing."""
        with self._lock:
            self._option_prices[destination_id] = price_vnd

    def get_option_price(self, destination_id: str) -> int:
        with self._lock:
            return self._option_prices.get(destination_id, OPTION_PRICE_VND)

    def update_hold_price(self, hold_id: str, new_price_vnd: int) -> BookingHold:
        """Update hold price when catalog/gateway price changes."""
        with self._lock:
            hold = self._holds.get(hold_id)
            if hold is None:
                raise ToolError("not_found", "mock_booking")
            updated = BookingHold(
                hold_id=hold.hold_id,
                option_id=hold.option_id,
                destination_id=hold.destination_id,
                user_id=hold.user_id,
                trip_id=hold.trip_id,
                price_vnd=new_price_vnd,
                expires_at=hold.expires_at,
            )
            self._holds[hold_id] = updated
            for k, v in list(self._hold_idempotency.items()):
                if v.hold_id == hold_id:
                    self._hold_idempotency[k] = updated
            return updated

    def get_confirm_idempotency(
        self, destination_id: str, idempotency_key: str, *, user_id: str, trip_id: str
    ) -> BookingOperationRecord | None:
        with self._lock:
            return self._confirm_idempotency.get(
                (user_id, trip_id, destination_id, idempotency_key)
            )

    def record_confirm_idempotency(
        self,
        destination_id: str,
        idempotency_key: str,
        record: BookingOperationRecord,
        *,
        user_id: str,
        trip_id: str,
    ) -> None:
        with self._lock:
            self._confirm_idempotency[(user_id, trip_id, destination_id, idempotency_key)] = record

    def get_cancel_idempotency(
        self, destination_id: str, idempotency_key: str, *, user_id: str, trip_id: str
    ) -> BookingOperationRecord | None:
        with self._lock:
            return self._cancel_idempotency.get((user_id, trip_id, destination_id, idempotency_key))

    def record_cancel_idempotency(
        self,
        destination_id: str,
        idempotency_key: str,
        record: BookingOperationRecord,
        *,
        user_id: str,
        trip_id: str,
    ) -> None:
        with self._lock:
            self._cancel_idempotency[(user_id, trip_id, destination_id, idempotency_key)] = record

    def search_availability(self, destination_id: str) -> tuple[BookingOption, ...]:
        self._check_destination(destination_id)
        option_id = f"{destination_id}:stay:synthetic-001"
        return (
            BookingOption(
                option_id=option_id,
                name=f"Synthetic stay in {destination_id}",
                price_vnd=self.get_option_price(destination_id),
                cancellation_policy=CANCELLATION_POLICY,
            ),
        )

    def hold_booking(
        self,
        destination_id: str,
        option_id: str,
        idempotency_key: str,
        *,
        user_id: str,
        trip_id: str,
    ) -> BookingHold:
        self._check_destination(destination_id)
        if option_id != self.search_availability(destination_id)[0].option_id:
            raise ToolError("invalid_data", "mock_booking")
        if not idempotency_key.strip():
            raise ToolError("invalid_data", "mock_booking")
        now = datetime.now(UTC)
        key = (user_id, trip_id, destination_id, idempotency_key)
        with self._lock:
            existing = self._hold_idempotency.get(key)
            if existing is not None:
                if existing.option_id != option_id or existing.expires_at <= now:
                    raise ToolError("conflict", "mock_booking")
                return existing
            # Unique suffix keeps holds distinct across trips/tests while the
            # ``hold:<destination_id>:...`` prefix stays parseable.
            hold = BookingHold(
                hold_id=f"hold:{option_id}:{uuid.uuid4().hex[:8]}",
                option_id=option_id,
                destination_id=destination_id,
                user_id=user_id,
                trip_id=trip_id,
                price_vnd=self.get_option_price(destination_id),
                expires_at=now + HOLD_TTL,
            )
            self._holds[hold.hold_id] = hold
            self._hold_idempotency[key] = hold
            return hold

    def get_hold(
        self, hold_id: str, destination_id: str, *, user_id: str, trip_id: str
    ) -> BookingHold:
        with self._lock:
            hold = self._holds.get(hold_id)
            if (
                hold is None
                or hold.destination_id != destination_id
                or hold.user_id != user_id
                or hold.trip_id != trip_id
            ):
                raise ToolError("not_found", "mock_booking")
            if hold.expires_at <= datetime.now(UTC):
                raise ToolError("conflict", "mock_booking")
            return hold

    def confirm_booking(
        self,
        hold_id: str,
        destination_id: str,
        price_vnd: int,
        *,
        user_id: str,
        trip_id: str,
        idempotency_key: str | None = None,
    ) -> MockBooking:
        if price_vnd != self.search_availability(destination_id)[0].price_vnd:
            raise ToolError("conflict", "mock_booking")
        with self._lock:
            if idempotency_key is not None:
                existing_record = self._confirm_idempotency.get(
                    (user_id, trip_id, destination_id, idempotency_key)
                )
                if existing_record is not None:
                    if (
                        existing_record.booking.hold_id != hold_id
                        or existing_record.booking.price_vnd != price_vnd
                    ):
                        raise ToolError("conflict", "mock_booking")
                    return existing_record.booking
            hold = self._holds.get(hold_id)
            if (
                hold is None
                or hold.destination_id != destination_id
                or hold.user_id != user_id
                or hold.trip_id != trip_id
            ):
                raise ToolError("not_found", "mock_booking")
            if hold.expires_at <= datetime.now(UTC):
                raise ToolError("conflict", "mock_booking")
            booking_id = hold_id.replace("hold:", "booking:", 1)
            booking = self._bookings.get(booking_id)
            if booking is not None:
                raise ToolError("conflict", "mock_booking")
            if booking is None:
                booking = MockBooking(
                    booking_id=booking_id,
                    hold_id=hold_id,
                    destination_id=destination_id,
                    user_id=user_id,
                    trip_id=trip_id,
                    price_vnd=price_vnd,
                    status="confirmed",
                )
                self._bookings[booking_id] = booking
            if idempotency_key is not None:
                self._confirm_idempotency[(user_id, trip_id, destination_id, idempotency_key)] = (
                    BookingOperationRecord(
                        booking=booking,
                        approval_id="",
                        total_planned_cost_vnd=price_vnd,
                        budget_remaining_vnd=None,
                        over_budget=False,
                    )
                )
            return booking

    def get_booking(
        self, booking_id: str, destination_id: str, *, user_id: str, trip_id: str
    ) -> MockBooking:
        with self._lock:
            booking = self._bookings.get(booking_id)
            if (
                booking is None
                or booking.destination_id != destination_id
                or booking.user_id != user_id
                or booking.trip_id != trip_id
            ):
                raise ToolError("not_found", "mock_booking")
            return booking

    def cancel_booking(
        self,
        booking_id: str,
        destination_id: str,
        *,
        user_id: str,
        trip_id: str,
        idempotency_key: str | None = None,
    ) -> MockBooking:
        with self._lock:
            if idempotency_key is not None:
                existing_record = self._cancel_idempotency.get(
                    (user_id, trip_id, destination_id, idempotency_key)
                )
                if existing_record is not None:
                    if existing_record.booking.booking_id != booking_id:
                        raise ToolError("conflict", "mock_booking")
                    return existing_record.booking
            booking = self._bookings.get(booking_id)
            if (
                booking is None
                or booking.destination_id != destination_id
                or booking.user_id != user_id
                or booking.trip_id != trip_id
            ):
                raise ToolError("not_found", "mock_booking")
            if booking.status == "cancelled":
                raise ToolError("conflict", "mock_booking")
            cancelled = MockBooking(
                booking_id=booking.booking_id,
                hold_id=booking.hold_id,
                destination_id=booking.destination_id,
                user_id=user_id,
                trip_id=trip_id,
                price_vnd=booking.price_vnd,
                status="cancelled",
            )
            self._bookings[booking_id] = cancelled
            if idempotency_key is not None:
                self._cancel_idempotency[(user_id, trip_id, destination_id, idempotency_key)] = (
                    BookingOperationRecord(
                        booking=cancelled,
                        approval_id="",
                        total_planned_cost_vnd=0,
                        budget_remaining_vnd=None,
                        over_budget=False,
                    )
                )
            return cancelled

    def restore_booking(
        self,
        booking_id: str,
        expected: MockBooking,
        previous: MockBooking | None,
        *,
        idempotency_key: str | None = None,
        action: str = "confirm",
    ) -> None:
        """Undo a mock write when the database transaction cannot commit."""
        with self._lock:
            if self._bookings.get(booking_id) == expected:
                if previous is None:
                    self._bookings.pop(booking_id, None)
                else:
                    self._bookings[booking_id] = previous
            if idempotency_key is not None:
                key = (expected.user_id, expected.trip_id, expected.destination_id, idempotency_key)
                if action == "confirm":
                    self._confirm_idempotency.pop(key, None)
                else:
                    self._cancel_idempotency.pop(key, None)

    def _check_destination(self, destination_id: str) -> None:
        try:
            self._registry.get(destination_id)
        except ValueError:
            raise ToolError("not_found", "mock_booking") from None


mock_booking_gateway = MockBookingGateway(FixtureDestinationRegistry.default())
