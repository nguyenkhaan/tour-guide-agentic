"""Deterministic in-process booking mock used by the HTTP booking service."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock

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


class MockBookingGateway:
    """Small deterministic mock; it never calls a real OTA or payment provider."""

    def __init__(self, registry: FixtureDestinationRegistry) -> None:
        self._registry = registry
        self._holds: dict[str, BookingHold] = {}
        self._hold_idempotency: dict[tuple[str, str, str, str], BookingHold] = {}
        self._bookings: dict[str, MockBooking] = {}
        self._lock = Lock()

    def reset(self) -> None:
        """Drop in-memory state; tests call this between cases."""
        with self._lock:
            self._holds.clear()
            self._hold_idempotency.clear()
            self._bookings.clear()

    def search_availability(self, destination_id: str) -> tuple[BookingOption, ...]:
        self._check_destination(destination_id)
        option_id = f"{destination_id}:stay:synthetic-001"
        return (
            BookingOption(
                option_id=option_id,
                name=f"Synthetic stay in {destination_id}",
                price_vnd=OPTION_PRICE_VND,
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
                price_vnd=OPTION_PRICE_VND,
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
        self, hold_id: str, destination_id: str, price_vnd: int, *, user_id: str, trip_id: str
    ) -> MockBooking:
        if price_vnd != self.search_availability(destination_id)[0].price_vnd:
            raise ToolError("conflict", "mock_booking")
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
            return cancelled

    def restore_booking(
        self, booking_id: str, expected: MockBooking, previous: MockBooking | None
    ) -> None:
        """Undo a mock write when the database transaction cannot commit."""
        with self._lock:
            if self._bookings.get(booking_id) == expected:
                if previous is None:
                    self._bookings.pop(booking_id, None)
                else:
                    self._bookings[booking_id] = previous

    def _check_destination(self, destination_id: str) -> None:
        try:
            self._registry.get(destination_id)
        except ValueError:
            raise ToolError("not_found", "mock_booking") from None


mock_booking_gateway = MockBookingGateway(FixtureDestinationRegistry.default())
