"""D-27: deterministic trip context for the trip companion agent."""

import json
import unittest
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from src.agentic.tools.get_trip_context.contract import TripContextOutput
from src.agentic.workflows.trip_companion.context import build_companion_context
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DAY1 = date(2026, 12, 1)
DAY2 = date(2026, 12, 2)


def _slot(slot_id: str, poi: str, start: str, end: str, note: str | None = None) -> SlotDTO:
    return SlotDTO(
        slot_id=slot_id,
        poi_id=f"da-lat:poi:{poi}",
        poi_name=f"POI {poi}",
        destination_id="da-lat",
        start_time=time.fromisoformat(start),
        end_time=time.fromisoformat(end),
        cost_source="data/destinations/da-lat/pois.yaml",
        note=note,
    )


def _trip(completed: tuple[str, ...] = ()) -> TripContextOutput:
    profile = TripProfile(
        destination_id="da-lat",
        start_date=DAY1,
        end_date=DAY2,
        travelers=Travelers(adults=2, mobility_notes="secret-mobility-note"),
        budget_vnd=BudgetVnd(total=5_000_000),
        interests=["nature"],
        pace="relaxed",
        transport="motorbike",
        hard_constraints=["secret-hard-constraint"],
        route="plan",
    )
    itinerary = ItineraryDTO(
        destination_id="da-lat",
        days=(
            DayPlanDTO(
                day_number=1,
                date=DAY1,
                slots=(_slot("d1-09", "001", "09:00", "10:30", note="secret-slot-note"),),
            ),
            DayPlanDTO(
                day_number=2,
                date=DAY2,
                slots=(
                    _slot("d2-08", "002", "08:00", "09:30"),
                    _slot("d2-10", "003", "10:00", "11:30"),
                    _slot("d2-13", "004", "13:00", "15:00"),
                ),
            ),
        ),
    )
    return TripContextOutput(
        destination_id="da-lat",
        profile=profile,
        itinerary=itinerary,
        completed_slot_ids=completed,
    )


def _at(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=TZ)


class CompanionContextTests(unittest.TestCase):
    def test_next_slot_skips_completed_and_past(self) -> None:
        context = build_companion_context(
            _trip(completed=("d2-10",)), now_local=_at(DAY2, "11:45"), alerts=(), poi_names={}
        )

        self.assertEqual(context.trip_day_number, 2)
        self.assertIsNone(context.current_slot_id)
        self.assertEqual(context.next_slot_id, "d2-13")

    def test_catalog_names_do_not_expand_itinerary_scope(self):
        context = build_companion_context(
            _trip(),
            now_local=_at(DAY2, "11:45"),
            alerts=(),
            poi_names={"da-lat:poi:unrelated": "Unrelated catalog entry"},
        )
        self.assertIn("da-lat:poi:002", context.itinerary_poi_ids)
        self.assertNotIn("da-lat:poi:unrelated", context.itinerary_poi_ids)

    def test_current_slot_inside_window(self) -> None:
        context = build_companion_context(
            _trip(), now_local=_at(DAY2, "10:30"), alerts=(), poi_names={}
        )

        self.assertEqual(context.current_slot_id, "d2-10")
        self.assertEqual(context.next_slot_id, "d2-13")

    def test_outside_trip_has_no_day(self) -> None:
        context = build_companion_context(
            _trip(), now_local=_at(date(2026, 11, 30), "20:00"), alerts=(), poi_names={}
        )

        self.assertIsNone(context.trip_day_number)
        self.assertEqual(context.next_slot_id, "d1-09")
        self.assertEqual(context.slot_ids, frozenset({"d1-09", "d2-08", "d2-10", "d2-13"}))
        self.assertEqual(context.day_numbers, frozenset({1, 2}))

    def test_payload_strips_private_fields(self) -> None:
        context = build_companion_context(
            _trip(), now_local=_at(DAY1, "08:00"), alerts=(), poi_names={}
        )
        dumped = json.dumps(context.payload, ensure_ascii=False, default=str)

        for secret in (
            "secret-slot-note",
            "secret-hard-constraint",
            "secret-mobility-note",
            "pois.yaml",
        ):
            self.assertNotIn(secret, dumped)
        self.assertEqual(context.payload["next_slot_id"], "d1-09")
        self.assertEqual(context.payload["profile"]["travelers"]["adults"], 2)

    def test_alerts_passed_through(self) -> None:
        alerts = ({"alert_type": "weather", "severity": "high", "message": "Mưa lớn"},)
        context = build_companion_context(
            _trip(), now_local=_at(DAY1, "08:00"), alerts=alerts, poi_names={}
        )

        self.assertEqual(context.payload["open_alerts"], list(alerts))


if __name__ == "__main__":
    unittest.main()
