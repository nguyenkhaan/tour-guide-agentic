"""Blind spec-first red-phase tests for planner lodging lifecycle & baseline stabilization."""

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import yaml
from fastapi import HTTPException
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import TypeAdapter, ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.privacy import sanitize_replan_instruction
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.nodes.validate_profile import (
    apply_clarification_answers,
    profile_from_structured,
)
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningResult,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.db import get_db
from src.models.trip_states import TripStateModel
from src.modules.trip import trip_dto
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import (
    CreateItineraryRequest,
    DayPlanDTO,
    ItineraryDTO,
    ItineraryRunStatusResponse,
    SlotDTO,
)
from src.shared.trip_profile_dto import (
    ClarificationAnswer,
    Travelers,
    TripProfile,
    TripProfileInput,
)
from src.shared.trip_state_dto import TripState
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_planner_agent_refactor import _InMemoryReadSession
from tests.test_trip_workflow_service import FakeSession, FakeTripService

PLANNING = "src.modules.trip.trip_planning_service"
START_DATE = date(2026, 12, 20)
HOTEL_1 = "da-lat:poi:026"
HOTEL_2 = "da-lat:poi:027"
SIGHT_1 = "da-lat:poi:001"
SIGHT_2 = "da-lat:poi:002"
SIGHT_3 = "da-lat:poi:003"
SIGHT_4 = "da-lat:poi:004"


def _profile(
    *,
    days: int = 3,
    destination_id: str = "da-lat",
    lodging: dict[str, Any] | None = None,
    preferred_poi_ids: list[str] | None = None,
    language: str = "vi",
) -> TripProfile:
    payload: dict[str, Any] = {
        "destination_id": destination_id,
        "requested_destination": "Đà Lạt" if destination_id == "da-lat" else "Nha Trang",
        "start_date": START_DATE,
        "end_date": START_DATE + timedelta(days=days - 1),
        "travelers": {"adults": 2, "children": []},
        "budget_vnd": {"total": 6_000_000, "includes": ["stay", "food", "tickets"]},
        "interests": ["nature", "history"],
        "pace": "moderate",
        "transport": "motorbike",
        "language": language,
        "preferred_poi_ids": preferred_poi_ids or [],
        "missing_info": [],
        "route": "plan",
    }
    if lodging is not None:
        payload["lodging"] = lodging
    return TripProfile.model_validate(payload)


def _slot(
    slot_id: str,
    poi_id: str,
    start: tuple[int, int],
    end: tuple[int, int],
    *,
    slot_role: str | None = None,
    destination_id: str = "da-lat",
    travel_minutes_from_prev: int | None = 15,
    travel_status: str = "verified",
    opening_hours: str | None = "Mo-Su 07:30-16:30",
    opening_hours_status: str = "verified",
    cost_vnd: int | None = 0,
    price_status: str = "verified",
) -> SlotDTO:
    data: dict[str, Any] = {
        "slot_id": slot_id,
        "poi_id": poi_id,
        "destination_id": destination_id,
        "start_time": time(*start),
        "end_time": time(*end),
        "travel_minutes_from_prev": travel_minutes_from_prev,
        "travel_status": travel_status,
        "travel_mode": "driving-car" if travel_minutes_from_prev is not None else None,
        "cost_vnd": cost_vnd,
        "price_status": price_status,
        "opening_hours": opening_hours,
        "opening_hours_status": opening_hours_status,
    }
    if slot_role is not None:
        data["slot_role"] = slot_role
    return SlotDTO.model_validate(data)


def _valid_3day_lodging_itinerary(
    *,
    hotel_poi_id: str = HOTEL_1,
    arrival_role: str = "lodging_luggage_dropoff",
    include_final_checkout: bool = True,
) -> ItineraryDTO:
    day1_slots = (
        _slot(
            "d1-s1",
            hotel_poi_id,
            (8, 30),
            (9, 0),
            slot_role=arrival_role,
            travel_minutes_from_prev=0,
            opening_hours=None,
            opening_hours_status="unverified",
            cost_vnd=None,
            price_status="unverified",
        ),
        _slot("d1-s2", SIGHT_1, (9, 30), (11, 0), slot_role="activity", cost_vnd=160_000),
        _slot(
            "d1-s3",
            hotel_poi_id,
            (19, 0),
            (19, 30),
            slot_role="lodging_return",
            opening_hours=None,
            opening_hours_status="unverified",
            cost_vnd=None,
            price_status="unverified",
        ),
    )
    day2_slots = (
        _slot(
            "d2-s1",
            hotel_poi_id,
            (8, 30),
            (8, 45),
            slot_role="lodging_departure",
            travel_minutes_from_prev=0,
            opening_hours=None,
            opening_hours_status="unverified",
            cost_vnd=None,
            price_status="unverified",
        ),
        _slot(
            "d2-s2",
            SIGHT_2,
            (9, 15),
            (10, 45),
            slot_role="activity",
            opening_hours="Mo-Su 07:00-17:30",
        ),
        _slot(
            "d2-s3",
            hotel_poi_id,
            (19, 0),
            (19, 30),
            slot_role="lodging_return",
            opening_hours=None,
            opening_hours_status="unverified",
            cost_vnd=None,
            price_status="unverified",
        ),
    )
    day3_slots_list = [
        _slot(
            "d3-s1",
            hotel_poi_id,
            (8, 30),
            (9, 0),
            slot_role="lodging_checkout" if include_final_checkout else "lodging_departure",
            travel_minutes_from_prev=0,
            opening_hours=None,
            opening_hours_status="unverified",
            cost_vnd=None,
            price_status="unverified",
        ),
        _slot(
            "d3-s2",
            SIGHT_3,
            (9, 30),
            (11, 0),
            slot_role="activity",
            opening_hours="Mo-Su 07:00-17:30",
            cost_vnd=50_000,
        ),
    ]
    return ItineraryDTO(
        destination_id="da-lat",
        days=(
            DayPlanDTO(day_number=1, date=START_DATE, slots=day1_slots),
            DayPlanDTO(day_number=2, date=START_DATE + timedelta(days=1), slots=day2_slots),
            DayPlanDTO(
                day_number=3,
                date=START_DATE + timedelta(days=2),
                slots=tuple(day3_slots_list),
            ),
        ),
    )


def _draft_stop(
    poi_id: str,
    start: tuple[int, int],
    end: tuple[int, int],
    *,
    role: str | None = None,
) -> PlannerDraftStop:
    payload: dict[str, Any] = {
        "poi_id": poi_id,
        "start_time": time(*start),
        "end_time": time(*end),
    }
    if role is not None:
        payload["role"] = role
    return PlannerDraftStop.model_validate(payload)


class _FakeModel:
    def __init__(self, outputs: list[PlannerDraft]) -> None:
        self.outputs = outputs
        self.inputs: list[Any] = []

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(value: Any) -> PlannerDraft:
            self.inputs.append(value)
            return self.outputs[min(len(self.inputs), len(self.outputs)) - 1]

        return RunnableLambda(invoke)


class _FakeWeather:
    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        hour = WeatherHour(
            time=datetime.combine(request.date, datetime.min.time(), tzinfo=UTC),
            temperature_c=20.0,
            precipitation_mm=0.0,
            weather_code=0,
        )
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=tuple(
                hour.model_copy(update={"time": hour.time + timedelta(hours=offset)})
                for offset in range(24)
            ),
        )


class _FakeTravel:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error
        self.calls: list[tuple[str, str]] = []

    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        self.calls.append((request.from_poi_id, request.to_poi_id))
        if self.error is not None:
            raise self.error
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=3000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


def _build_planner(
    outputs: list[PlannerDraft],
    *,
    travel_error: ToolError | None = None,
    destinations: DestinationRegistry | None = None,
) -> tuple[Any, _FakeModel, _FakeTravel]:
    context = AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")
    model = _FakeModel(outputs)

    async def sink(_event: TraceEvent) -> None:
        return None

    runtime = AgentRuntime(
        context=context,
        model=model,  # type: ignore[arg-type]
        trace=TraceRecorder(context, sink),
        model_provider="fake",
        model_name="fake-planner",
    )
    registry = destinations or DestinationRegistry()
    travel = _FakeTravel(travel_error)
    tools = AgentToolRegistry(
        registry,
        PoiSearchTool(registry),
        _FakeWeather(),
        travel=travel,  # type: ignore[arg-type]
    )
    agent = build_planner_agent(runtime, tools, SkillRegistry(), registry)
    return agent, model, travel


class LodgingDtoContractTests(unittest.TestCase):
    def test_trip_profile_and_input_accept_lodging_and_forbid_extra_fields(self) -> None:
        profile = _profile(
            lodging={
                "mode": "selected",
                "accommodation_poi_id": HOTEL_1,
                "drop_off_or_checkin_before_sightseeing": True,
            }
        )
        self.assertEqual(profile.model_dump()["lodging"]["mode"], "selected")
        self.assertEqual(profile.model_dump()["lodging"]["accommodation_poi_id"], HOTEL_1)

        wizard_input = TripProfileInput.model_validate(
            {
                "lodging": {
                    "mode": "auto",
                    "drop_off_or_checkin_before_sightseeing": False,
                }
            }
        )
        self.assertEqual(wizard_input.model_dump()["lodging"]["mode"], "auto")

        # Single-fault isolation: invalid mode vs extra field vs non-empty poi_id
        for bad_lodging in (
            {"mode": "invalid_mode"},
            {"mode": "auto", "extra_field": True},
            {"mode": "selected", "accommodation_poi_id": ""},
        ):
            with self.subTest(bad_lodging=bad_lodging), self.assertRaises(ValidationError):
                TripProfileInput.model_validate({"lodging": bad_lodging})

    def test_slot_dto_draft_stop_and_run_status_support_lodging_fields(self) -> None:
        slot = _slot("s1", HOTEL_1, (14, 0), (14, 30), slot_role="lodging_checkin")
        self.assertEqual(slot.model_dump()["slot_role"], "lodging_checkin")

        stop = _draft_stop(HOTEL_1, (14, 0), (14, 30), role="lodging_checkin")
        self.assertEqual(stop.model_dump()["role"], "lodging_checkin")

        run_status = ItineraryRunStatusResponse.model_validate(
            {
                "run_id": uuid4(),
                "trip_id": uuid4(),
                "destination_id": "da-lat",
                "status": "needs_clarification",
                "steps": (),
                "trip_version": 6,
                "updated_at": datetime.now(UTC),
            }
        )
        self.assertEqual(run_status.model_dump()["trip_version"], 6)

        with self.assertRaises(ValidationError):
            _slot("s1", HOTEL_1, (14, 0), (14, 30), slot_role="invalid_role")
        with self.assertRaises(ValidationError):
            _draft_stop(HOTEL_1, (14, 0), (14, 30), role="invalid_role")
        with self.assertRaises(ValidationError):
            ItineraryRunStatusResponse.model_validate(
                {
                    "run_id": uuid4(),
                    "trip_id": uuid4(),
                    "destination_id": "da-lat",
                    "status": "needs_clarification",
                    "steps": (),
                    "trip_version": 0,
                    "updated_at": datetime.now(UTC),
                }
            )


class LodgingValidatorLifecycleTests(unittest.TestCase):
    def test_ac1_handoff_case_a_missing_accommodation_on_multiday_trip_is_rejected(self) -> None:
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=START_DATE,
                    slots=(_slot("d1-s1", SIGHT_1, (9, 0), (11, 0), travel_minutes_from_prev=0),),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=START_DATE + timedelta(days=1),
                    slots=(_slot("d2-s1", SIGHT_3, (9, 0), (11, 0), travel_minutes_from_prev=0),),
                ),
            ),
        )
        for lodging_pref in (None, {"mode": "auto"}):
            with self.subTest(lodging_pref=lodging_pref):
                result = ItineraryValidator().validate(
                    itinerary, trip_profile=_profile(days=2, lodging=lodging_pref)
                )
                self.assertFalse(result.is_valid)
                self.assertEqual(result.status, "invalid")
                errors = [v for v in result.violations if v.rule == "lodging_missing_accommodation"]
                self.assertTrue(errors)
                self.assertEqual(errors[0].severity, "error")

    def test_ac1_handoff_case_b_mixed_accommodations_across_days_is_rejected(self) -> None:
        itinerary = _valid_3day_lodging_itinerary(hotel_poi_id=HOTEL_1)
        # Swap Day 2 return to HOTEL_2
        day2 = itinerary.days[1]
        swapped_day2 = DayPlanDTO(
            day_number=2,
            date=day2.date,
            slots=(
                day2.slots[0],
                day2.slots[1],
                _slot(
                    "d2-s3",
                    HOTEL_2,
                    (19, 0),
                    (19, 30),
                    slot_role="lodging_return",
                    opening_hours=None,
                    opening_hours_status="unverified",
                    cost_vnd=None,
                    price_status="unverified",
                ),
            ),
        )
        mixed = ItineraryDTO(
            destination_id="da-lat",
            days=(itinerary.days[0], swapped_day2, itinerary.days[2]),
        )
        result = ItineraryValidator().validate(mixed, trip_profile=_profile(days=3))
        self.assertFalse(result.is_valid)
        self.assertIn(
            "lodging_inconsistent_accommodation",
            [v.rule for v in result.violations if v.severity == "error"],
        )

    def test_ac1_selected_mismatch_and_non_accommodation_role_category(self) -> None:
        itinerary_other_hotel = _valid_3day_lodging_itinerary(hotel_poi_id=HOTEL_2)
        mismatch = ItineraryValidator().validate(
            itinerary_other_hotel,
            trip_profile=_profile(
                days=3,
                lodging={"mode": "selected", "accommodation_poi_id": HOTEL_1},
            ),
        )
        self.assertFalse(mismatch.is_valid)
        self.assertIn("lodging_selected_mismatch", [v.rule for v in mismatch.violations])

        # Non-accommodation POI given a lodging_* role
        base = _valid_3day_lodging_itinerary(hotel_poi_id=HOTEL_1)
        bad_day1 = DayPlanDTO(
            day_number=1,
            date=base.days[0].date,
            slots=(
                _slot(
                    "d1-s1",
                    SIGHT_1,
                    (8, 30),
                    (9, 0),
                    slot_role="lodging_checkin",
                    travel_minutes_from_prev=0,
                ),
                base.days[0].slots[1],
                base.days[0].slots[2],
            ),
        )
        bad_cat = ItineraryValidator().validate(
            ItineraryDTO(destination_id="da-lat", days=(bad_day1, base.days[1], base.days[2])),
            trip_profile=_profile(days=3),
        )
        self.assertFalse(bad_cat.is_valid)
        self.assertIn("lodging_poi_category_invalid", [v.rule for v in bad_cat.violations])

    def test_ac1_day1_arrival_ordering_daily_departure_return_and_checkout_rules(self) -> None:
        base = _valid_3day_lodging_itinerary()

        # 1. Missing arrival on Day 1
        no_arrival_d1 = DayPlanDTO(
            day_number=1,
            date=base.days[0].date,
            slots=(
                base.days[0].slots[1].model_copy(update={"travel_minutes_from_prev": 0}),
                base.days[0].slots[2],
            ),
        )
        res_no_arrival = ItineraryValidator().validate(
            ItineraryDTO(destination_id="da-lat", days=(no_arrival_d1, base.days[1], base.days[2])),
            trip_profile=_profile(days=3),
        )
        self.assertIn("lodging_missing_arrival", [v.rule for v in res_no_arrival.violations])

        # 2. Sightseeing before arrival when drop_off_or_checkin_before_sightseeing=True
        late_arrival_d1 = DayPlanDTO(
            day_number=1,
            date=base.days[0].date,
            slots=(
                _slot(
                    "d1-s1",
                    SIGHT_1,
                    (8, 30),
                    (10, 0),
                    slot_role="activity",
                    travel_minutes_from_prev=0,
                    cost_vnd=160_000,
                ),
                _slot(
                    "d1-s2",
                    HOTEL_1,
                    (14, 0),
                    (14, 30),
                    slot_role="lodging_checkin",
                    opening_hours=None,
                    opening_hours_status="unverified",
                    cost_vnd=None,
                    price_status="unverified",
                ),
            ),
        )
        res_order = ItineraryValidator().validate(
            ItineraryDTO(
                destination_id="da-lat", days=(late_arrival_d1, base.days[1], base.days[2])
            ),
            trip_profile=_profile(
                days=3, lodging={"mode": "auto", "drop_off_or_checkin_before_sightseeing": True}
            ),
        )
        self.assertIn("lodging_arrival_order_invalid", [v.rule for v in res_order.violations])

        # Allowed when drop_off_or_checkin_before_sightseeing=False (Day 1 ends at lodging_checkin)
        res_opt_false = ItineraryValidator().validate(
            ItineraryDTO(
                destination_id="da-lat", days=(late_arrival_d1, base.days[1], base.days[2])
            ),
            trip_profile=_profile(
                days=3, lodging={"mode": "auto", "drop_off_or_checkin_before_sightseeing": False}
            ),
        )
        self.assertNotIn(
            "lodging_arrival_order_invalid", [v.rule for v in res_opt_false.violations]
        )
        self.assertTrue(res_opt_false.is_valid)

        # 3. Missing return on Day 2
        no_return_d2 = DayPlanDTO(
            day_number=2,
            date=base.days[1].date,
            slots=(base.days[1].slots[0], base.days[1].slots[1]),
        )
        res_no_ret = ItineraryValidator().validate(
            ItineraryDTO(destination_id="da-lat", days=(base.days[0], no_return_d2, base.days[2])),
            trip_profile=_profile(days=3),
        )
        self.assertIn("lodging_missing_return", [v.rule for v in res_no_ret.violations])

        # 4. Missing departure on Day 2
        no_dep_d2 = DayPlanDTO(
            day_number=2,
            date=base.days[1].date,
            slots=(
                base.days[1].slots[1].model_copy(update={"travel_minutes_from_prev": 0}),
                base.days[1].slots[2],
            ),
        )
        res_no_dep = ItineraryValidator().validate(
            ItineraryDTO(destination_id="da-lat", days=(base.days[0], no_dep_d2, base.days[2])),
            trip_profile=_profile(days=3),
        )
        self.assertIn("lodging_missing_departure", [v.rule for v in res_no_dep.violations])

        # 5. Missing checkout on final Day 3
        res_no_co = ItineraryValidator().validate(
            _valid_3day_lodging_itinerary(include_final_checkout=False),
            trip_profile=_profile(days=3),
        )
        self.assertIn("lodging_missing_checkout", [v.rule for v in res_no_co.violations])

        # 6. Return after checkout on final Day 3
        return_after_co_d3 = DayPlanDTO(
            day_number=3,
            date=base.days[2].date,
            slots=(
                base.days[2].slots[0],
                base.days[2].slots[1],
                _slot(
                    "d3-s3",
                    HOTEL_1,
                    (19, 0),
                    (19, 30),
                    slot_role="lodging_return",
                    opening_hours=None,
                    opening_hours_status="unverified",
                    cost_vnd=None,
                    price_status="unverified",
                ),
            ),
        )
        res_after_co = ItineraryValidator().validate(
            ItineraryDTO(
                destination_id="da-lat", days=(base.days[0], base.days[1], return_after_co_d3)
            ),
            trip_profile=_profile(days=3),
        )
        self.assertIn("lodging_return_after_checkout", [v.rule for v in res_after_co.violations])

    def test_ac1_lodging_slots_excluded_from_activity_minutes(self) -> None:
        itinerary = _valid_3day_lodging_itinerary()
        result = ItineraryValidator().validate(itinerary, trip_profile=_profile(days=3))
        self.assertTrue(result.is_valid)
        # Only sightseeing activity slots count: Day 1 (90m), Day 2 (90m), Day 3 (90m)
        self.assertEqual(result.summary.total_activity_minutes, {1: 90, 2: 90, 3: 90})

    def test_ac2_single_day_and_lodging_none_skip_lodging_milestones(self) -> None:
        single_day = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=START_DATE,
                    slots=(_slot("d1-s1", SIGHT_1, (9, 0), (11, 0), travel_minutes_from_prev=0),),
                ),
            ),
        )
        res_1day = ItineraryValidator().validate(
            single_day, trip_profile=_profile(days=1, lodging=None)
        )
        self.assertTrue(res_1day.is_valid)
        self.assertFalse(any(v.rule.startswith("lodging_") for v in res_1day.violations))

        two_day_no_hotel = ItineraryDTO(
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=START_DATE,
                    slots=(_slot("d1-s1", SIGHT_1, (9, 0), (11, 0), travel_minutes_from_prev=0),),
                ),
                DayPlanDTO(
                    day_number=2,
                    date=START_DATE + timedelta(days=1),
                    slots=(_slot("d2-s1", SIGHT_3, (9, 0), (11, 0), travel_minutes_from_prev=0),),
                ),
            ),
        )
        res_none = ItineraryValidator().validate(
            two_day_no_hotel, trip_profile=_profile(days=2, lodging={"mode": "none"})
        )
        self.assertTrue(res_none.is_valid)
        self.assertFalse(any(v.rule.startswith("lodging_") for v in res_none.violations))

    def test_ac3_unverified_and_verified_lodging_times_and_luggage_warnings(self) -> None:
        # Unverified catalog hotel emits lodging_hours_unverified & lodging_luggage_dropoff_unverified (warnings)
        unverified_itin = _valid_3day_lodging_itinerary(arrival_role="lodging_luggage_dropoff")
        # Add a lodging_checkin on Day 1 too
        d1 = unverified_itin.days[0]
        d1_with_checkin = DayPlanDTO(
            day_number=1,
            date=d1.date,
            slots=(
                d1.slots[0],
                d1.slots[1],
                _slot(
                    "d1-checkin",
                    HOTEL_1,
                    (14, 0),
                    (14, 30),
                    slot_role="lodging_checkin",
                    opening_hours=None,
                    opening_hours_status="unverified",
                    cost_vnd=None,
                    price_status="unverified",
                ),
                d1.slots[2],
            ),
        )
        registry = DestinationRegistry()
        unverified_catalog = [
            {**item, "check_in_time": None, "check_out_time": None, "reception_hours": None}
            if item["poi_id"] == HOTEL_1
            else item
            for item in registry.list_pois("da-lat")
        ]
        registry.list_pois = lambda destination_id: unverified_catalog
        res_unverified = ItineraryValidator(destination_registry=registry).validate(
            ItineraryDTO(
                destination_id="da-lat",
                days=(d1_with_checkin, unverified_itin.days[1], unverified_itin.days[2]),
            ),
            trip_profile=_profile(days=3),
        )
        self.assertTrue(res_unverified.is_valid)
        self.assertEqual(res_unverified.status, "warning")
        rules = {v.rule for v in res_unverified.violations}
        self.assertIn("lodging_hours_unverified", rules)
        self.assertIn("lodging_luggage_dropoff_unverified", rules)

        # Fixture override with verified check_in_time=14:00, check_out_time=12:00
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            pois_path = DestinationRegistry(root).data_path("da-lat", "hotel_poi_path")
            pois_doc = yaml.safe_load(pois_path.read_text(encoding="utf-8"))
            for poi in pois_doc["pois"]:
                if poi["poi_id"] == HOTEL_1:
                    poi["check_in_time"] = "14:00"
                    poi["check_out_time"] = "12:00"
            pois_path.write_text(yaml.safe_dump(pois_doc, allow_unicode=True), encoding="utf-8")

            validator = ItineraryValidator(destination_registry=DestinationRegistry(root))

            # Too-early check-in (12:00 < 14:00)
            early_ci_day1 = DayPlanDTO(
                day_number=1,
                date=START_DATE,
                slots=(
                    _slot(
                        "d1-ci",
                        HOTEL_1,
                        (12, 0),
                        (12, 30),
                        slot_role="lodging_checkin",
                        travel_minutes_from_prev=0,
                        opening_hours=None,
                        opening_hours_status="unverified",
                        cost_vnd=None,
                        price_status="unverified",
                    ),
                    _slot(
                        "d1-s2", SIGHT_1, (13, 0), (14, 30), slot_role="activity", cost_vnd=160_000
                    ),
                    _slot(
                        "d1-ret",
                        HOTEL_1,
                        (19, 0),
                        (19, 30),
                        slot_role="lodging_return",
                        opening_hours=None,
                        opening_hours_status="unverified",
                        cost_vnd=None,
                        price_status="unverified",
                    ),
                ),
            )
            # Too-late check-out (13:00 > 12:00)
            late_co_day3 = DayPlanDTO(
                day_number=3,
                date=START_DATE + timedelta(days=2),
                slots=(
                    _slot(
                        "d3-co",
                        HOTEL_1,
                        (12, 30),
                        (13, 0),
                        slot_role="lodging_checkout",
                        travel_minutes_from_prev=0,
                        opening_hours=None,
                        opening_hours_status="unverified",
                        cost_vnd=None,
                        price_status="unverified",
                    ),
                ),
            )
            res_verified_fail = validator.validate(
                ItineraryDTO(
                    destination_id="da-lat",
                    days=(early_ci_day1, unverified_itin.days[1], late_co_day3),
                ),
                trip_profile=_profile(days=3),
            )
            self.assertFalse(res_verified_fail.is_valid)
            fail_rules = {v.rule for v in res_verified_fail.violations}
            self.assertIn("lodging_checkin_before_verified_time", fail_rules)
            self.assertIn("lodging_checkout_after_verified_time", fail_rules)
            self.assertNotIn("lodging_hours_unverified", fail_rules)


class LodgingPlannerGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_planner_omits_model_lodging_stops_when_lodging_is_disabled(self) -> None:
        draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_luggage_dropoff"),
                        _draft_stop(SIGHT_1, (9, 30), (11, 0), role="activity"),
                    ],
                ),
                PlannerDraftDay(
                    day_number=2,
                    stops=[_draft_stop(SIGHT_2, (9, 30), (11, 0), role="activity")],
                ),
            ]
        )
        agent, _, travel = _build_planner([draft])
        result = await agent.plan(_profile(days=2, lodging={"mode": "none"}), trip_id=uuid4())
        self.assertTrue(result.validation.is_valid)
        self.assertEqual([slot.poi_id for slot in result.itinerary.days[0].slots], [SIGHT_1])
        self.assertEqual(travel.calls, [])

    async def test_planner_prioritizes_selected_hotel_preserves_slot_role_and_routes_legs(
        self,
    ) -> None:
        day1 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_luggage_dropoff"),
            _draft_stop(SIGHT_1, (9, 30), (11, 0), role="activity"),
            _draft_stop(HOTEL_1, (19, 0), (19, 30), role="lodging_return"),
        ]
        day2 = [
            _draft_stop(HOTEL_1, (8, 30), (8, 45), role="lodging_departure"),
            _draft_stop(SIGHT_2, (9, 15), (10, 45), role="activity"),
            _draft_stop(HOTEL_1, (19, 0), (19, 30), role="lodging_return"),
        ]
        day3 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_checkout"),
            _draft_stop(SIGHT_3, (9, 30), (11, 0), role="activity"),
        ]
        agent, _, travel = _build_planner(
            [
                PlannerDraft(
                    days=[
                        PlannerDraftDay(day_number=1, stops=day1),
                        PlannerDraftDay(day_number=2, stops=day2),
                        PlannerDraftDay(day_number=3, stops=day3),
                    ]
                )
            ]
        )

        result = await agent.plan(
            _profile(days=3, lodging={"mode": "selected", "accommodation_poi_id": HOTEL_1}),
            trip_id=uuid4(),
        )

        self.assertTrue(result.validation.is_valid)
        assert result.facts is not None
        self.assertEqual(result.facts.candidates[0].poi_id, HOTEL_1)
        self.assertEqual(
            result.itinerary.days[0].slots[0].model_dump()["slot_role"], "lodging_luggage_dropoff"
        )
        self.assertEqual(
            result.itinerary.days[0].slots[2].model_dump()["slot_role"], "lodging_return"
        )
        self.assertEqual(
            result.itinerary.days[1].slots[0].model_dump()["slot_role"], "lodging_departure"
        )
        self.assertEqual(
            result.itinerary.days[2].slots[0].model_dump()["slot_role"], "lodging_checkout"
        )
        self.assertIn((HOTEL_1, SIGHT_1), travel.calls)
        self.assertIn((SIGHT_1, HOTEL_1), travel.calls)
        self.assertEqual(result.validation.summary.total_activity_minutes, {1: 90, 2: 90, 3: 90})

    async def test_ac3_routing_failure_on_hotel_leg_marks_unverified_without_guessing(self) -> None:
        day1 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_luggage_dropoff"),
            _draft_stop(SIGHT_1, (9, 30), (11, 0), role="activity"),
            _draft_stop(HOTEL_1, (19, 0), (19, 30), role="lodging_return"),
        ]
        day2 = [
            _draft_stop(HOTEL_1, (8, 30), (8, 45), role="lodging_departure"),
            _draft_stop(SIGHT_2, (9, 15), (10, 45), role="activity"),
            _draft_stop(HOTEL_1, (19, 0), (19, 30), role="lodging_return"),
        ]
        day3 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_checkout"),
            _draft_stop(SIGHT_3, (9, 30), (11, 0), role="activity"),
        ]
        agent, _, _ = _build_planner(
            [
                PlannerDraft(
                    days=[
                        PlannerDraftDay(day_number=1, stops=day1),
                        PlannerDraftDay(day_number=2, stops=day2),
                        PlannerDraftDay(day_number=3, stops=day3),
                    ]
                )
            ],
            travel_error=ToolError("unavailable", "openrouteservice"),
        )

        result = await agent.plan(
            _profile(days=3, lodging={"mode": "selected", "accommodation_poi_id": HOTEL_1}),
            trip_id=uuid4(),
        )
        return_slot = result.itinerary.days[0].slots[2]
        self.assertIsNone(return_slot.travel_minutes_from_prev)
        self.assertEqual(return_slot.travel_status, "unverified")
        self.assertIn("travel_time_unverified", [v.rule for v in result.validation.violations])

    async def test_missing_lodging_draft_triggers_repair_round(self) -> None:
        bad_day1 = [_draft_stop(SIGHT_1, (9, 0), (11, 0), role="activity")]
        bad_day2 = [_draft_stop(SIGHT_3, (9, 0), (11, 0), role="activity")]
        good_day1 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_luggage_dropoff"),
            _draft_stop(SIGHT_1, (9, 30), (11, 0), role="activity"),
            _draft_stop(HOTEL_1, (19, 0), (19, 30), role="lodging_return"),
        ]
        good_day2 = [
            _draft_stop(HOTEL_1, (8, 30), (9, 0), role="lodging_checkout"),
            _draft_stop(SIGHT_3, (9, 30), (11, 0), role="activity"),
        ]
        agent, model, _ = _build_planner(
            [
                PlannerDraft(
                    days=[
                        PlannerDraftDay(day_number=1, stops=bad_day1),
                        PlannerDraftDay(day_number=2, stops=bad_day2),
                    ]
                ),
                PlannerDraft(
                    days=[
                        PlannerDraftDay(day_number=1, stops=good_day1),
                        PlannerDraftDay(day_number=2, stops=good_day2),
                    ]
                ),
            ]
        )

        result = await agent.plan(_profile(days=2, lodging={"mode": "auto"}), trip_id=uuid4())
        self.assertEqual(result.planner_rounds, 2)
        self.assertIn("lodging_missing_accommodation", str(model.inputs[1][-1].content))


class LodgingReplanAndPrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_replan_preserves_hotel_activity_without_locking_lodging(self) -> None:
        profile = _profile(days=2, lodging={"mode": "none"})
        hotel_visit = _slot("d1-s1", HOTEL_1, (10, 0), (11, 0), slot_role="activity")
        preserved = DayPlanDTO(day_number=1, date=START_DATE, slots=(hotel_visit,))
        itinerary = ItineraryDTO(
            destination_id="da-lat",
            days=(
                preserved,
                DayPlanDTO(
                    day_number=2,
                    date=START_DATE + timedelta(days=1),
                    slots=(_slot("d2-s1", SIGHT_1, (10, 0), (11, 0), slot_role="activity"),),
                ),
            ),
        )
        state = TripState(
            profile=profile,
            itinerary={"itinerary": itinerary.model_dump(mode="json")},
            completed_slot_ids=[hotel_visit.slot_id],
        )
        service = TripPlanningService(AsyncMock())
        for mode in (None, "none"):
            with self.subTest(mode=mode):
                request = trip_dto.ReplanItineraryRequest(
                    expected_version=5, target_days=(2,), lodging_mode=mode
                )
                context = await service._prepare_replan_context("da-lat", state, request)
                self.assertEqual(context.profile.planning_lodging().mode, "none")
                self.assertEqual(context.full_preserved_days, {1: preserved})
                self.assertEqual(context.full_locked_slots, {hotel_visit.slot_id: hotel_visit})

    def _saved_lodging_state(
        self,
        *,
        hotel_poi_id: str = HOTEL_1,
        completed_slot_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        itinerary = _valid_3day_lodging_itinerary(hotel_poi_id=hotel_poi_id)
        profile = _profile(
            days=3,
            lodging={"mode": "selected", "accommodation_poi_id": hotel_poi_id},
        ).model_dump(mode="json")
        return {
            "profile": profile,
            "itinerary_confirmation": "confirmed",
            "completed_slot_ids": list(completed_slot_ids or []),
            "itinerary": {
                "itinerary": itinerary.model_dump(mode="json"),
                "validation": ItineraryValidator()
                .validate(itinerary, trip_profile=_profile(days=3))
                .model_dump(mode="json"),
            },
        }

    def test_ac4_handoff_case_c_sanitize_replan_instruction_lodging_intents_and_negations(
        self,
    ) -> None:
        sanitized = sanitize_replan_instruction(
            "Ghé khách sạn Ana Mandara gửi đồ trước khi đi chơi và quay về khách sạn cuối ngày, email test@example.com"
        )
        self.assertNotIn("Ana Mandara", sanitized)
        self.assertNotIn("test@example.com", sanitized)
        self.assertNotIn("Ghé khách sạn", sanitized)
        self.assertNotEqual(
            sanitized,
            "Apply only verified destination facts and keep the current itinerary structure.",
        )

        for negated in (
            "Không cần ghé khách sạn gửi đồ trước khi đi chơi",
            "Đừng quay về khách sạn cuối ngày",
        ):
            with self.subTest(negated=negated):
                self.assertEqual(
                    sanitize_replan_instruction(negated),
                    "Apply only verified destination facts and keep the current itinerary structure.",
                )

    def test_ac4_replan_request_accepts_structured_lodging_and_forbids_extra_fields(self) -> None:
        req = trip_dto.ReplanItineraryRequest.model_validate(
            {
                "expected_version": 5,
                "lodging_mode": "selected",
                "accommodation_poi_id": HOTEL_2,
                "drop_off_or_checkin_before_sightseeing": False,
            }
        )
        self.assertEqual(req.model_dump()["lodging_mode"], "selected")
        self.assertEqual(req.model_dump()["accommodation_poi_id"], HOTEL_2)
        self.assertFalse(req.model_dump()["drop_off_or_checkin_before_sightseeing"])

        with self.assertRaises(ValidationError):
            trip_dto.ReplanItineraryRequest.model_validate(
                {
                    "expected_version": 5,
                    "lodging_mode": "selected",
                    "user_id": "user-b",
                }
            )

    async def test_ac4_replan_locks_existing_hotel_and_rejects_invalid_or_conflicting_overrides(
        self,
    ) -> None:
        # 1. Invalid accommodation_poi_id (wrong destination, missing, non-accommodation) -> 422 before model
        for bad_poi in ("nha-trang:poi:026", "da-lat:poi:999", SIGHT_1):
            with self.subTest(bad_poi=bad_poi):
                log: list[str] = []
                trips = FakeTripService(log, self._saved_lodging_state())
                service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
                body = trip_dto.ReplanItineraryRequest.model_validate(
                    {
                        "expected_version": 5,
                        "lodging_mode": "selected",
                        "accommodation_poi_id": bad_poi,
                    }
                )
                with (
                    patch(f"{PLANNING}.create_agent_runtime") as runtime,
                    self.assertRaises(HTTPException) as err,
                ):
                    await service.replan_itinerary("user-a", trips.row.trip_id, body)
                self.assertEqual(err.exception.status_code, 422)
                runtime.assert_not_called()
                self.assertEqual(trips.update_calls, [])

        # 2. Override conflicting with completed slot or preserved day hotel -> 409 without mutating state
        for completed, target_days, override_payload in (
            (["d1-s1"], (1, 2, 3), {"lodging_mode": "selected", "accommodation_poi_id": HOTEL_2}),
            ([], (2,), {"lodging_mode": "selected", "accommodation_poi_id": HOTEL_2}),
            ([], (2,), {"lodging_mode": "none"}),
        ):
            with self.subTest(
                completed=completed, target_days=target_days, override_payload=override_payload
            ):
                log = []
                trips = FakeTripService(
                    log, self._saved_lodging_state(completed_slot_ids=completed)
                )
                service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
                body = trip_dto.ReplanItineraryRequest.model_validate(
                    {"expected_version": 5, "target_days": target_days, **override_payload}
                )
                with (
                    patch(f"{PLANNING}.create_agent_runtime") as runtime,
                    self.assertRaises(HTTPException) as err,
                ):
                    await service.replan_itinerary("user-a", trips.row.trip_id, body)
                self.assertEqual(err.exception.status_code, 409)
                runtime.assert_not_called()
                self.assertEqual(trips.update_calls, [])

        # 3. Default replan without override locks HOTEL_1 and preserves slot_role in previous_draft
        log = []
        trips = FakeTripService(log, self._saved_lodging_state())
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        planned = _valid_3day_lodging_itinerary(hotel_poi_id=HOTEL_1)
        planner = SimpleNamespace(
            plan=AsyncMock(
                return_value=PlanningResult(
                    itinerary=planned,
                    validation=ItineraryValidator().validate(
                        planned, trip_profile=_profile(days=3)
                    ),
                    planner_rounds=1,
                    weather_status={START_DATE: "available"},
                    skill_version="1.2.0",
                )
            )
        )
        review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5, target_days=(2,), preferences=("indoor",)
                ),
            )
        call_kwargs = planner.plan.call_args.kwargs
        passed_profile = planner.plan.call_args.args[0]
        self.assertEqual(passed_profile.model_dump()["lodging"]["accommodation_poi_id"], HOTEL_1)
        self.assertEqual(
            call_kwargs["previous_draft"].days[0].stops[0].model_dump()["role"],
            "lodging_luggage_dropoff",
        )


class LodgingManualEditAndCandidateParityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.log: list[str] = []
        itinerary = _valid_3day_lodging_itinerary()
        self.state: dict[str, Any] = {
            "profile": _profile(
                days=3, lodging={"mode": "selected", "accommodation_poi_id": HOTEL_1}
            ).model_dump(mode="json"),
            "itinerary_confirmation": "draft",
            "itinerary": {
                "itinerary": itinerary.model_dump(mode="json"),
                "validation": ItineraryValidator()
                .validate(itinerary, trip_profile=_profile(days=3))
                .model_dump(mode="json"),
            },
        }
        self.original = copy.deepcopy(self.state)
        self.row = SimpleNamespace(
            trip_id=uuid4(),
            version=5,
            destination_id="da-lat",
            status="draft",
            state_json=self.state,
        )
        self.service = TripService(FakeSession(self.log))
        self.service.get_trip = AsyncMock(return_value=self.row)
        self.service.update_trip_state = AsyncMock(return_value=SimpleNamespace(version=6))
        self._weather_patch = patch(
            "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
            AsyncMock(side_effect=_FakeWeather().__call__),
        )
        self._travel_patch = patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
            AsyncMock(side_effect=_FakeTravel().__call__),
        )
        self._weather_patch.start()
        self._travel_patch.start()
        self.addCleanup(self._weather_patch.stop)
        self.addCleanup(self._travel_patch.stop)

    async def test_ac5_patch_supports_slot_role_and_rejects_lodging_breaking_edits(self) -> None:
        adapter = TypeAdapter(trip_dto.PatchItineraryRequest)

        # Removing final day checkout fails validation (applied=False, version unchanged)
        remove_co = adapter.validate_python(
            {"kind": "remove_slot", "expected_version": 5, "slot_id": "d3-s1"}
        )
        res_remove = await self.service.patch_itinerary("user-a", self.row.trip_id, remove_co)
        self.assertFalse(res_remove.applied)
        self.assertEqual(res_remove.version, 5)
        self.assertIn(
            "lodging_missing_checkout", [v.rule for v in res_remove.validation.violations]
        )
        self.service.update_trip_state.assert_not_called()

        # Replacing Day 2 return hotel with HOTEL_2 fails inconsistent accommodation
        swap_hotel = adapter.validate_python(
            {"kind": "replace_poi", "expected_version": 5, "slot_id": "d2-s3", "poi_id": HOTEL_2}
        )
        res_swap = await self.service.patch_itinerary("user-a", self.row.trip_id, swap_hotel)
        self.assertFalse(res_swap.applied)
        self.assertIn(
            "lodging_inconsistent_accommodation",
            [v.rule for v in res_swap.validation.violations],
        )

        # Adding lodging_return after lodging_checkout on Day 3 fails
        add_after_co = adapter.validate_python(
            {
                "kind": "add_slot",
                "expected_version": 5,
                "day_number": 3,
                "poi_id": HOTEL_1,
                "start_time": "19:00",
                "end_time": "19:30",
                "slot_role": "lodging_return",
            }
        )
        res_add = await self.service.patch_itinerary("user-a", self.row.trip_id, add_after_co)
        self.assertFalse(res_add.applied)
        self.assertIn(
            "lodging_return_after_checkout", [v.rule for v in res_add.validation.violations]
        )
        self.assertEqual(self.state, self.original)

    async def test_ac5_validate_itinerary_candidate_and_confirm_enforce_lodging(self) -> None:
        now = datetime.now(UTC)
        trip_id = uuid4()
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Dalat Trip",
            start_date=START_DATE,
            end_date=START_DATE + timedelta(days=1),
            status="draft",
            version=5,
            state_json=self.state,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[trip_row], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeather(),
            travel=_FakeTravel(),  # type: ignore[arg-type]
            session=session,  # type: ignore[arg-type]
        )
        tool = registry.require(
            "validate_itinerary_candidate",
            AuthenticatedRunContext(user_id="user-a", trip_id=trip_id, destination_id="da-lat"),
        )
        out = await tool.ainvoke(
            {
                "days": [
                    {
                        "day_number": 1,
                        "stops": [
                            {
                                "poi_id": SIGHT_1,
                                "start_time": "09:00",
                                "end_time": "10:30",
                                "slot_role": "activity",
                            }
                        ],
                    },
                    {
                        "day_number": 2,
                        "stops": [
                            {
                                "poi_id": SIGHT_3,
                                "start_time": "09:00",
                                "end_time": "10:30",
                                "slot_role": "activity",
                            }
                        ],
                    },
                ]
            }
        )
        self.assertFalse(out.is_valid)
        self.assertIn("lodging_missing_accommodation", [v.rule for v in out.violations])

        # confirm_itinerary rejects invalid lodging validation status with 422
        invalid_state = copy.deepcopy(self.state)
        invalid_state["itinerary"]["validation"]["status"] = "invalid"
        invalid_state["itinerary"]["validation"]["is_valid"] = False
        invalid_state["itinerary"]["validation"]["violations"] = [
            {
                "rule": "lodging_missing_accommodation",
                "severity": "error",
                "slot_ref": None,
                "message": "Multi-day itinerary requires accommodation.",
                "suggestion": "Add accommodation.",
            }
        ]
        confirm_row = SimpleNamespace(
            trip_id=trip_id,
            version=5,
            destination_id="da-lat",
            status="draft",
            state_json=invalid_state,
        )
        confirm_service = TripService(FakeSession(self.log))
        confirm_service.get_trip = AsyncMock(return_value=confirm_row)
        confirm_service.update_trip_state = AsyncMock()
        with self.assertRaises(HTTPException) as confirm_err:
            await confirm_service.confirm_itinerary(
                "user-a",
                trip_id,
                expected_version=5,
            )
        self.assertEqual(confirm_err.exception.status_code, 422)
        confirm_service.update_trip_state.assert_not_called()


class LodgingIntakeClarificationAndAsyncReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_ac6_start_itinerary_run_prompts_accommodation_without_llm_and_resolves_deterministically(
        self,
    ) -> None:
        for lang, hotel_name, auto_label, none_label in (
            ("vi", "Ana Mandara Villas", "Để AI gợi ý chỗ nghỉ phù hợp", "Không cần lưu trú"),
            (
                "en",
                "Ana Mandara Villas Dalat",
                "Let AI suggest suitable accommodation",
                "No accommodation needed",
            ),
        ):
            with self.subTest(lang=lang):
                log: list[str] = []
                profile = _profile(days=3, lodging=None, language=lang).model_dump(mode="json")
                trips = FakeTripService(log, {"profile": profile})
                service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]

                with patch(f"{PLANNING}.create_agent_runtime") as runtime:
                    status = await service.start_itinerary_run(
                        "user-a",
                        trips.row.trip_id,
                        CreateItineraryRequest(expected_version=5),
                    )
                runtime.assert_not_called()
                self.assertEqual(status.status, "needs_clarification")
                self.assertEqual(status.model_dump()["trip_version"], 6)
                self.assertEqual(len(status.clarification_questions), 1)
                q = status.clarification_questions[0]
                self.assertEqual(q.field, "accommodation")
                self.assertFalse(q.allow_custom_input)
                self.assertIn(hotel_name, q.suggested_options)
                self.assertIn(auto_label, q.suggested_options)
                self.assertIn(none_label, q.suggested_options)

                # Deterministic answer -> selected hotel
                updated_profile = apply_clarification_answers(
                    _profile(days=3, lodging=None, language=lang),
                    (q,),
                    [ClarificationAnswer(question_id=q.question_id, value=hotel_name)],
                )
                self.assertEqual(updated_profile.route, "plan")
                self.assertEqual(
                    updated_profile.model_dump()["lodging"],
                    {
                        "mode": "selected",
                        "accommodation_poi_id": HOTEL_1,
                        "drop_off_or_checkin_before_sightseeing": True,
                    },
                )

                # Deterministic answer -> auto & none modes
                for option_label, expected_mode in ((auto_label, "auto"), (none_label, "none")):
                    mode_profile = apply_clarification_answers(
                        _profile(days=3, lodging=None, language=lang),
                        (q,),
                        [ClarificationAnswer(question_id=q.question_id, value=option_label)],
                    )
                    self.assertEqual(mode_profile.route, "plan")
                    self.assertEqual(mode_profile.model_dump()["lodging"]["mode"], expected_mode)
                    self.assertIsNone(mode_profile.model_dump()["lodging"]["accommodation_poi_id"])

                # Unrecognized answer -> ValueError (mapped to 409 by TripProfileService)
                with self.assertRaises(ValueError):
                    apply_clarification_answers(
                        _profile(days=3, lodging=None, language=lang),
                        (q,),
                        [ClarificationAnswer(question_id=q.question_id, value="Random Motel")],
                    )

    def test_ac6_preferred_accommodation_poi_auto_binds_lodging(self) -> None:
        profile, _ = profile_from_structured(
            TripProfileInput(
                start_date=START_DATE,
                end_date=START_DATE + timedelta(days=2),
                travelers=Travelers(adults=2),
                selected_poi_ids=[HOTEL_1, SIGHT_1],
            ),
            selected_destination_id="da-lat",
            language="vi",
        )
        self.assertEqual(profile.model_dump()["lodging"]["mode"], "selected")
        self.assertEqual(profile.model_dump()["lodging"]["accommodation_poi_id"], HOTEL_1)

    async def test_ac6_async_replan_run_forwards_review_metadata(self) -> None:
        import asyncio

        from src.agentic.workflows.review.graph import ReviewWorkflowResult
        from src.shared.review_dto import ReviewReportResponse

        log: list[str] = []
        itinerary = _valid_3day_lodging_itinerary()
        state: dict[str, Any] = {
            "profile": _profile(
                days=3, lodging={"mode": "selected", "accommodation_poi_id": HOTEL_1}
            ).model_dump(mode="json"),
            "itinerary_confirmation": "confirmed",
            "itinerary": {
                "itinerary": itinerary.model_dump(mode="json"),
                "validation": ItineraryValidator()
                .validate(itinerary, trip_profile=_profile(days=3))
                .model_dump(mode="json"),
            },
        }
        trips = FakeTripService(log, state)
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        planned = PlanningResult(
            itinerary=itinerary,
            validation=ItineraryValidator().validate(itinerary, trip_profile=_profile(days=3)),
            planner_rounds=1,
            weather_status={START_DATE: "available"},
            skill_version="1.2.0",
        )
        planner = SimpleNamespace(plan=AsyncMock(return_value=planned))
        review_round_result = ReviewWorkflowResult(
            review_round=2,
            reports=(
                ReviewReportResponse.model_validate(
                    {"reviewer": "local_expert", "verdict": "approve", "findings": ()}
                ),
                ReviewReportResponse.model_validate(
                    {"reviewer": "budget_checker", "verdict": "approve", "findings": ()}
                ),
                ReviewReportResponse.model_validate(
                    {
                        "reviewer": "safety_reviewer",
                        "verdict": "request_changes",
                        "findings": [
                            {
                                "slot_ref": "d1-s1",
                                "severity": "high",
                                "rule": "safety",
                                "message": "Needs safety adjustment.",
                                "suggestion": "Adjust schedule.",
                            }
                        ],
                    }
                ),
            ),
            missing_reviewers=(),
            errors={},
        )
        review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(review_round_result,),
                    review_rounds_completed=2,
                    requires_user_attention=True,
                    unresolved_high_findings=True,
                )
            )
        )
        with (
            patch(f"{PLANNING}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_replan_run(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(expected_version=5, preferences=("indoor",)),
            )
            snapshot = started
            for _ in range(40):
                snapshot = await service.get_itinerary_run(
                    "user-a", trips.row.trip_id, started.run_id
                )
                if snapshot.status != "running":
                    break
                await asyncio.sleep(0.02)

        self.assertEqual(snapshot.status, "completed")
        assert snapshot.result is not None
        self.assertEqual(snapshot.result.review_round, 2)
        self.assertTrue(snapshot.result.review_complete)
        self.assertTrue(snapshot.result.requires_user_attention)
        self.assertTrue(snapshot.result.has_high_findings)

    def test_ac8_run_eval_uc01_da_lat_nature_succeeds(self) -> None:
        completed = subprocess.run(
            [sys.executable, "scripts/run_eval.py", "--case-id", "uc01-da-lat-nature-v1"],
            cwd=REPOSITORY_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["case_id"], "uc01-da-lat-nature-v1")
        self.assertEqual(payload["status"], "pass")


def _weather_req(target_date: date) -> WeatherForecastRequest:
    return WeatherForecastRequest(destination_id="da-lat", date=target_date)


class LodgingHttpEntrypointParityTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        database = patch.dict(app.dependency_overrides, {get_db: lambda: AsyncMock()})
        database.start()
        self.addCleanup(database.stop)
        self.client = TestClient(app, raise_server_exceptions=False)

    def test_http_replan_and_patch_accept_lodging_fields_and_forbid_spoofing(self) -> None:
        trip_id = uuid4()
        replan_spoof = self.client.post(
            f"/api/trips/{trip_id}/itinerary/replan",
            headers=bearer_headers("user-a"),
            json={
                "expected_version": 5,
                "lodging_mode": "selected",
                "accommodation_poi_id": HOTEL_1,
                "user_id": "user-b",
            },
        )
        self.assertEqual(replan_spoof.status_code, 422)

        patch_spoof = self.client.patch(
            f"/api/trips/{trip_id}/itinerary",
            headers=bearer_headers("user-a"),
            json={
                "kind": "add_slot",
                "expected_version": 5,
                "day_number": 1,
                "poi_id": HOTEL_1,
                "start_time": "14:00",
                "end_time": "14:30",
                "slot_role": "lodging_checkin",
                "user_id": "user-b",
            },
        )
        self.assertEqual(patch_spoof.status_code, 422)
