"""PS2.3.5 integration tests: booking service and routes against the isolated schema.

Covers idempotency, replay, cross-user, changed price and missing approval for
the human approval gate on mock booking.
"""

import unittest
import uuid
from dataclasses import replace as dc_replace
from typing import Any

import httpx

from src.app import app
from src.modules.booking.booking_dto import (
    CancelBookingRequest,
    ConfirmBookingRequest,
    HoldBookingRequest,
    IssueApprovalRequest,
    SearchAvailabilityRequest,
)
from src.modules.booking.booking_service import BookingService
from src.modules.mocks.mock_booking import mock_booking_gateway
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class BookingServiceIntegrationTestCase(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"book-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"book-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

    # ------------------------------------------------------------------ helpers

    _DTO_BY_METHOD = {
        "search_availability": SearchAvailabilityRequest,
        "hold_booking": HoldBookingRequest,
        "issue_approval": IssueApprovalRequest,
        "confirm_booking": ConfirmBookingRequest,
        "cancel_booking": CancelBookingRequest,
    }

    async def service_call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        assert self.test_sessionmaker is not None
        dto = self._DTO_BY_METHOD.get(method)
        call_args = list(args)
        if dto is not None and call_args and isinstance(call_args[-1], dict):
            call_args[-1] = dto.model_validate(call_args[-1])
        async with self.test_sessionmaker() as session:
            return await getattr(BookingService(session), method)(*call_args, **kwargs)

    async def assert_http_error(self, status_code: int, method: str, *args: Any, **kwargs: Any):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as ctx:
            await self.service_call(method, *args, **kwargs)
        self.assertEqual(ctx.exception.status_code, status_code)
        return ctx.exception

    async def _create_trip(self, user_id: str, destination_id: str) -> Any:
        from src.modules.trip.trip_service import TripService

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            return await TripService(session).create_trip(
                user_id, destination_id=destination_id, status="planned", title="Trip"
            )

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    def bearer(self, user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.create_test_jwt(user_id)}"}

    async def full_confirm_flow(self, user_id: str, trip_id: uuid.UUID) -> Any:
        search = await self.service_call(
            "search_availability", user_id, trip_id, {"service_type": "stay"}
        )
        option = search.items[0]
        hold = await self.service_call(
            "hold_booking",
            user_id,
            trip_id,
            {"option_id": option.option_id, "idempotency_key": f"hold-{uuid.uuid4().hex[:8]}"},
        )
        approval = await self.service_call(
            "issue_approval",
            user_id,
            trip_id,
            {
                "action": "confirm",
                "hold_id": hold.hold_id,
                "displayed_price_vnd": hold.price_vnd,
                "idempotency_key": f"approve-{uuid.uuid4().hex[:8]}",
            },
        )
        return hold, approval

    # ------------------------------------------------------------------ service tests

    async def test_search_and_hold_return_price_budget_and_expiry(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        search = await self.service_call(
            "search_availability", self.user_a, trip.trip_id, {"service_type": "stay"}
        )
        self.assertEqual(len(search.items), 1)
        self.assertEqual(search.total_planned_cost_vnd, 0)

        hold = await self.service_call(
            "hold_booking",
            self.user_a,
            trip.trip_id,
            {"option_id": search.items[0].option_id, "idempotency_key": "hold-1"},
        )
        self.assertTrue(hold.hold_id.startswith("hold:"))
        self.assertEqual(hold.price_vnd, 900_000)
        self.assertIsNotNone(hold.expires_at)
        self.assertFalse(hold.over_budget)
        self.assertEqual(hold.price_changed, "none")

    async def test_hold_idempotency_returns_same_hold(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        option_id = "da-lat:stay:synthetic-001"
        first = await self.service_call(
            "hold_booking",
            self.user_a,
            trip.trip_id,
            {"option_id": option_id, "idempotency_key": "same-key"},
        )
        again = await self.service_call(
            "hold_booking",
            self.user_a,
            trip.trip_id,
            {"option_id": option_id, "idempotency_key": "same-key"},
        )
        self.assertEqual(first.hold_id, again.hold_id)
        self.assertEqual(first.expires_at, again.expires_at)

    async def test_confirm_requires_approval_and_rejects_wrong_price(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)

        # Missing approval: confirm without issuing one first.
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": uuid.uuid4(),
                "idempotency_key": "no-approval",
            },
        )

        # Changed price: issue approval at hold price, then simulate a price
        # bump on the hold.  confirm_booking passes the new hold price as
        # ``current_price_vnd`` into ``consume_approval`` which rejects the
        # stale approval → 409.
        fresh_approval = await self.service_call(
            "issue_approval",
            self.user_a,
            trip.trip_id,
            {
                "action": "confirm",
                "hold_id": hold.hold_id,
                "displayed_price_vnd": hold.price_vnd,
                "idempotency_key": "approve-price-test",
            },
        )
        # Mutate the in-memory hold so confirm sees a different price.
        raw_hold = mock_booking_gateway._holds[hold.hold_id]
        bumped = dc_replace(raw_hold, price_vnd=raw_hold.price_vnd + 100_000)
        mock_booking_gateway._holds[hold.hold_id] = bumped
        try:
            await self.assert_http_error(
                409,
                "confirm_booking",
                self.user_a,
                trip.trip_id,
                {
                    "hold_id": hold.hold_id,
                    "approval_id": fresh_approval.approval_id,
                    "idempotency_key": "changed-price",
                },
            )
        finally:
            # Restore original hold for subsequent tests.
            mock_booking_gateway._holds[hold.hold_id] = raw_hold

    async def test_confirm_with_matching_approval_persists_booking(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        booking = await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "confirm-1",
            },
        )
        self.assertEqual(booking.status, "confirmed")
        self.assertEqual(booking.price_vnd, hold.price_vnd)
        self.assertEqual(booking.total_planned_cost_vnd, hold.price_vnd)

        # Replay with the same approval: consumed → 409.
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "replay",
            },
        )

    async def test_cross_user_confirm_is_rejected(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)

        # User B cannot access User A's trip → 404 (owner isolation).
        await self.assert_http_error(
            404,
            "confirm_booking",
            self.user_b,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "cross-user-trip",
            },
        )

        # User B has own trip and own hold but tries User A's approval → 409.
        trip_b = await self._create_trip(self.user_b, "da-lat")
        hold_b, _ = await self.full_confirm_flow(self.user_b, trip_b.trip_id)
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_b,
            trip_b.trip_id,
            {
                "hold_id": hold_b.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "cross-user-approval",
            },
        )

    async def test_cancel_requires_cancel_approval_and_rejects_confirm_approval(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, _confirm = await self.full_confirm_flow(self.user_a, trip.trip_id)
        booking = await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": _confirm.approval_id,
                "idempotency_key": "confirm-2",
            },
        )
        cancel_approval = await self.service_call(
            "issue_approval",
            self.user_a,
            trip.trip_id,
            {
                "action": "cancel",
                "booking_id": booking.booking_id,
                "displayed_price_vnd": booking.price_vnd,
                "idempotency_key": f"cancel-{uuid.uuid4().hex[:8]}",
            },
        )
        cancelled = await self.service_call(
            "cancel_booking",
            self.user_a,
            trip.trip_id,
            {
                "booking_id": booking.booking_id,
                "approval_id": cancel_approval.approval_id,
                "idempotency_key": "cancel-1",
            },
        )
        self.assertEqual(cancelled.status, "cancelled")

        # A confirm approval cannot cancel (wrong action).
        await self.assert_http_error(
            409,
            "cancel_booking",
            self.user_a,
            trip.trip_id,
            {
                "booking_id": booking.booking_id,
                "approval_id": _confirm.approval_id,
                "idempotency_key": "wrong-action",
            },
        )

    # ------------------------------------------------------------------ route tests

    async def test_routes_require_jwt_and_use_error_envelope(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        async with self.client() as client:
            anonymous = await client.post(
                f"/api/trips/{trip.trip_id}/booking/search", json={"service_type": "stay"}
            )
            foreign = await client.post(
                f"/api/trips/{trip.trip_id}/booking/search",
                json={"service_type": "stay"},
                headers=self.bearer(self.user_b),
            )
        self.assertEqual(anonymous.status_code, 401)
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(set(foreign.json()), {"path", "timestamp", "detail"})

    async def test_route_confirm_flow_end_to_end(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        async with self.client() as client:
            headers = self.bearer(self.user_a)
            search = await client.post(
                f"/api/trips/{trip.trip_id}/booking/search",
                json={"service_type": "stay"},
                headers=headers,
            )
            self.assertEqual(search.status_code, 200, search.text)
            option = search.json()["items"][0]
            hold = await client.post(
                f"/api/trips/{trip.trip_id}/booking/hold",
                json={"option_id": option["option_id"], "idempotency_key": "route-hold"},
                headers=headers,
            )
            self.assertEqual(hold.status_code, 200, hold.text)
            hold_id = hold.json()["hold_id"]
            price = hold.json()["price_vnd"]

            # Confirm without approval → 409 (approval invalid/missing).
            missing = await client.post(
                f"/api/trips/{trip.trip_id}/booking/confirm",
                json={
                    "hold_id": hold_id,
                    "approval_id": str(uuid.uuid4()),
                    "idempotency_key": "route-missing",
                },
                headers=headers,
            )
            self.assertEqual(missing.status_code, 409)

            approval = await client.post(
                f"/api/trips/{trip.trip_id}/booking/approval",
                json={
                    "action": "confirm",
                    "hold_id": hold_id,
                    "displayed_price_vnd": price,
                    "idempotency_key": "route-approve",
                },
                headers=headers,
            )
            self.assertEqual(approval.status_code, 200, approval.text)
            approval_id = approval.json()["approval_id"]

            confirmed = await client.post(
                f"/api/trips/{trip.trip_id}/booking/confirm",
                json={
                    "hold_id": hold_id,
                    "approval_id": approval_id,
                    "idempotency_key": "route-confirm",
                },
                headers=headers,
            )
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            self.assertEqual(confirmed.json()["status"], "confirmed")

            # Replay → 409.
            replay = await client.post(
                f"/api/trips/{trip.trip_id}/booking/confirm",
                json={
                    "hold_id": hold_id,
                    "approval_id": approval_id,
                    "idempotency_key": "route-replay",
                },
                headers=headers,
            )
            self.assertEqual(replay.status_code, 409)

            # Cancel flow via route:
            booking_id = confirmed.json()["booking_id"]
            cancel_approval = await client.post(
                f"/api/trips/{trip.trip_id}/booking/approval",
                json={
                    "action": "cancel",
                    "booking_id": booking_id,
                    "displayed_price_vnd": price,
                    "idempotency_key": "route-cancel-approve",
                },
                headers=headers,
            )
            self.assertEqual(cancel_approval.status_code, 200, cancel_approval.text)
            cancel_approval_id = cancel_approval.json()["approval_id"]

            cancelled = await client.post(
                f"/api/trips/{trip.trip_id}/booking/cancel",
                json={
                    "booking_id": booking_id,
                    "approval_id": cancel_approval_id,
                    "idempotency_key": "route-cancel",
                },
                headers=headers,
            )
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            self.assertEqual(cancelled.json()["status"], "cancelled")

            # Cancel replay → 409
            cancel_replay = await client.post(
                f"/api/trips/{trip.trip_id}/booking/cancel",
                json={
                    "booking_id": booking_id,
                    "approval_id": cancel_approval_id,
                    "idempotency_key": "route-cancel-replay",
                },
                headers=headers,
            )
            self.assertEqual(cancel_replay.status_code, 409)


if __name__ == "__main__":
    unittest.main()
