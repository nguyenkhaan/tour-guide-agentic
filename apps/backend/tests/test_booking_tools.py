"""Unit tests for the mock booking gateway, DTOs and agent tools (offline)."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.shared.contract import ToolError
from src.modules.booking.booking_dto import (
    ConfirmBookingRequest,
    HoldBookingRequest,
    IssueApprovalRequest,
    SearchAvailabilityRequest,
)
from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry
from src.modules.mocks.mock_booking import HOLD_TTL, MockBookingGateway

SCOPE = {"user_id": "user-a", "trip_id": "trip-1"}


def _gateway() -> MockBookingGateway:
    return MockBookingGateway(FixtureDestinationRegistry.default())


class MockBookingGatewayTests(unittest.TestCase):
    def test_search_returns_one_synthetic_option(self) -> None:
        options = _gateway().search_availability("da-lat")
        self.assertEqual(len(options), 1)
        self.assertTrue(options[0].option_id.startswith("da-lat:stay:"))
        self.assertEqual(options[0].price_vnd, 900_000)

    def test_search_rejects_unknown_destination(self) -> None:
        with self.assertRaises(ToolError) as raised:
            _gateway().search_availability("hue")
        self.assertEqual(raised.exception.code, "not_found")

    def test_hold_is_idempotent_per_key_and_expires(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        first = gateway.hold_booking("da-lat", option.option_id, "key-1", **SCOPE)
        again = gateway.hold_booking("da-lat", option.option_id, "key-1", **SCOPE)
        self.assertEqual(first.hold_id, again.hold_id)
        self.assertAlmostEqual(
            (first.expires_at - datetime.now(UTC)).total_seconds(),
            HOLD_TTL.total_seconds(),
            delta=5,
        )

    def test_hold_rejects_cross_destination_option(self) -> None:
        gateway = _gateway()
        other = gateway.search_availability("nha-trang")[0]
        with self.assertRaises(ToolError) as raised:
            gateway.hold_booking("da-lat", other.option_id, "key-x", **SCOPE)
        self.assertEqual(raised.exception.code, "invalid_data")

    def test_confirm_requires_matching_price_and_unexpired_hold(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "key-2", **SCOPE)
        booking = gateway.confirm_booking(hold.hold_id, "da-lat", hold.price_vnd, **SCOPE)
        self.assertEqual(booking.status, "confirmed")
        self.assertTrue(booking.booking_id.startswith("booking:"))
        with self.assertRaises(ToolError):
            gateway.confirm_booking(hold.hold_id, "da-lat", hold.price_vnd + 1, **SCOPE)

    def test_expired_hold_cannot_be_confirmed(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "key-3", **SCOPE)
        gateway._holds[hold.hold_id] = replace(
            hold, expires_at=datetime.now(UTC) - timedelta(minutes=1)
        )
        with self.assertRaises(ToolError) as raised:
            gateway.get_hold(hold.hold_id, "da-lat", **SCOPE)
        self.assertEqual(raised.exception.code, "conflict")

    def test_cancel_rejects_replay(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "key-4", **SCOPE)
        booking = gateway.confirm_booking(hold.hold_id, "da-lat", hold.price_vnd, **SCOPE)
        first = gateway.cancel_booking(booking.booking_id, "da-lat", **SCOPE)
        self.assertEqual(first.status, "cancelled")
        with self.assertRaises(ToolError) as raised:
            gateway.cancel_booking(booking.booking_id, "da-lat", **SCOPE)
        self.assertEqual(raised.exception.code, "conflict")

    def test_cross_user_and_trip_cannot_access_booking(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "shared-key", **SCOPE)
        another = gateway.hold_booking(
            "da-lat", option.option_id, "shared-key", user_id="user-b", trip_id="trip-1"
        )
        self.assertNotEqual(hold.hold_id, another.hold_id)
        for other_scope in (
            {"user_id": "user-b", "trip_id": "trip-1"},
            {"user_id": "user-a", "trip_id": "trip-2"},
        ):
            with self.assertRaises(ToolError) as raised:
                gateway.get_hold(hold.hold_id, "da-lat", **other_scope)
            self.assertEqual(raised.exception.code, "not_found")
        booking = gateway.confirm_booking(hold.hold_id, "da-lat", hold.price_vnd, **SCOPE)
        with self.assertRaises(ToolError):
            gateway.cancel_booking(booking.booking_id, "da-lat", user_id="user-b", trip_id="trip-1")
        self.assertEqual(
            gateway.get_booking(booking.booking_id, "da-lat", **SCOPE).status, "confirmed"
        )

    def test_restore_booking_undoes_cancel_or_confirm(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "key-rollback", **SCOPE)
        confirmed = gateway.confirm_booking(hold.hold_id, "da-lat", hold.price_vnd, **SCOPE)
        cancelled = gateway.cancel_booking(confirmed.booking_id, "da-lat", **SCOPE)
        gateway.restore_booking(confirmed.booking_id, cancelled, confirmed)
        self.assertEqual(gateway.get_booking(confirmed.booking_id, "da-lat", **SCOPE), confirmed)
        gateway.restore_booking(confirmed.booking_id, confirmed, None)
        with self.assertRaises(ToolError):
            gateway.get_booking(confirmed.booking_id, "da-lat", **SCOPE)

    def test_price_change_via_gateway(self) -> None:
        gateway = _gateway()
        gateway.set_price("da-lat", 1_200_000)
        options = gateway.search_availability("da-lat")
        self.assertEqual(options[0].price_vnd, 1_200_000)
        hold = gateway.hold_booking("da-lat", options[0].option_id, "price-key", **SCOPE)
        self.assertEqual(hold.price_vnd, 1_200_000)

        updated_hold = gateway.update_hold_price(hold.hold_id, 1_350_000)
        self.assertEqual(updated_hold.price_vnd, 1_350_000)
        self.assertEqual(gateway.get_hold(hold.hold_id, "da-lat", **SCOPE).price_vnd, 1_350_000)

    def test_confirm_and_cancel_idempotency_on_gateway(self) -> None:
        gateway = _gateway()
        option = gateway.search_availability("da-lat")[0]
        hold = gateway.hold_booking("da-lat", option.option_id, "hold-idemp", **SCOPE)
        booking1 = gateway.confirm_booking(
            hold.hold_id, "da-lat", hold.price_vnd, idempotency_key="conf-key-1", **SCOPE
        )
        # Repeating same confirm idempotency key returns same MockBooking
        booking2 = gateway.confirm_booking(
            hold.hold_id, "da-lat", hold.price_vnd, idempotency_key="conf-key-1", **SCOPE
        )
        self.assertEqual(booking1.booking_id, booking2.booking_id)

        # Repeating cancel idempotency key returns same MockBooking
        cancelled1 = gateway.cancel_booking(
            booking1.booking_id, "da-lat", idempotency_key="canc-key-1", **SCOPE
        )
        cancelled2 = gateway.cancel_booking(
            booking1.booking_id, "da-lat", idempotency_key="canc-key-1", **SCOPE
        )
        self.assertEqual(cancelled1.status, "cancelled")
        self.assertEqual(cancelled2.status, "cancelled")
        self.assertEqual(cancelled1.booking_id, cancelled2.booking_id)


class BookingDtoTests(unittest.TestCase):
    def test_confirm_requires_uuid_approval(self) -> None:
        with self.assertRaises(ValidationError):
            ConfirmBookingRequest(hold_id="hold:x", approval_id="not-a-uuid", idempotency_key="k")

    def test_requests_forbid_owner_fields(self) -> None:
        with self.assertRaises(ValidationError):
            HoldBookingRequest(option_id="o", idempotency_key="k", user_id="evil")  # type: ignore[call-arg]
        with self.assertRaises(ValidationError):
            IssueApprovalRequest(
                action="confirm",
                hold_id="h",
                displayed_price_vnd=1,
                idempotency_key="k",
                trip_id=str(uuid4()),  # type: ignore[call-arg]
            )

    def test_issue_approval_defaults(self) -> None:
        body = IssueApprovalRequest(
            action="confirm", hold_id="h", displayed_price_vnd=900_000, idempotency_key="k"
        )
        self.assertEqual(body.action, "confirm")
        self.assertIsNone(body.booking_id)

    def test_search_default_service_type_is_stay(self) -> None:
        self.assertEqual(SearchAvailabilityRequest().service_type, "stay")
        with self.assertRaises(ValidationError):
            SearchAvailabilityRequest(service_type="flight")  # type: ignore[arg-type]


class _FakeBookingService:
    def __init__(self) -> None:
        from src.modules.booking.booking_dto import (
            ApprovalResponse,
            BookingRecordResponse,
            HoldBookingResponse,
            SearchAvailabilityResponse,
        )

        self._dto = (
            ApprovalResponse,
            BookingRecordResponse,
            HoldBookingResponse,
            SearchAvailabilityResponse,
        )

    async def search_availability(self, user_id, trip_id, body):
        from src.modules.booking.booking_dto import (
            BookingOptionResponse,
            SearchAvailabilityResponse,
        )

        return SearchAvailabilityResponse(
            trip_id=trip_id,
            destination_id="da-lat",
            items=[
                BookingOptionResponse(
                    option_id="da-lat:stay:synthetic-001",
                    name="Synthetic stay",
                    price_vnd=900_000,
                    cancellation_policy="Free",
                )
            ],
        )

    async def hold_booking(self, user_id, trip_id, body):
        from src.modules.booking.booking_dto import HoldBookingResponse
        from src.modules.mocks.mock_booking import HOLD_TTL

        return HoldBookingResponse(
            trip_id=trip_id,
            destination_id="da-lat",
            hold_id=f"hold:{body.option_id}",
            option_id=body.option_id,
            price_vnd=900_000,
            cancellation_policy="Free",
            total_planned_cost_vnd=0,
            budget_remaining_vnd=None,
            over_budget=False,
            price_changed="none",
            expires_at=datetime.now(UTC) + HOLD_TTL,
        )

    async def confirm_booking(self, user_id, trip_id, body):
        raise AssertionError("confirm must not run without a server approval")

    async def cancel_booking(self, user_id, trip_id, body):
        raise AssertionError("cancel must not run without a server approval")


class BookingToolSetTests(unittest.IsolatedAsyncioTestCase):
    def _context(self) -> AuthenticatedRunContext:
        return AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")

    def _tools(self, service=None, approval=None):
        tools = BookingToolSet(
            service or _FakeBookingService(), self._context(), approval
        ).for_context()
        return {tool.name: tool for tool in tools}

    async def test_tool_schemas_never_expose_approval_or_identity(self) -> None:
        tools = self._tools()
        for name in ("search_availability", "hold_booking", "confirm_booking", "cancel_booking"):
            self.assertIn(name, tools)
            schema = tools[name].args_schema.model_json_schema()
            self.assertNotIn("approval_id", schema)
            self.assertNotIn("user_id", schema)
            self.assertNotIn("trip_id", schema)

    async def test_confirm_without_server_approval_is_refused(self) -> None:
        tools = self._tools()
        with self.assertRaises(ToolError) as raised:
            await tools["confirm_booking"].ainvoke({"hold_id": "hold:x", "idempotency_key": "k"})
        self.assertEqual(raised.exception.code, "approval_required")

    async def test_service_http_errors_become_safe_tool_errors(self) -> None:
        async def approval(action):
            return uuid4()

        operations = {
            "search_availability": {},
            "hold_booking": {"option_id": "option:x", "idempotency_key": "k"},
            "confirm_booking": {"hold_id": "hold:x", "idempotency_key": "k"},
            "cancel_booking": {"booking_id": "booking:x", "idempotency_key": "k"},
        }
        errors = {
            401: "permission_denied",
            403: "permission_denied",
            404: "not_found",
            409: "conflict",
            422: "invalid_data",
            500: "unavailable",
            503: "unavailable",
        }
        for name, arguments in operations.items():
            for status, code in errors.items():
                with self.subTest(tool=name, status=status):
                    service = _FakeBookingService()
                    setattr(
                        service,
                        name,
                        AsyncMock(side_effect=HTTPException(status, "synthetic private detail")),
                    )
                    tool = self._tools(service, approval)[name]
                    with self.assertRaises(ToolError) as raised:
                        await tool.ainvoke(arguments)
                    self.assertEqual(raised.exception.code, code)
                    self.assertEqual(raised.exception.source, "mock_booking")
                    self.assertNotIn("synthetic private detail", str(raised.exception))

    async def test_search_and_hold_work(self) -> None:
        tools = self._tools()
        found = await tools["search_availability"].ainvoke({})
        self.assertEqual(found.destination_id, "da-lat")
        hold = await tools["hold_booking"].ainvoke(
            {"option_id": "da-lat:stay:synthetic-001", "idempotency_key": "k"}
        )
        self.assertEqual(hold.status, "held")

    async def test_toolset_requires_trip_context(self) -> None:
        context = AuthenticatedRunContext(user_id="user-a", trip_id=None, destination_id="da-lat")
        with self.assertRaises(ToolError):
            BookingToolSet(_FakeBookingService(), context).for_context()


if __name__ == "__main__":
    unittest.main()
