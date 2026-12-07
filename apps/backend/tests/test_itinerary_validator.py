import unittest
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from pydantic import ValidationError

from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherHour,
)
from src.services.destination_registry import REPOSITORY_ROOT
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    RuleSeverity,
    SlotDTO,
    ValidationResult,
    ValidationStatus,
    ValidationSummary,
    Violation,
)
from src.shared.itinerary_dto import (
    DayPlanDTO as ExportedDayPlanDTO,
)
from src.shared.itinerary_dto import (
    ItineraryDTO as ExportedItineraryDTO,
)
from src.shared.itinerary_dto import (
    RuleSeverity as ExportedRuleSeverity,
)
from src.shared.itinerary_dto import (
    SlotDTO as ExportedSlotDTO,
)
from src.shared.itinerary_dto import (
    ValidationResult as ExportedValidationResult,
)
from src.shared.itinerary_dto import (
    ValidationStatus as ExportedValidationStatus,
)
from src.shared.itinerary_dto import (
    ValidationSummary as ExportedValidationSummary,
)
from src.shared.itinerary_dto import (
    Violation as ExportedViolation,
)
from src.shared.trip_profile_dto import (
    BudgetVnd,
    LodgingPreference,
    Travelers,
    TripPace,
    TripProfile,
)

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


def _make_profile(
    *,
    destination_id: str = "da-lat",
    start_date: date = date(2026, 11, 16),
    end_date: date = date(2026, 11, 18),
    pace: TripPace | None = "moderate",
    budget_total: int | None = 3_000_000,
) -> TripProfile:
    return TripProfile(
        destination_id=destination_id,
        requested_destination="Đà Lạt" if destination_id == "da-lat" else "Nha Trang",
        start_date=start_date,
        end_date=end_date,
        travelers=Travelers(adults=2),
        budget_vnd=BudgetVnd(total=budget_total, includes=["stay", "food", "tickets"]),
        interests=["nature", "food"],
        pace=pace,
        lodging=LodgingPreference(mode="none"),
        language="vi",
        hard_constraints=[],
        missing_info=[],
        route="plan",
    )


def _make_slot(
    slot_id: str = "slot-1",
    *,
    poi_id: str = "da-lat:poi:001",
    destination_id: str = "da-lat",
    start_time: time = time(8, 0),
    end_time: time = time(10, 0),
    travel_minutes_from_prev: int = 0,
    walking_distance_m_from_prev: int | None = 0,
    cost_vnd: int | None = 120_000,
    cost_source: str | None = "poi_catalog",
    price_status: str = "verified",
    is_outdoor: bool = False,
    opening_hours: str | None = "Mo-Su 07:30-17:00",
    opening_hours_status: str = "verified",
    note: str | None = None,
) -> SlotDTO:
    return SlotDTO(
        slot_id=slot_id,
        poi_id=poi_id,
        destination_id=destination_id,
        start_time=start_time,
        end_time=end_time,
        travel_minutes_from_prev=travel_minutes_from_prev,
        walking_distance_m_from_prev=walking_distance_m_from_prev,
        cost_vnd=cost_vnd,
        cost_source=cost_source,
        price_status=price_status,  # type: ignore[arg-type]
        is_outdoor=is_outdoor,
        opening_hours=opening_hours,
        opening_hours_status=opening_hours_status,  # type: ignore[arg-type]
        note=note,
    )


def _make_weather(
    *,
    day_date: date = date(2026, 11, 16),
    destination_id: str = "da-lat",
    precip_by_hour: dict[int, float] | None = None,
    code_by_hour: dict[int, int] | None = None,
) -> WeatherForecastOutput:
    precip = precip_by_hour or {}
    codes = code_by_hour or {}
    hours = tuple(
        WeatherHour(
            time=datetime(day_date.year, day_date.month, day_date.day, hour, 0, tzinfo=TZ_VN),
            temperature_c=22.0,
            precipitation_mm=precip.get(hour, 0.0),
            weather_code=codes.get(hour, 1),
        )
        for hour in range(24)
    )
    return WeatherForecastOutput(
        destination_id=destination_id,
        date=day_date,
        fetched_at=datetime(2026, 11, 15, 12, 0, tzinfo=UTC),
        hours=hours,
    )


def _rules(result: ValidationResult) -> list[str]:
    return [violation.rule for violation in result.violations]


class ItineraryDtoTests(unittest.TestCase):
    def test_package_exports_match_itinerary_dtos(self) -> None:
        self.assertIs(ExportedDayPlanDTO, DayPlanDTO)
        self.assertIs(ExportedItineraryDTO, ItineraryDTO)
        self.assertIs(ExportedRuleSeverity, RuleSeverity)
        self.assertIs(ExportedSlotDTO, SlotDTO)
        self.assertIs(ExportedValidationResult, ValidationResult)
        self.assertIs(ExportedValidationStatus, ValidationStatus)
        self.assertIs(ExportedValidationSummary, ValidationSummary)
        self.assertIs(ExportedViolation, Violation)

    def test_dtos_are_frozen_and_forbid_extra_fields(self) -> None:
        slot = _make_slot()
        with self.assertRaises(ValidationError):
            slot.slot_id = "mutated"  # type: ignore[misc]
        with self.assertRaises(ValidationError):
            SlotDTO(
                slot_id="s1",
                poi_id="da-lat:poi:001",
                destination_id="da-lat",
                start_time=time(8, 0),
                end_time=time(9, 0),
                unexpected_field="nope",  # type: ignore[call-arg]
            )
        with self.assertRaises(ValidationError):
            Violation(
                rule="   ",
                severity="error",
                message="Non-empty",
            )
        with self.assertRaises(ValidationError):
            Violation(
                rule="slot_overlap",
                severity="error",
                message="   ",
            )
        with self.assertRaises(ValidationError):
            DayPlanDTO(day_number=0, date=date(2026, 11, 16), slots=())
        with self.assertRaises(ValidationError):
            SlotDTO(
                slot_id="s1",
                poi_id="da-lat:poi:001",
                destination_id="da-lat",
                start_time=time(8, 0),
                end_time=time(9, 0),
                cost_vnd=-1,
            )
        with self.assertRaises(ValidationError):
            SlotDTO(
                slot_id="s1",
                poi_id="da-lat:poi:001",
                destination_id="da-lat",
                start_time=time(8, 0),
                end_time=time(9, 0),
                travel_minutes_from_prev=-5,
            )


class TimingValidationTests(unittest.TestCase):
    def test_ac1_1_slot_overlap_flags_error_referencing_later_slot(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("slot-1", start_time=time(9, 0), end_time=time(11, 0)),
                        _make_slot(
                            "slot-2",
                            poi_id="da-lat:poi:003",
                            start_time=time(10, 30),
                            end_time=time(12, 0),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=800,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(itinerary)

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        overlap_violations = [v for v in result.violations if v.rule == "slot_overlap"]
        self.assertEqual(len(overlap_violations), 1)
        self.assertEqual(overlap_violations[0].severity, "error")
        self.assertEqual(overlap_violations[0].slot_ref, "slot-2")
        self.assertNotIn("insufficient_travel_time", _rules(result))

    def test_ac1_1_transitive_overlap_against_earlier_longer_slot(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("slot-1", start_time=time(9, 0), end_time=time(13, 0)),
                        _make_slot(
                            "slot-2",
                            poi_id="da-lat:poi:003",
                            start_time=time(10, 0),
                            end_time=time(11, 0),
                            walking_distance_m_from_prev=500,
                        ),
                        _make_slot(
                            "slot-3",
                            poi_id="da-lat:poi:005",
                            start_time=time(11, 30),
                            end_time=time(12, 30),
                            walking_distance_m_from_prev=500,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(itinerary)

        overlap_refs = [v.slot_ref for v in result.violations if v.rule == "slot_overlap"]
        self.assertEqual(overlap_refs, ["slot-2", "slot-3"])

    def test_ac1_2_insufficient_travel_time_flags_error_without_overlap(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("slot-1", start_time=time(9, 0), end_time=time(10, 0)),
                        _make_slot(
                            "slot-2",
                            poi_id="da-lat:poi:003",
                            start_time=time(10, 14),
                            end_time=time(11, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=1000,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(itinerary)

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        travel_violations = [v for v in result.violations if v.rule == "insufficient_travel_time"]
        self.assertEqual(len(travel_violations), 1)
        self.assertEqual(travel_violations[0].severity, "error")
        self.assertEqual(travel_violations[0].slot_ref, "slot-2")
        self.assertNotIn("slot_overlap", _rules(result))

    def test_ac1_3_exact_travel_time_and_zero_gap_boundaries_pass(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("slot-1", start_time=time(8, 0), end_time=time(9, 0)),
                        _make_slot(
                            "slot-2",
                            poi_id="da-lat:poi:003",
                            start_time=time(9, 15),
                            end_time=time(10, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=800,
                        ),
                        _make_slot(
                            "slot-3",
                            poi_id="da-lat:poi:005",
                            start_time=time(10, 30),
                            end_time=time(12, 0),
                            travel_minutes_from_prev=0,
                            walking_distance_m_from_prev=100,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(itinerary)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.violations, ())


class OpeningHoursValidationTests(unittest.TestCase):
    def test_ac2_1_before_open_or_after_close_flags_outside_opening_hours(self) -> None:
        for slot_id, start_t, end_t in (
            ("early-slot", time(7, 0), time(9, 0)),
            ("late-slot", time(15, 30), time(17, 1)),
        ):
            with self.subTest(slot_id=slot_id):
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot(
                                    slot_id,
                                    start_time=start_t,
                                    end_time=end_t,
                                    opening_hours="Mo-Su 07:30-17:00",
                                    opening_hours_status="verified",
                                ),
                            ),
                        ),
                    ),
                )
                result = ItineraryValidator().validate(itinerary)
                self.assertFalse(result.is_valid)
                self.assertEqual(result.status, "invalid")
                self.assertEqual(
                    [(v.rule, v.severity, v.slot_ref) for v in result.violations],
                    [("outside_opening_hours", "error", slot_id)],
                )

    def test_ac2_1_monday_closed_poi_and_multi_clause_weekday_rules(self) -> None:
        monday = date(2026, 11, 16)
        tuesday = date(2026, 11, 17)
        saturday = date(2026, 11, 21)

        closed_monday_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=monday,
                    slots=(
                        _make_slot(
                            "monday-slot",
                            start_time=time(9, 0),
                            end_time=time(11, 0),
                            opening_hours="Tu-Su 08:00-17:00",
                            opening_hours_status="verified",
                        ),
                    ),
                ),
            ),
        )
        monday_result = ItineraryValidator().validate(closed_monday_itinerary)
        self.assertFalse(monday_result.is_valid)
        self.assertEqual(_rules(monday_result), ["outside_opening_hours"])

        open_tuesday_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=tuesday,
                    slots=(
                        _make_slot(
                            "tuesday-slot",
                            start_time=time(8, 0),
                            end_time=time(17, 0),
                            opening_hours="Tu-Su 08:00-17:00",
                            opening_hours_status="verified",
                        ),
                    ),
                ),
            ),
        )
        tuesday_result = ItineraryValidator().validate(open_tuesday_itinerary)
        self.assertTrue(tuesday_result.is_valid)
        self.assertEqual(tuesday_result.status, "valid")

        split_hours_lunch_gap = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=saturday,
                    slots=(
                        _make_slot(
                            "lunch-span",
                            start_time=time(11, 0),
                            end_time=time(14, 0),
                            opening_hours="Mo-Fr 08:00-17:00; Sa-Su 09:00-11:30, 13:30-18:00",
                            opening_hours_status="verified",
                        ),
                    ),
                ),
            ),
        )
        split_result = ItineraryValidator().validate(split_hours_lunch_gap)
        self.assertFalse(split_result.is_valid)
        self.assertEqual(_rules(split_result), ["outside_opening_hours"])

    def test_ac2_1_wraparound_weekdays_overnight_explicit_off_and_24_7(self) -> None:
        monday = date(2026, 11, 16)
        wednesday = date(2026, 11, 18)
        sunday = date(2026, 11, 22)

        # Wrap-around Fr-Mo: open on Sunday, closed on Wednesday
        wrap_sunday = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=sunday,
                    slots=(
                        _make_slot(
                            "wrap-open",
                            start_time=time(9, 0),
                            end_time=time(17, 0),
                            opening_hours="Fr-Mo 09:00-17:00",
                        ),
                    ),
                ),
            ),
        )
        self.assertTrue(ItineraryValidator().validate(wrap_sunday).is_valid)

        wrap_wednesday = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=wednesday,
                    slots=(
                        _make_slot(
                            "wrap-closed",
                            start_time=time(10, 0),
                            end_time=time(12, 0),
                            opening_hours="Fr-Mo 09:00-17:00",
                        ),
                    ),
                ),
            ),
        )
        self.assertEqual(
            _rules(ItineraryValidator().validate(wrap_wednesday)), ["outside_opening_hours"]
        )

        # Explicit day off
        wednesday_off = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=wednesday,
                    slots=(
                        _make_slot(
                            "wed-off",
                            start_time=time(10, 0),
                            end_time=time(12, 0),
                            opening_hours="Mo-Su 08:00-17:00; We off",
                        ),
                    ),
                ),
            ),
        )
        self.assertEqual(
            _rules(ItineraryValidator().validate(wednesday_off)), ["outside_opening_hours"]
        )

        # Overnight hours (18:00-02:00) allow late evening and early morning slots
        overnight = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=monday,
                    slots=(
                        _make_slot(
                            "late-night",
                            start_time=time(20, 0),
                            end_time=time(23, 0),
                            opening_hours="Mo-Su 18:00-02:00",
                        ),
                    ),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=date(2026, 11, 17),
                    slots=(
                        _make_slot(
                            "after-midnight",
                            start_time=time(0, 30),
                            end_time=time(1, 45),
                            opening_hours="Mo-Su 18:00-02:00",
                        ),
                    ),
                ),
            ),
        )
        self.assertTrue(ItineraryValidator().validate(overnight).is_valid)

        # 24/7 hours allow any time on any day
        always_open = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=sunday,
                    slots=(
                        _make_slot(
                            "open-24-7",
                            start_time=time(2, 0),
                            end_time=time(5, 0),
                            opening_hours="24/7",
                        ),
                    ),
                ),
            ),
        )
        self.assertTrue(ItineraryValidator().validate(always_open).is_valid)

    def test_ac2_2_unverified_or_missing_opening_hours_emits_warning_only(self) -> None:
        cases = [
            ("none-unverified", None, "unverified"),
            ("none-even-if-verified-flag", None, "verified"),
            ("present-but-unverified", "Mo-Su 07:30-17:00", "unverified"),
            ("unparseable-text", "Call before visiting", "verified"),
        ]
        for label, hours_str, status_flag in cases:
            with self.subTest(case=label):
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot(
                                    label,
                                    start_time=time(2, 0),
                                    end_time=time(4, 0),
                                    opening_hours=hours_str,
                                    opening_hours_status=status_flag,
                                ),
                            ),
                        ),
                    ),
                )
                result = ItineraryValidator().validate(itinerary)
                self.assertTrue(result.is_valid)
                self.assertEqual(result.status, "warning")
                self.assertEqual(
                    [(v.rule, v.severity, v.slot_ref) for v in result.violations],
                    [("opening_hours_unverified", "warning", label)],
                )


class PaceAndWalkingValidationTests(unittest.TestCase):
    def test_ac3_1_daily_activity_pace_boundaries_for_all_paces(self) -> None:
        cases: list[tuple[TripPace, int, bool]] = [
            ("relaxed", 360, True),
            ("relaxed", 361, False),
            ("moderate", 480, True),
            ("moderate", 481, False),
            ("packed", 600, True),
            ("packed", 601, False),
        ]
        for pace, total_minutes, should_pass in cases:
            with self.subTest(pace=pace, total_minutes=total_minutes):
                first_minutes = total_minutes // 2
                second_minutes = total_minutes - first_minutes
                slot1_start = time(7, 0)
                slot1_end_total = 7 * 60 + first_minutes
                slot1_end = time(slot1_end_total // 60, slot1_end_total % 60)
                # Leave a 30-min travel/rest gap to verify non-activity time is excluded.
                slot2_start_total = slot1_end_total + 30
                slot2_end_total = slot2_start_total + second_minutes
                slot2_start = time(slot2_start_total // 60, slot2_start_total % 60)
                slot2_end = time(slot2_end_total // 60, slot2_end_total % 60)

                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot(
                                    "s1",
                                    start_time=slot1_start,
                                    end_time=slot1_end,
                                    opening_hours="24/7",
                                ),
                                _make_slot(
                                    "s2",
                                    poi_id="da-lat:poi:003",
                                    start_time=slot2_start,
                                    end_time=slot2_end,
                                    travel_minutes_from_prev=10,
                                    walking_distance_m_from_prev=500,
                                    opening_hours="24/7",
                                ),
                            ),
                        ),
                    ),
                )
                profile = _make_profile(pace=pace)
                result = ItineraryValidator().validate(itinerary, trip_profile=profile)

                self.assertEqual(result.summary.total_activity_minutes, {1: total_minutes})
                if should_pass:
                    self.assertTrue(result.is_valid)
                    self.assertNotIn("pace_time_exceeded", _rules(result))
                else:
                    self.assertFalse(result.is_valid)
                    pace_violations = [
                        v for v in result.violations if v.rule == "pace_time_exceeded"
                    ]
                    self.assertEqual(len(pace_violations), 1)
                    self.assertEqual(pace_violations[0].severity, "error")
                    self.assertEqual(pace_violations[0].slot_ref, "day:1")

    def test_ac3_2_daily_walking_distance_boundaries_for_all_paces(self) -> None:
        cases: list[tuple[TripPace, int, bool]] = [
            ("relaxed", 4000, True),
            ("relaxed", 4001, False),
            ("moderate", 7000, True),
            ("moderate", 7001, False),
            ("packed", 10000, True),
            ("packed", 10001, False),
        ]
        for pace, meters, should_pass in cases:
            with self.subTest(pace=pace, meters=meters):
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot("s1", start_time=time(8, 0), end_time=time(9, 0)),
                                _make_slot(
                                    "s2",
                                    poi_id="da-lat:poi:003",
                                    start_time=time(9, 30),
                                    end_time=time(10, 30),
                                    travel_minutes_from_prev=15,
                                    walking_distance_m_from_prev=meters,
                                ),
                            ),
                        ),
                    ),
                )
                result = ItineraryValidator().validate(
                    itinerary, trip_profile=_make_profile(pace=pace)
                )

                self.assertEqual(result.summary.total_walking_distance_m, {1: meters})
                if should_pass:
                    self.assertTrue(result.is_valid)
                    self.assertNotIn("pace_distance_exceeded", _rules(result))
                else:
                    self.assertFalse(result.is_valid)
                    dist_violations = [
                        v for v in result.violations if v.rule == "pace_distance_exceeded"
                    ]
                    self.assertEqual(len(dist_violations), 1)
                    self.assertEqual(dist_violations[0].severity, "error")
                    self.assertEqual(dist_violations[0].slot_ref, "day:1")

    def test_ac3_multi_day_pace_isolation(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("d1-s1", start_time=time(8, 0), end_time=time(11, 0)),
                        _make_slot(
                            "d1-s2",
                            poi_id="da-lat:poi:003",
                            start_time=time(11, 30),
                            end_time=time(13, 30),
                            walking_distance_m_from_prev=2500,
                        ),
                    ),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=date(2026, 11, 17),
                    slots=(
                        _make_slot("d2-s1", start_time=time(8, 0), end_time=time(12, 0)),
                        _make_slot(
                            "d2-s2",
                            poi_id="da-lat:poi:005",
                            start_time=time(12, 30),
                            end_time=time(15, 0),
                            walking_distance_m_from_prev=4500,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(
            itinerary, trip_profile=_make_profile(pace="relaxed")
        )

        self.assertFalse(result.is_valid)
        self.assertEqual(result.summary.total_activity_minutes, {1: 300, 2: 390})
        self.assertEqual(result.summary.total_walking_distance_m, {1: 2500, 2: 4500})
        pace_refs = {
            (v.rule, v.slot_ref)
            for v in result.violations
            if v.rule in {"pace_time_exceeded", "pace_distance_exceeded"}
        }
        self.assertEqual(
            pace_refs,
            {("pace_time_exceeded", "day:2"), ("pace_distance_exceeded", "day:2")},
        )

    def test_ac4_1_missing_walking_distance_between_slots_flags_warning(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "s1",
                            start_time=time(8, 0),
                            end_time=time(9, 30),
                            walking_distance_m_from_prev=None,
                        ),
                        _make_slot(
                            "s2",
                            poi_id="da-lat:poi:003",
                            start_time=time(10, 0),
                            end_time=time(11, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=None,
                        ),
                        _make_slot(
                            "s3",
                            poi_id="da-lat:poi:005",
                            start_time=time(13, 0),
                            end_time=time(14, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=1200,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(
            itinerary, trip_profile=_make_profile(pace="relaxed")
        )

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "warning")
        self.assertEqual(result.summary.unverified_walking_legs, 1)
        self.assertEqual(result.summary.total_walking_distance_m, {1: 1200})
        walk_warnings = [v for v in result.violations if v.rule == "walking_distance_unverified"]
        self.assertEqual(len(walk_warnings), 1)
        self.assertEqual(walk_warnings[0].severity, "warning")
        self.assertEqual(walk_warnings[0].slot_ref, "s2")

    def test_ac4_1_unverified_walking_leg_does_not_mask_pace_distance_exceeded(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("s1", start_time=time(8, 0), end_time=time(9, 0)),
                        _make_slot(
                            "s2",
                            poi_id="da-lat:poi:003",
                            start_time=time(9, 30),
                            end_time=time(10, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=4001,
                        ),
                        _make_slot(
                            "s3",
                            poi_id="da-lat:poi:005",
                            start_time=time(11, 0),
                            end_time=time(12, 0),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=None,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(
            itinerary, trip_profile=_make_profile(pace="relaxed")
        )

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        self.assertEqual(result.summary.unverified_walking_legs, 1)
        self.assertEqual(
            set(_rules(result)),
            {"pace_distance_exceeded", "walking_distance_unverified"},
        )

    def test_ac3_pace_none_does_not_fail_pace_rules(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "long-indoor",
                            start_time=time(7, 0),
                            end_time=time(18, 0),
                            opening_hours="24/7",
                            walking_distance_m_from_prev=12000,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(itinerary, trip_profile=_make_profile(pace=None))

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.summary.total_activity_minutes, {1: 660})
        self.assertEqual(result.summary.total_walking_distance_m, {1: 12000})


class BudgetValidationTests(unittest.TestCase):
    def test_ac5_1_budget_exceeded_across_multiple_days_and_exact_boundary(self) -> None:
        profile = _make_profile(budget_total=1_500_000)

        exact_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("d1", cost_vnd=1_000_000),),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=date(2026, 11, 17),
                    slots=(_make_slot("d2", poi_id="da-lat:poi:003", cost_vnd=500_000),),
                ),
            ),
        )
        exact_result = ItineraryValidator().validate(exact_itinerary, trip_profile=profile)
        self.assertTrue(exact_result.is_valid)
        self.assertEqual(exact_result.status, "valid")
        self.assertEqual(exact_result.summary.total_cost_vnd, 1_500_000)
        self.assertFalse(exact_result.summary.has_incomplete_budget)

        over_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("d1", cost_vnd=1_000_000),),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=date(2026, 11, 17),
                    slots=(_make_slot("d2", poi_id="da-lat:poi:003", cost_vnd=500_001),),
                ),
            ),
        )
        over_result = ItineraryValidator().validate(over_itinerary, trip_profile=profile)
        self.assertFalse(over_result.is_valid)
        self.assertEqual(over_result.status, "invalid")
        self.assertEqual(over_result.summary.total_cost_vnd, 1_500_001)
        budget_errors = [v for v in over_result.violations if v.rule == "budget_exceeded"]
        self.assertEqual(len(budget_errors), 1)
        self.assertEqual(budget_errors[0].severity, "error")

    def test_ac5_2_incomplete_budget_on_null_cost_or_unverified_price(self) -> None:
        for label, cost_vnd, price_status in (
            ("null-cost", None, "unverified"),
            ("numeric-but-unverified", 200_000, "unverified"),
        ):
            with self.subTest(case=label):
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot("s1", cost_vnd=300_000, price_status="verified"),
                                _make_slot(
                                    "s2",
                                    poi_id="da-lat:poi:003",
                                    start_time=time(11, 0),
                                    end_time=time(12, 30),
                                    walking_distance_m_from_prev=500,
                                    cost_vnd=cost_vnd,
                                    price_status=price_status,
                                ),
                            ),
                        ),
                    ),
                )
                result = ItineraryValidator().validate(
                    itinerary, trip_profile=_make_profile(budget_total=1_500_000)
                )
                self.assertTrue(result.is_valid)
                self.assertEqual(result.status, "warning")
                self.assertTrue(result.summary.has_incomplete_budget)
                incomplete = [v for v in result.violations if v.rule == "budget_incomplete"]
                self.assertEqual(len(incomplete), 1)
                self.assertEqual(incomplete[0].severity, "warning")

    def test_ac5_exceeded_and_incomplete_budget_can_coexist(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("s1", cost_vnd=1_600_000, price_status="verified"),
                        _make_slot(
                            "s2",
                            poi_id="da-lat:poi:003",
                            start_time=time(11, 0),
                            end_time=time(12, 30),
                            walking_distance_m_from_prev=400,
                            cost_vnd=None,
                            price_status="unverified",
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator().validate(
            itinerary, trip_profile=_make_profile(budget_total=1_500_000)
        )

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        self.assertEqual(set(_rules(result)), {"budget_exceeded", "budget_incomplete"})


class WeatherValidationTests(unittest.TestCase):
    def test_ac6_1_heavy_rain_3h_sliding_window_on_long_outdoor_slot(self) -> None:
        day = date(2026, 11, 16)
        # 4-hour outdoor slot (08:00-12:00); hours [9, 10, 11] sum to 3.3 + 3.3 + 3.4 = 10.0 mm
        forecast = _make_weather(
            day_date=day,
            precip_by_hour={8: 0.5, 9: 3.3, 10: 3.3, 11: 3.4},
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=day,
                    slots=(
                        _make_slot(
                            "outdoor-long",
                            start_time=time(8, 0),
                            end_time=time(12, 0),
                            is_outdoor=True,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator(weather_forecasts={day: forecast}).validate(itinerary)

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        self.assertEqual(
            [(v.rule, v.severity, v.slot_ref) for v in result.violations],
            [("weather_hazard_rain", "error", "outdoor-long")],
        )

    def test_ac6_1_rain_below_threshold_9_9mm_does_not_fail(self) -> None:
        day = date(2026, 11, 16)
        forecast = _make_weather(
            day_date=day,
            precip_by_hour={9: 3.3, 10: 3.3, 11: 3.3},
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=day,
                    slots=(
                        _make_slot(
                            "outdoor-121m",
                            start_time=time(9, 0),
                            end_time=time(11, 1),
                            is_outdoor=True,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator(weather_forecasts={day: forecast}).validate(itinerary)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")

    def test_ac6_2_thunderstorm_codes_95_96_99_block_long_outdoor_slots(self) -> None:
        day = date(2026, 11, 16)
        for code in (95, 96, 99):
            with self.subTest(wmo_code=code):
                forecast = _make_weather(day_date=day, code_by_hour={10: code})
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=day,
                            slots=(
                                _make_slot(
                                    "outdoor-storm",
                                    start_time=time(9, 0),
                                    end_time=time(11, 1),
                                    is_outdoor=True,
                                ),
                            ),
                        ),
                    ),
                )
                result = ItineraryValidator(weather_forecasts={day: forecast}).validate(itinerary)

                self.assertFalse(result.is_valid)
                self.assertEqual(result.status, "invalid")
                self.assertEqual(
                    [(v.rule, v.severity, v.slot_ref) for v in result.violations],
                    [("weather_hazard_thunderstorm", "error", "outdoor-storm")],
                )

    def test_ac6_3_indoor_or_exact_two_hour_outdoor_slot_is_safe(self) -> None:
        day = date(2026, 11, 16)
        severe_forecast = _make_weather(
            day_date=day,
            precip_by_hour={9: 15.0, 10: 15.0, 11: 15.0},
            code_by_hour={9: 95, 10: 96, 11: 99},
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=day,
                    slots=(
                        _make_slot(
                            "indoor-long",
                            start_time=time(8, 0),
                            end_time=time(11, 0),
                            is_outdoor=False,
                        ),
                        _make_slot(
                            "outdoor-exactly-2h",
                            poi_id="da-lat:poi:003",
                            start_time=time(11, 30),
                            end_time=time(13, 30),
                            travel_minutes_from_prev=15,
                            walking_distance_m_from_prev=500,
                            is_outdoor=True,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator(weather_forecasts={day: severe_forecast}).validate(itinerary)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.violations, ())

    def test_ac6_combined_heavy_rain_and_thunderstorm_and_missing_forecast(self) -> None:
        rainy_day = date(2026, 11, 16)
        missing_day = date(2026, 11, 17)
        forecast = _make_weather(
            day_date=rainy_day,
            precip_by_hour={9: 5.0, 10: 5.0, 11: 0.0},
            code_by_hour={10: 95},
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=rainy_day,
                    slots=(
                        _make_slot(
                            "storm-rain",
                            start_time=time(9, 0),
                            end_time=time(11, 1),
                            is_outdoor=True,
                        ),
                    ),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=missing_day,
                    slots=(
                        _make_slot(
                            "no-forecast-day",
                            start_time=time(9, 0),
                            end_time=time(13, 0),
                            is_outdoor=True,
                        ),
                    ),
                ),
            ),
        )
        result = ItineraryValidator(weather_forecasts={rainy_day: forecast}).validate(itinerary)

        self.assertFalse(result.is_valid)
        self.assertEqual(
            [(v.rule, v.slot_ref) for v in result.violations],
            [
                ("weather_hazard_rain", "storm-rain"),
                ("weather_hazard_thunderstorm", "storm-rain"),
            ],
        )


class RestrictionValidationTests(unittest.TestCase):
    def test_ac7_1_active_restriction_effective_window_blocks_matching_slot(self) -> None:
        active_restrictions = [
            {
                "area_id": "da-lat:hazard:active-test",
                "destination_id": "da-lat",
                "name": "Closed trail segment",
                "status": "active",
                "poi_id": "da-lat:poi:001",
                "effective_from": "2026-11-16T08:00:00+07:00",
                "effective_until": "2026-11-16T12:00:00+07:00",
            }
        ]
        validator = ItineraryValidator(restrictions=active_restrictions)

        blocked_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "blocked-slot",
                            poi_id="da-lat:poi:001",
                            start_time=time(9, 0),
                            end_time=time(11, 0),
                        ),
                    ),
                ),
            ),
        )
        blocked_result = validator.validate(blocked_itinerary)
        self.assertFalse(blocked_result.is_valid)
        self.assertEqual(blocked_result.status, "invalid")
        self.assertEqual(
            [(v.rule, v.severity, v.slot_ref) for v in blocked_result.violations],
            [("restricted_area_active", "error", "blocked-slot")],
        )

        # Outside effective_until (starts exactly at 12:00) -> allowed
        after_window_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "after-slot",
                            poi_id="da-lat:poi:001",
                            start_time=time(12, 0),
                            end_time=time(14, 0),
                        ),
                    ),
                ),
            ),
        )
        after_result = validator.validate(after_window_itinerary)
        self.assertTrue(after_result.is_valid)
        self.assertEqual(after_result.status, "valid")

    def test_ac7_1_active_geofence_circle_and_polygon_match_poi_coordinates(self) -> None:
        restrictions: list[dict[str, Any]] = [
            {
                "area_id": "da-lat:hazard:circle",
                "destination_id": "da-lat",
                "name": "Verified danger circle",
                "status": "active",
                "center": {"lat": 11.9028, "lon": 108.4489},  # da-lat:poi:001
                "radius_meters": 250,
                "effective_from": "2026-11-01",
                "effective_until": "2026-11-30",
            },
            {
                "area_id": "da-lat:hazard:poly",
                "destination_id": "da-lat",
                "name": "Verified danger polygon",
                "status": "active",
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [
                            [108.4280, 11.9290],
                            [108.4310, 11.9290],
                            [108.4310, 11.9320],
                            [108.4280, 11.9320],
                            [108.4280, 11.9290],
                        ]
                    ],
                },
                "effective_from": "2026-11-01",
                "effective_until": "2026-11-30",
            },
        ]
        validator = ItineraryValidator(restrictions=restrictions)
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "in-circle",
                            poi_id="da-lat:poi:001",
                            start_time=time(8, 0),
                            end_time=time(9, 0),
                        ),
                        _make_slot(
                            "in-polygon",
                            poi_id="da-lat:poi:003",  # lat 11.9304, lon 108.4294
                            start_time=time(9, 30),
                            end_time=time(10, 30),
                            walking_distance_m_from_prev=500,
                        ),
                        _make_slot(
                            "safe-poi",
                            poi_id="da-lat:poi:005",  # lat 11.9542, lon 108.4731
                            start_time=time(11, 0),
                            end_time=time(12, 0),
                            walking_distance_m_from_prev=500,
                        ),
                    ),
                ),
            ),
        )
        result = validator.validate(itinerary)

        self.assertFalse(result.is_valid)
        self.assertEqual(
            [(v.rule, v.slot_ref) for v in result.violations],
            [
                ("restricted_area_active", "in-circle"),
                ("restricted_area_active", "in-polygon"),
            ],
        )

    def test_ac7_1_hotel_poi_from_hotel_catalog_matches_geofence_coordinates(self) -> None:
        cases = (
            ("da-lat", "da-lat:poi:035", 11.94536, 108.434594, "da-lat:poi:040"),
            ("nha-trang", "nha-trang:poi:035", 12.275732, 109.201719, "nha-trang:poi:040"),
        )
        for destination_id, danger_hotel, lat, lon, safe_hotel in cases:
            with self.subTest(destination_id=destination_id):
                validator = ItineraryValidator(
                    restrictions=[
                        {
                            "area_id": f"{destination_id}:hazard:hotel-circle",
                            "destination_id": destination_id,
                            "name": "Active hotel geofence",
                            "status": "active",
                            "center": {"lat": lat, "lon": lon},
                            "radius_meters": 150,
                            "effective_from": "2026-11-01",
                            "effective_until": "2026-11-30",
                        }
                    ]
                )
                itinerary = ItineraryDTO(
                    destination_id=destination_id,
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(
                                _make_slot(
                                    "hotel-in-zone",
                                    poi_id=danger_hotel,
                                    destination_id=destination_id,
                                    start_time=time(14, 0),
                                    end_time=time(15, 0),
                                    opening_hours="24/7",
                                ),
                                _make_slot(
                                    "hotel-safe",
                                    poi_id=safe_hotel,
                                    destination_id=destination_id,
                                    start_time=time(16, 0),
                                    end_time=time(17, 0),
                                    walking_distance_m_from_prev=500,
                                    opening_hours="24/7",
                                ),
                            ),
                        ),
                    ),
                )
                result = validator.validate(itinerary)
                self.assertFalse(result.is_valid)
                self.assertEqual(
                    [
                        (v.rule, v.slot_ref)
                        for v in result.violations
                        if v.rule == "restricted_area_active"
                    ],
                    [("restricted_area_active", "hotel-in-zone")],
                )

    def test_ac7_2_inactive_restriction_is_allowed(self) -> None:
        validator = ItineraryValidator(
            restrictions=[
                {
                    "area_id": "da-lat:hazard:old",
                    "destination_id": "da-lat",
                    "status": "inactive",
                    "affected_poi_ids": ["da-lat:poi:001"],
                }
            ]
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("s1", poi_id="da-lat:poi:001"),),
                ),
            ),
        )
        result = validator.validate(itinerary)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.violations, ())

    def test_ac7_3_unknown_restriction_emits_warning_and_never_uses_landmark_pin_geofence(
        self,
    ) -> None:
        # 1. Explicit POI reference with status=unknown -> warning
        validator = ItineraryValidator(
            restrictions=[
                {
                    "area_id": "da-lat:hazard:thac-datanla",
                    "destination_id": "da-lat",
                    "name": "Thác Datanla — hạn chế hoạt động nhảy thác",
                    "status": "unknown",
                    "affected_poi_ids": ["da-lat:poi:001"],
                }
            ]
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("s1", poi_id="da-lat:poi:001"),),
                ),
            ),
        )
        result = validator.validate(itinerary)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "warning")
        self.assertEqual(
            [(v.rule, v.severity, v.slot_ref) for v in result.violations],
            [("restricted_area_unknown", "warning", "s1")],
        )

        # 2. D-11 rule: candidate_hazard_fixture with landmark_pin must not act as geofence
        landmark_pin_record = {
            "area_id": "da-lat:hazard:pin-only-test",
            "destination_id": "da-lat",
            "area_kind": "candidate_hazard_fixture",
            "status": "unknown",
            "geometry_type": "point",
            "geometry_scope": "landmark_pin",
            "center": {"lat": 11.901416, "lon": 108.445408},
            "radius_meters": 5000,
        }
        pin_validator = ItineraryValidator(restrictions=[landmark_pin_record])
        pin_result = pin_validator.validate(itinerary)
        self.assertEqual(pin_result.status, "valid")
        self.assertEqual(pin_result.violations, ())

        # 3. Real restrictions.yaml active geofence blocks slots inside Deo Prenn (11.9053, 108.4481)
        restrictions_path: Path = REPOSITORY_ROOT / "data/destinations/da-lat/restrictions.yaml"
        real_restrictions = yaml.safe_load(restrictions_path.read_text(encoding="utf-8"))[
            "restrictions"
        ]
        real_validator = ItineraryValidator(
            restrictions=real_restrictions,
            poi_locations={"da-lat:poi:999": (11.9053, 108.4481)},
        )
        deo_prenn_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("s1", poi_id="da-lat:poi:999"),),
                ),
            ),
        )
        real_result = real_validator.validate(deo_prenn_itinerary)
        self.assertFalse(real_result.is_valid)
        self.assertEqual(real_result.status, "invalid")
        self.assertTrue(
            any(
                v.rule == "restricted_area_active" and v.slot_ref == "s1"
                for v in real_result.violations
            )
        )

    def test_ac7_cross_destination_and_invalid_effective_dates_do_not_block(self) -> None:
        validator = ItineraryValidator(
            restrictions=[
                {
                    "area_id": "nha-trang:hazard:cross",
                    "destination_id": "nha-trang",
                    "status": "active",
                    "poi_id": "da-lat:poi:001",
                },
                {
                    "area_id": "da-lat:hazard:future",
                    "destination_id": "da-lat",
                    "status": "active",
                    "poi_id": "da-lat:poi:001",
                    "effective_from": "2026-12-01",
                    "effective_until": "2026-12-10",
                },
                {
                    "area_id": "da-lat:hazard:malformed",
                    "destination_id": "da-lat",
                    "status": "active",
                    "poi_id": "da-lat:poi:001",
                    "effective_from": "not-a-timestamp",
                },
            ]
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("s1", poi_id="da-lat:poi:001"),),
                ),
            ),
        )
        result = validator.validate(itinerary)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.violations, ())

    def test_ac7_polygon_list_and_custom_poi_locations(self) -> None:
        validator = ItineraryValidator(
            restrictions=[
                {
                    "area_id": "da-lat:hazard:custom-poly",
                    "destination_id": "da-lat",
                    "status": "active",
                    "polygon": [
                        {"lat": 11.90, "lon": 108.44},
                        {"lat": 11.90, "lon": 108.46},
                        {"lat": 11.92, "lon": 108.46},
                        {"lat": 11.92, "lon": 108.44},
                    ],
                }
            ],
            poi_locations={"da-lat:poi:999": (11.91, 108.45)},
        )
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(_make_slot("custom-slot", poi_id="da-lat:poi:999"),),
                ),
            ),
        )
        result = validator.validate(itinerary)
        self.assertFalse(result.is_valid)
        self.assertEqual(
            [(v.rule, v.slot_ref) for v in result.violations],
            [("restricted_area_active", "custom-slot")],
        )


class DestinationIsolationTests(unittest.TestCase):
    def test_ac8_1_destination_mismatch_for_slot_profile_and_weather(self) -> None:
        day = date(2026, 11, 16)
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=day,
                    slots=(
                        _make_slot(
                            "wrong-dest-slot",
                            poi_id="da-lat:poi:001",
                            destination_id="nha-trang",
                        ),
                    ),
                ),
            ),
        )
        foreign_weather = _make_weather(
            day_date=day,
            destination_id="nha-trang",
            precip_by_hour={8: 20.0, 9: 20.0, 10: 20.0},
            code_by_hour={9: 95},
        )
        foreign_profile = _make_profile(destination_id="nha-trang")
        result = ItineraryValidator(weather_forecasts={day: foreign_weather}).validate(
            itinerary, trip_profile=foreign_profile
        )

        self.assertFalse(result.is_valid)
        self.assertEqual(result.status, "invalid")
        mismatch_refs = {v.slot_ref for v in result.violations if v.rule == "destination_mismatch"}
        self.assertEqual(mismatch_refs, {None, "day:1", "wrong-dest-slot"})
        self.assertNotIn("weather_hazard_rain", _rules(result))
        self.assertNotIn("weather_hazard_thunderstorm", _rules(result))

    def test_ac8_2_poi_namespace_invalid_across_destinations(self) -> None:
        bad_ids = [
            "nha-trang:poi:001",
            "poi:001",
            "da-lat:001",
            "da-lat:poi:",
            "da-lat:poi:bad id",
        ]
        for bad_id in bad_ids:
            with self.subTest(poi_id=bad_id):
                itinerary = ItineraryDTO(
                    destination_id="da-lat",
                    days=(
                        DayPlanDTO(
                            day_number=1,
                            date=date(2026, 11, 16),
                            slots=(_make_slot("bad-ns", poi_id=bad_id),),
                        ),
                    ),
                )
                result = ItineraryValidator().validate(itinerary)
                self.assertFalse(result.is_valid)
                self.assertEqual(
                    [(v.rule, v.severity, v.slot_ref) for v in result.violations],
                    [("poi_namespace_invalid", "error", "bad-ns")],
                )

        # Ensure validator is not hardcoded to da-lat; nha-trang namespace works for nha-trang.
        nha_trang_itinerary = ItineraryDTO(
            destination_id="nha-trang",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "nt-1",
                            poi_id="nha-trang:poi:001",
                            destination_id="nha-trang",
                        ),
                    ),
                ),
            ),
        )
        nt_result = ItineraryValidator().validate(
            nha_trang_itinerary, trip_profile=_make_profile(destination_id="nha-trang")
        )
        self.assertTrue(nt_result.is_valid)
        self.assertEqual(nt_result.status, "valid")


class OutputStructureAndEdgeCaseTests(unittest.TestCase):
    def test_ac9_1_status_precedence_and_summary_and_determinism(self) -> None:
        empty_itinerary = ItineraryDTO(destination_id="da-lat", days=())
        empty_result = ItineraryValidator().validate(empty_itinerary)
        self.assertTrue(empty_result.is_valid)
        self.assertEqual(empty_result.status, "valid")
        self.assertEqual(empty_result.violations, ())
        self.assertEqual(empty_result.summary.total_cost_vnd, 0)
        self.assertFalse(empty_result.summary.has_incomplete_budget)
        self.assertEqual(empty_result.summary.total_activity_minutes, {})
        self.assertEqual(empty_result.summary.total_walking_distance_m, {})
        self.assertEqual(empty_result.summary.unverified_walking_legs, 0)

        # Warnings only -> is_valid=True, status="warning"
        warning_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "s1",
                            opening_hours=None,
                            opening_hours_status="unverified",
                            cost_vnd=None,
                            price_status="unverified",
                        ),
                    ),
                ),
            ),
        )
        validator = ItineraryValidator()
        first_run = validator.validate(warning_itinerary)
        second_run = validator.validate(warning_itinerary)
        self.assertEqual(first_run, second_run)
        self.assertTrue(first_run.is_valid)
        self.assertEqual(first_run.status, "warning")

        # Error + warning -> is_valid=False, status="invalid"
        mixed_itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot(
                            "s1",
                            start_time=time(7, 0),
                            end_time=time(9, 0),
                            opening_hours="Mo-Su 07:30-17:00",
                            opening_hours_status="verified",
                            cost_vnd=None,
                            price_status="unverified",
                        ),
                    ),
                ),
            ),
        )
        mixed_result = validator.validate(mixed_itinerary)
        self.assertFalse(mixed_result.is_valid)
        self.assertEqual(mixed_result.status, "invalid")
        self.assertEqual(
            {v.severity for v in mixed_result.violations},
            {"error", "warning"},
        )
        for violation in mixed_result.violations:
            self.assertTrue(violation.rule)
            self.assertTrue(violation.message)


class TravelLegVerificationTests(unittest.TestCase):
    @staticmethod
    def _two_slot_itinerary(second: SlotDTO) -> ItineraryDTO:
        return ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 11, 16),
                    slots=(
                        _make_slot("slot-1", start_time=time(9, 0), end_time=time(11, 0)),
                        second,
                    ),
                ),
            ),
        )

    def test_unverified_travel_leg_warns_and_skips_gap_check(self) -> None:
        second = _make_slot(
            "slot-2", poi_id="da-lat:poi:003", start_time=time(11, 0), end_time=time(12, 0)
        ).model_copy(update={"travel_minutes_from_prev": None, "travel_status": "unverified"})

        result = ItineraryValidator().validate(self._two_slot_itinerary(second))
        rules = _rules(result)

        self.assertIn("travel_time_unverified", rules)
        self.assertNotIn("insufficient_travel_time", rules)
        unverified = [v for v in result.violations if v.rule == "travel_time_unverified"]
        self.assertEqual(unverified[0].severity, "warning")
        self.assertEqual(unverified[0].slot_ref, "slot-2")

    def test_driving_leg_does_not_count_as_unverified_walking(self) -> None:
        second = _make_slot(
            "slot-2",
            poi_id="da-lat:poi:003",
            start_time=time(11, 30),
            end_time=time(12, 30),
            travel_minutes_from_prev=15,
            walking_distance_m_from_prev=None,
        ).model_copy(update={"travel_mode": "driving-car"})

        result = ItineraryValidator().validate(self._two_slot_itinerary(second))

        self.assertNotIn("walking_distance_unverified", _rules(result))
        self.assertEqual(result.summary.unverified_walking_legs, 0)

    def test_slot_accepts_nullable_travel_fields(self) -> None:
        slot = SlotDTO.model_validate(
            {
                "slot_id": "d1-s2",
                "poi_id": "da-lat:poi:003",
                "poi_name": "Dinh III Bảo Đại",
                "destination_id": "da-lat",
                "start_time": "11:00",
                "end_time": "12:00",
                "travel_minutes_from_prev": None,
                "travel_status": "unverified",
                "travel_mode": "foot-walking",
            }
        )

        self.assertIsNone(slot.travel_minutes_from_prev)
        self.assertEqual(slot.poi_name, "Dinh III Bảo Đại")


class SlotTravelInvariantTests(unittest.TestCase):
    def test_missing_travel_minutes_cannot_be_marked_verified(self) -> None:
        with self.assertRaises(ValidationError):
            _make_slot("slot-2").model_copy(update={}).model_validate(
                {**_make_slot("slot-2").model_dump(), "travel_minutes_from_prev": None}
            )
