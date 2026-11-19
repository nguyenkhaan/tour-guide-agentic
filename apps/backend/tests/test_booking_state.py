"""Offline checks for booking totals and durable idempotency payloads."""

import unittest
import uuid

from fastapi import HTTPException

from src.modules.booking.booking_service import BookingService, _budget, _planned_cost
from src.shared.trip_state_dto import TripState


class BookingStateTests(unittest.TestCase):
    def test_itinerary_and_confirmed_booking_are_counted_once(self) -> None:
        state = TripState(
            itinerary={"validation": {"summary": {"total_cost_vnd": 1_000_000}}},
            bookings=[
                {"price_vnd": 900_000, "status": "confirmed"},
                {"price_vnd": 300_000, "status": "cancelled"},
            ],
            actual_spend_vnd=123_000,
        )
        self.assertEqual(_planned_cost(state), 1_900_000)
        self.assertEqual(state.actual_spend_vnd, 123_000)
        self.assertEqual(_budget(state, 1_900_000), (None, False))

    def test_unknown_itinerary_cost_is_not_silently_zero(self) -> None:
        with self.assertRaises(HTTPException) as error:
            _planned_cost(TripState(itinerary={"validation": {"summary": {}}}))
        self.assertEqual(error.exception.status_code, 409)

    def test_operation_retry_returns_saved_response_and_rejects_reuse(self) -> None:
        approval = uuid.uuid4()
        trip = uuid.uuid4()
        response = {
            "trip_id": str(trip),
            "destination_id": "da-lat",
            "booking_id": "booking:one",
            "hold_id": "hold:one",
            "status": "confirmed",
            "price_vnd": 900_000,
            "total_planned_cost_vnd": 900_000,
            "budget_remaining_vnd": None,
            "over_budget": False,
        }
        state = TripState(
            booking_operations=[
                {
                    "action": "confirm",
                    "key": "retry",
                    "target": "hold:one",
                    "approval_id": str(approval),
                    "response": response,
                }
            ]
        )
        restored = TripState.model_validate(state.model_dump(mode="json"))
        self.assertEqual(
            BookingService._operation(
                restored, "confirm", "retry", "hold:one", approval
            ).model_dump(mode="json"),
            response,
        )
        with self.assertRaises(HTTPException) as error:
            BookingService._operation(restored, "confirm", "retry", "hold:other", approval)
        self.assertEqual(error.exception.status_code, 409)
