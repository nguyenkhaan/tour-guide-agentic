"""PS2.3.5 integration tests: booking service and routes against the isolated schema.

Covers idempotency, replay, cross-user, changed price and missing approval for
the human approval gate on mock booking.
"""

import unittest
import uuid
from typing import Any

import httpx

from src.app import app
from src.modules.booking.booking_dto import (
    CancelBookingRequest,
    ConfirmBookingRequest,
    HoldBookingRequest,
    HoldBookingResponse,
    IssueApprovalRequest,
    RefreshHoldRequest,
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
        "refresh_hold": RefreshHoldRequest,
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

    async def _create_trip(
        self, user_id: str, destination_id: str, budget_total: int | None = None
    ) -> Any:
        from datetime import date

        from src.modules.trip.trip_service import TripService
        from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
        from src.shared.trip_state_dto import TripState

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).create_trip(
                user_id, destination_id=destination_id, status="planned", title="Trip"
            )
            if budget_total is not None:
                profile = TripProfile(
                    destination_id=destination_id,
                    start_date=date(2026, 11, 20),
                    end_date=date(2026, 11, 22),
                    travelers=Travelers(adults=2),
                    budget_vnd=BudgetVnd(total=budget_total),
                    missing_info=[],
                    route="plan",
                )
                state = TripState(profile=profile)
                trip = await TripService(session).update_trip_state(
                    user_id,
                    trip.trip_id,
                    expected_version=trip.version,
                    state_json=state.model_dump(mode="json"),
                )
            return trip

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")

    def bearer(self, user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.create_test_jwt(user_id)}"}

    async def test_booking_history_survives_restart_and_is_owner_scoped(self):
        trip = await self._create_trip(self.user_a, "da-lat", budget_total=5_000_000)
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        confirmed = await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "history-confirm",
            },
        )
        path = f"/api/trips/{trip.trip_id}/booking"
        async with self.client() as client:
            self.assertEqual((await client.get(path)).status_code, 401)
            foreign = await client.get(path, headers=self.bearer(self.user_b))
            self.assertEqual(foreign.status_code, 404)
            response = await client.get(path, headers=self.bearer(self.user_a))
            self.assertEqual(response.status_code, 200)
            history = response.json()
            self.assertEqual(history["destination_id"], "da-lat")
            self.assertEqual(len(history["items"]), 1)
            self.assertEqual(history["items"][0]["booking_id"], confirmed.booking_id)
            self.assertEqual(history["items"][0]["status"], "confirmed")
            for private in ("approval_id", "idempotency_key", "user_id", "state_json"):
                self.assertNotIn(private, response.text)
            replay = await client.get(path, headers=self.bearer(self.user_a))
            self.assertEqual(replay.json(), history)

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
                "displayed_total_planned_cost_vnd": hold.total_planned_cost_vnd,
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
        self.assertEqual(hold.total_planned_cost_vnd, 900_000)
        self.assertIsNotNone(hold.expires_at)
        self.assertFalse(hold.over_budget)
        self.assertEqual(hold.price_changed, "none")

    async def test_hold_with_budget_reflects_planned_cost_and_remaining(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat", budget_total=800_000)
        search = await self.service_call(
            "search_availability", self.user_a, trip.trip_id, {"service_type": "stay"}
        )
        self.assertEqual(search.total_planned_cost_vnd, 0)
        self.assertEqual(search.budget_remaining_vnd, 800_000)

        hold = await self.service_call(
            "hold_booking",
            self.user_a,
            trip.trip_id,
            {"option_id": search.items[0].option_id, "idempotency_key": "hold-budget-test"},
        )
        self.assertEqual(hold.price_vnd, 900_000)
        self.assertEqual(hold.total_planned_cost_vnd, 900_000)
        self.assertEqual(hold.budget_remaining_vnd, 0)
        self.assertTrue(hold.over_budget)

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

        # A catalog price change invalidates the old approval.
        fresh_approval = await self.service_call(
            "issue_approval",
            self.user_a,
            trip.trip_id,
            {
                "action": "confirm",
                "hold_id": hold.hold_id,
                "displayed_price_vnd": hold.price_vnd,
                "displayed_total_planned_cost_vnd": hold.total_planned_cost_vnd,
                "idempotency_key": "approve-price-test",
            },
        )
        mock_booking_gateway.set_price("da-lat", hold.price_vnd + 100_000)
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
            mock_booking_gateway.reset()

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

        # Retry with the exact same idempotency_key returns identical response
        again = await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "confirm-1",
            },
        )
        self.assertEqual(again.booking_id, booking.booking_id)
        self.assertEqual(again.status, "confirmed")
        self.assertEqual(again.price_vnd, hold.price_vnd)
        self.assertEqual(again.total_planned_cost_vnd, hold.price_vnd)

        # Replay with a DIFFERENT idempotency_key: consumed approval → 409 conflict.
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

    async def test_restart_restores_hold_booking_and_idempotent_results(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat")
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        mock_booking_gateway.reset()  # Simulates another worker or process restart.
        hold_key = next(
            h["idempotency_key"]
            for h in (await self._stored_state(self.user_a, trip.trip_id)).booking_holds
            if h["hold_id"] == hold.hold_id
        )
        repeated_hold = await self.service_call(
            "hold_booking",
            self.user_a,
            trip.trip_id,
            {"option_id": hold.option_id, "idempotency_key": hold_key},
        )
        self.assertEqual(repeated_hold.hold_id, hold.hold_id)
        request = {
            "hold_id": hold.hold_id,
            "approval_id": approval.approval_id,
            "idempotency_key": "restart-confirm",
        }
        confirmed = await self.service_call("confirm_booking", self.user_a, trip.trip_id, request)
        mock_booking_gateway.reset()
        self.assertEqual(
            await self.service_call("confirm_booking", self.user_a, trip.trip_id, request),
            confirmed,
        )
        cancel_approval = await self.service_call(
            "issue_approval",
            self.user_a,
            trip.trip_id,
            {
                "action": "cancel",
                "booking_id": confirmed.booking_id,
                "displayed_price_vnd": confirmed.price_vnd,
                "idempotency_key": "restart-cancel-approval",
            },
        )
        cancel_request = {
            "booking_id": confirmed.booking_id,
            "approval_id": cancel_approval.approval_id,
            "idempotency_key": "restart-cancel",
        }
        cancelled = await self.service_call(
            "cancel_booking", self.user_a, trip.trip_id, cancel_request
        )
        mock_booking_gateway.reset()
        self.assertEqual(
            await self.service_call("cancel_booking", self.user_a, trip.trip_id, cancel_request),
            cancelled,
        )

    async def test_approval_rejects_budget_total_changed_by_another_booking(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat", budget_total=1_500_000)
        first_hold, first_approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        second_hold, second_approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": second_hold.hold_id,
                "approval_id": second_approval.approval_id,
                "idempotency_key": "second-confirm",
            },
        )
        await self.assert_http_error(
            409,
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": first_hold.hold_id,
                "approval_id": first_approval.approval_id,
                "idempotency_key": "stale-total-confirm",
            },
        )

    async def _stored_state(self, user_id: str, trip_id: uuid.UUID):
        from src.modules.trip.trip_service import TripService
        from src.shared.trip_state_dto import TripState

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            trip = await TripService(session).get_trip(user_id, trip_id)
            return TripState.model_validate(trip.state_json)

    async def test_itinerary_cost_is_included_and_actual_spend_is_preserved(self) -> None:
        from src.modules.trip.trip_service import TripService

        trip = await self._create_trip(self.user_a, "da-lat", budget_total=1_500_000)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as session:
            state = await self._stored_state(self.user_a, trip.trip_id)
            await TripService(session).update_trip_state(
                self.user_a,
                trip.trip_id,
                expected_version=trip.version,
                state_json=state.model_copy(
                    update={
                        "itinerary": {"validation": {"summary": {"total_cost_vnd": 1_000_000}}},
                        "actual_spend_vnd": 123_000,
                    }
                ).model_dump(mode="json"),
            )
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)
        self.assertEqual(hold.total_planned_cost_vnd, 1_900_000)
        self.assertTrue(hold.over_budget)
        confirmed = await self.service_call(
            "confirm_booking",
            self.user_a,
            trip.trip_id,
            {
                "hold_id": hold.hold_id,
                "approval_id": approval.approval_id,
                "idempotency_key": "itinerary-confirm",
            },
        )
        self.assertEqual(confirmed.total_planned_cost_vnd, 1_900_000)
        self.assertEqual(
            (await self._stored_state(self.user_a, trip.trip_id)).actual_spend_vnd, 123_000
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

        # Retry cancel with the exact same idempotency_key returns identical response
        cancel_again = await self.service_call(
            "cancel_booking",
            self.user_a,
            trip.trip_id,
            {
                "booking_id": booking.booking_id,
                "approval_id": cancel_approval.approval_id,
                "idempotency_key": "cancel-1",
            },
        )
        self.assertEqual(cancel_again.booking_id, cancelled.booking_id)
        self.assertEqual(cancel_again.status, "cancelled")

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

    async def test_changed_price_warning_and_reconfirm_flow(self) -> None:
        trip = await self._create_trip(self.user_a, "da-lat", budget_total=2_000_000)
        hold, approval = await self.full_confirm_flow(self.user_a, trip.trip_id)

        # Gateway price changes to 1_100_000 VND
        mock_booking_gateway.set_price("da-lat", 1_100_000)
        try:
            # Confirm with stale price fails and directs the client to refresh.
            err = await self.assert_http_error(
                409,
                "confirm_booking",
                self.user_a,
                trip.trip_id,
                {
                    "hold_id": hold.hold_id,
                    "approval_id": approval.approval_id,
                    "idempotency_key": "stale-confirm",
                },
            )
            self.assertIn("refresh-hold", err.detail)

            path = f"/api/trips/{trip.trip_id}/booking"
            body = {"hold_id": str(hold.hold_id)}
            async with self.client() as client:
                for headers, status in (({}, 401), (self.bearer(self.user_b), 404)):
                    denied = await client.post(path + "/refresh-hold", json=body, headers=headers)
                    self.assertEqual(denied.status_code, status)
                    self.assertEqual(set(denied.json()), {"path", "timestamp", "detail"})
                response = await client.post(
                    path + "/refresh-hold", json=body, headers=self.bearer(self.user_a)
                )
                self.assertEqual(response.status_code, 200)
                refreshed = HoldBookingResponse.model_validate(response.json())
            self.assertEqual(refreshed.price_vnd, 1_100_000)
            self.assertEqual(refreshed.price_changed, "increased")
            self.assertEqual(refreshed.total_planned_cost_vnd, 1_100_000)
            # Re-confirmation flow: user sees the new quote and issues a new approval.
            new_approval = await self.service_call(
                "issue_approval",
                self.user_a,
                trip.trip_id,
                {
                    "action": "confirm",
                    "hold_id": hold.hold_id,
                    "displayed_price_vnd": 1_100_000,
                    "displayed_total_planned_cost_vnd": refreshed.total_planned_cost_vnd,
                    "idempotency_key": "re-approve-key",
                },
            )
            reconfirmed = await self.service_call(
                "confirm_booking",
                self.user_a,
                trip.trip_id,
                {
                    "hold_id": hold.hold_id,
                    "approval_id": new_approval.approval_id,
                    "idempotency_key": "reconfirm-key",
                },
            )
            self.assertEqual(reconfirmed.status, "confirmed")
            self.assertEqual(reconfirmed.price_vnd, 1_100_000)
            self.assertEqual(reconfirmed.total_planned_cost_vnd, 1_100_000)
            async with self.client() as client:
                replay = await client.post(
                    path + "/confirm",
                    headers=self.bearer(self.user_a),
                    json={
                        "hold_id": str(hold.hold_id),
                        "approval_id": str(new_approval.approval_id),
                        "idempotency_key": "reconfirm-key",
                    },
                )
                self.assertEqual(replay.status_code, 200)
                self.assertEqual(replay.json()["booking_id"], str(reconfirmed.booking_id))
                history = await client.get(path, headers=self.bearer(self.user_a))
                self.assertEqual(history.status_code, 200)
                self.assertEqual(len(history.json()["items"]), 1)
        finally:
            mock_booking_gateway.reset()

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
                    "displayed_total_planned_cost_vnd": hold.json()["total_planned_cost_vnd"],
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
