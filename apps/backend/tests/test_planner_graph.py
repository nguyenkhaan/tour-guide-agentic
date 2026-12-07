# Kiểm tra planner graph: nháp từ model, dữ kiện từ server/tool, validator và vòng sửa tối đa bốn lần.
import json
import unittest
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any
from uuid import uuid4

import httpx
from langchain_core.runnables import RunnableLambda

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import TokenCount
from src.agentic.runtime.compaction import SUMMARY_PREAMBLE
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import ContextBudget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import (
    MAX_PLANNER_ROUNDS,
    PlannerCompaction,
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning.nodes.draft_itinerary import (
    build_planner_input,
    build_planner_payload,
)
from src.agentic.workflows.planning.review_adapter import PlannerReviewAdapter
from src.services.destination_registry import DestinationRegistry
from src.shared.review_dto import ReviewReportResponse
from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import TripState

START = date(2026, 12, 20)


def _stop(poi_id: str, start: tuple[int, int], end: tuple[int, int]) -> PlannerDraftStop:
    return PlannerDraftStop(poi_id=poi_id, start_time=time(*start), end_time=time(*end))


def _draft(*day_stops: list[PlannerDraftStop]) -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(day_number=index + 1, stops=stops)
            for index, stops in enumerate(day_stops)
        ]
    )


def _valid_day() -> list[PlannerDraftStop]:
    return [
        _stop("da-lat:poi:001", (8, 30), (10, 0)),
        _stop("da-lat:poi:003", (10, 30), (12, 0)),
    ]


def _overlapping_day() -> list[PlannerDraftStop]:
    return [
        _stop("da-lat:poi:001", (8, 30), (10, 0)),
        _stop("da-lat:poi:003", (9, 30), (11, 0)),
    ]


def _profile(*, children: list[int] | None = None, start: date = START) -> TripProfile:
    return TripProfile.model_validate(
        {
            "destination_id": "da-lat",
            "start_date": start,
            "end_date": start + timedelta(days=2),
            "travelers": {"adults": 2, "children": children or []},
            "budget_vnd": {"total": 5_000_000},
            "interests": ["nature", "history"],
            "pace": "relaxed",
            "transport": "motorbike",
            "lodging": {"mode": "none"},
            "missing_info": [],
            "route": "plan",
        }
    )


class _Model:
    def __init__(self, outputs: list[PlannerDraft | Exception]) -> None:
        self.outputs = outputs
        self.inputs: list[Any] = []

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(value: Any) -> PlannerDraft:
            self.inputs.append(value)
            output = self.outputs[min(len(self.inputs), len(self.outputs)) - 1]
            if isinstance(output, Exception):
                raise output
            return output

        return RunnableLambda(invoke)

    def all_content(self) -> str:
        return "\n".join(str(message.content) for call in self.inputs for message in call)


class _Weather:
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


class _Travel:
    def __init__(self, error: ToolError | None = None) -> None:
        self.error = error
        self.calls = 0
        self.requests: list[TravelTimeRequest] = []

    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        self.calls += 1
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=4000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


def _agent(
    outputs: list[PlannerDraft | Exception],
    *,
    travel_error: ToolError | None = None,
    real_weather: bool = False,
    destinations: DestinationRegistry | None = None,
) -> tuple[Any, _Model, list[TraceEvent]]:
    context = AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")
    events: list[TraceEvent] = []

    async def sink(event: TraceEvent) -> None:
        events.append(event)

    model = _Model(outputs)
    runtime = AgentRuntime(
        context=context,
        model=model,  # type: ignore[arg-type]
        trace=TraceRecorder(context, sink),
        model_provider="fake",
        model_name="fake-planner",
    )
    destinations = destinations or DestinationRegistry()
    weather: Any = (
        WeatherForecastTool(
            destinations, ProviderHttpClient(httpx.MockTransport(lambda r: httpx.Response(500)))
        )
        if real_weather
        else _Weather()
    )
    travel = _Travel(travel_error)
    tools = AgentToolRegistry(
        destinations,
        PoiSearchTool(destinations),
        weather,
        travel=travel,  # type: ignore[arg-type]
    )
    agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
    agent.travel_fake = travel  # type: ignore[attr-defined]
    return agent, model, events


def _slot_ids(result: Any) -> list[str]:
    return [slot.poi_id for day in result.itinerary.days for slot in day.slots]


class _SundayClosure(DestinationRegistry):
    def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
        return [
            {
                **poi,
                "opening_hours": "Mo-Sa 16:00-21:00; Su off",
                "opening_hours_status": "verified",
            }
            if poi["poi_id"] == "da-lat:poi:021"
            else poi
            for poi in super().list_pois(destination_id)
        ]


class PlannerGraphTests(unittest.IsolatedAsyncioTestCase):
    async def test_repairs_opening_window_and_travel_together_on_one_day_trip(self) -> None:
        stops = [
            _stop("da-lat:poi:001", (14, 45), (15, 50)),
            _stop("da-lat:poi:021", (15, 55), (16, 55)),
        ]
        agent, _, _ = _agent([_draft(stops)])
        result = await agent.plan(
            _profile().model_copy(update={"end_date": START}), trip_id=uuid4()
        )

        self.assertTrue(result.validation.is_valid)
        self.assertEqual(result.planner_rounds, 1)
        first, second = result.itinerary.days[0].slots
        self.assertEqual(
            (first.end_time, second.start_time, second.end_time),
            (time(15, 50), time(16, 5), time(17, 5)),
        )

    async def test_prunes_closed_optional_stop_and_re_enriches_new_leg_on_final_round(self) -> None:
        stops = [
            _stop("da-lat:poi:001", (8, 30), (10, 0)),
            _stop("da-lat:poi:021", (10, 5), (11, 0)),
            _stop("da-lat:poi:003", (11, 5), (12, 0)),
        ]
        for required in ((), ("da-lat:poi:021",)):
            with self.subTest(required=required):
                agent, model, _ = _agent([_draft(stops)], destinations=_SundayClosure())
                result = await agent.plan(
                    _profile().model_copy(update={"end_date": START}),
                    trip_id=uuid4(),
                    must_include_poi_ids=required,
                )
                self.assertEqual(result.planner_rounds, 4)
                self.assertEqual(result.validation.is_valid, not required)
                self.assertIn(
                    "Verified windows for 2026-12-20: closed all day", model.all_content()
                )
                new_leg = ("da-lat:poi:001", "da-lat:poi:003")
                fetched_legs = [
                    (request.from_poi_id, request.to_poi_id)
                    for request in agent.travel_fake.requests
                ]
                self.assertEqual(fetched_legs.count(new_leg), 0 if required else 1)
                if not required:
                    self.assertEqual(_slot_ids(result), list(new_leg))
                    self.assertEqual(result.itinerary.days[0].slots[1].travel_minutes_from_prev, 15)

    async def test_compacts_unverified_stop_to_respect_lodging_checkout_time(self) -> None:
        hotel = "da-lat:poi:026"

        class _UnverifiedHours(DestinationRegistry):
            def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
                return [
                    {**poi, "opening_hours": None, "opening_hours_status": "unverified"}
                    if poi["poi_id"] == "da-lat:poi:001"
                    else poi
                    for poi in super().list_pois(destination_id)
                ]

        arrival = [
            _stop(hotel, (14, 0), (14, 30)).model_copy(update={"role": "lodging_checkin"}),
            _stop("da-lat:poi:001", (14, 45), (15, 45)),
            _stop(hotel, (17, 0), (17, 30)).model_copy(update={"role": "lodging_return"}),
        ]
        checkout = [
            _stop(hotel, (8, 0), (8, 15)).model_copy(update={"role": "lodging_departure"}),
            _stop("da-lat:poi:001", (9, 30), (11, 45)),
            _stop(hotel, (11, 50), (12, 15)).model_copy(update={"role": "lodging_checkout"}),
        ]
        agent, _, _ = _agent([_draft(arrival, checkout)], destinations=_UnverifiedHours())
        profile = _profile().model_copy(
            update={"end_date": START + timedelta(days=1), "lodging": None}
        )

        result = await agent.plan(profile, trip_id=uuid4())

        self.assertTrue(result.validation.is_valid)
        self.assertEqual(result.planner_rounds, 1)
        day2_checkout = result.itinerary.days[1].slots[-1]
        self.assertLessEqual(day2_checkout.end_time, time(12, 0))

    async def test_no_interests_still_supplies_sightseeing_candidates(self) -> None:
        agent, model, _ = _agent([_draft(*[_valid_day()] * 3)])
        profile = _profile().model_copy(update={"interests": []})

        await agent.plan(profile, trip_id=uuid4())

        candidates = json.loads(model.inputs[0][-1].content)["candidates"]
        self.assertGreaterEqual(sum(item["category"] == "sightseeing" for item in candidates), 3)

    async def test_lodging_draft_repairs_verified_travel_gap_without_changing_stops(self) -> None:
        hotel = "da-lat:poi:026"
        arrival = [
            _stop(hotel, (14, 0), (14, 30)).model_copy(update={"role": "lodging_checkin"}),
            _stop("da-lat:poi:001", (14, 30), (15, 30)),
            _stop(hotel, (17, 0), (17, 30)).model_copy(update={"role": "lodging_return"}),
        ]
        checkout = [
            _stop(hotel, (8, 0), (8, 30)).model_copy(update={"role": "lodging_checkout"}),
            _stop("da-lat:poi:001", (9, 0), (10, 0)),
        ]
        agent, _, _ = _agent([_draft(arrival, checkout)])
        profile = _profile().model_copy(
            update={"end_date": START + timedelta(days=1), "lodging": None}
        )

        result = await agent.plan(profile, trip_id=uuid4())

        self.assertTrue(result.validation.is_valid)
        self.assertEqual(result.planner_rounds, 1)
        corrected = result.itinerary.days[0].slots[1]
        self.assertEqual(
            (corrected.poi_id, corrected.start_time, corrected.end_time),
            ("da-lat:poi:001", time(14, 45), time(15, 45)),
        )
        self.assertEqual(result.itinerary.days[0].slots[-1].start_time, time(17, 0))

    async def test_valid_first_draft_finishes_in_one_round(self) -> None:
        agent, _, events = _agent([_draft(_valid_day(), _valid_day(), _valid_day())])

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(result.planner_rounds, 1)
        self.assertEqual(len(result.itinerary.days), 3)
        first = result.itinerary.days[0].slots[0]
        self.assertEqual(first.opening_hours, "Mo-Su 07:30-16:30")
        self.assertEqual(first.poi_name, "Thác Datanla")
        self.assertEqual(first.cost_vnd, 160_000)
        self.assertEqual(result.itinerary.days[1].date, START + timedelta(days=1))
        second = result.itinerary.days[0].slots[1]
        self.assertEqual((second.travel_minutes_from_prev, second.travel_mode), (15, "driving-car"))
        self.assertNotEqual(result.validation.status, "invalid")
        self.assertEqual(result.skill_version, "1.2.0")
        self.assertIn("skill_call", {event.event_type for event in events})

    async def test_travel_legs_are_children_of_the_skill_call(self) -> None:
        agent, _, events = _agent([_draft(*[_valid_day()] * 3)])

        await agent.plan(_profile(), trip_id=uuid4())

        skill_ids = {event.event_id for event in events if event.event_type == "skill_call"}
        legs = [
            event
            for event in events
            if event.event_type == "tool_call" and event.payload.tool_name == "get_travel_time"
        ]
        self.assertTrue(legs)
        self.assertTrue(all(event.parent_event_id in skill_ids for event in legs))

    async def test_invalid_draft_is_repaired_with_feedback(self) -> None:
        agent, model, _ = _agent(
            [_draft(_overlapping_day(), _valid_day(), _valid_day()), _draft(*[_valid_day()] * 3)]
        )

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(result.planner_rounds, 2)
        self.assertIn("slot_overlap", str(model.inputs[1][-1].content))

    async def test_repair_uses_latest_violations_and_verified_travel_gap(self) -> None:
        early = [_stop("da-lat:poi:021", (12, 30), (13, 30))]
        short_gap = [
            _stop("da-lat:poi:001", (8, 30), (10, 0)),
            _stop("da-lat:poi:003", (10, 5), (11, 0)),
        ]
        agent, model, _ = _agent(
            [
                _draft(early, _overlapping_day(), _valid_day()),
                _draft(short_gap, _overlapping_day(), _valid_day()),
                _draft(*[_valid_day()] * 3),
            ]
        )

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertTrue(result.validation.is_valid)
        self.assertEqual(result.planner_rounds, 3)
        first_repair = json.loads(model.inputs[1][-1].content)
        self.assertTrue(any("outside_opening_hours" in item for item in first_repair["feedback"]))
        second_repair = json.loads(model.inputs[2][-1].content)
        self.assertNotIn("outside_opening_hours", " ".join(second_repair["feedback"]))
        self.assertTrue(
            any(
                "insufficient_travel_time d1-s2" in item and "Leave at least 15 minutes" in item
                for item in second_repair["feedback"]
            )
        )
        self.assertEqual(second_repair["previous_slots"]["d1-s2"]["travel_minutes_from_prev"], 15)

    async def test_evening_only_venue_feedback_includes_opening_interval_and_previous_visit(self):
        early = [_stop("da-lat:poi:021", (12, 30), (13, 30))]
        evening = [_stop("da-lat:poi:021", (17, 0), (18, 0))]
        agent, model, _ = _agent([_draft(early, _overlapping_day(), early), _draft(*[evening] * 3)])
        result = await agent.plan(_profile(), trip_id=uuid4())
        self.assertEqual(result.planner_rounds, 2)
        self.assertTrue(result.validation.is_valid)
        payload = json.loads(model.inputs[1][-1].content)
        self.assertTrue(
            any(
                "outside_opening_hours" in item
                and "Verified windows for 2026-12-20: 16:00-21:00" in item
                for item in payload["feedback"]
            )
        )
        venue = next(item for item in payload["candidates"] if item["poi_id"] == "da-lat:poi:021")
        self.assertEqual(venue["opening_hours"], "Mo-Su 16:00-21:00")
        self.assertEqual(payload["previous_draft"]["days"][0]["stops"][0]["start_time"], "12:30:00")

    async def test_repair_slot_references_remain_identifiable_after_a_stop_is_dropped(self):
        early = _stop("da-lat:poi:021", (12, 30), (13, 30))
        invalid = [_stop("da-lat:poi:unknown", (9, 0), (10, 0)), early]
        repaired = [_stop("da-lat:poi:021", (17, 0), (18, 0))]
        agent, model, _ = _agent(
            [
                _draft(invalid, _overlapping_day(), _valid_day()),
                _draft(repaired, _valid_day(), _valid_day()),
            ]
        )
        result = await agent.plan(_profile(), trip_id=uuid4())
        self.assertTrue(result.validation.is_valid)
        payload = json.loads(model.inputs[1][-1].content)
        self.assertEqual(
            payload["previous_draft"]["days"][0]["stops"][0]["poi_id"], "da-lat:poi:unknown"
        )
        self.assertTrue(any("outside_opening_hours d1-s1" in item for item in payload["feedback"]))
        self.assertEqual(
            payload["previous_slots"]["d1-s1"],
            {
                "day_number": 1,
                "poi_id": "da-lat:poi:021",
                "start_time": "12:30",
                "end_time": "13:30",
                "role": None,
            },
        )

    async def test_reviewer_repair_receives_slot_ids_from_reviewed_itinerary(self):
        agent, model, _ = _agent([_draft(*[_valid_day()] * 3)])
        profile, trip_id = _profile(), uuid4()
        original = await agent.plan(profile, trip_id=trip_id)
        reviewed_slot = original.itinerary.days[0].slots[0]
        adapter = PlannerReviewAdapter(agent, profile, trip_id)
        review_draft = adapter.initial(original)
        finding = ReviewReportResponse.model_validate(
            {
                "reviewer": "local_expert",
                "verdict": "request_changes",
                "findings": [
                    {
                        "slot_ref": reviewed_slot.slot_id,
                        "severity": "medium",
                        "rule": "opening_hours",
                        "message": "Review the visit time.",
                        "suggestion": "Adjust this stop.",
                    }
                ],
            }
        )
        await adapter.revise_for_review_findings(review_draft, (finding,), next_review_round=2)
        payload = json.loads(model.inputs[1][-1].content)
        self.assertIn(reviewed_slot.slot_id, payload["feedback"][0])
        self.assertEqual(
            payload["previous_slots"][reviewed_slot.slot_id]["poi_id"], reviewed_slot.poi_id
        )

    async def test_stops_after_four_rounds_and_returns_best(self) -> None:
        agent, model, _ = _agent([_draft(_overlapping_day(), _valid_day(), _valid_day())])

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(result.planner_rounds, MAX_PLANNER_ROUNDS)
        self.assertEqual(len(model.inputs), MAX_PLANNER_ROUNDS)
        self.assertEqual(result.validation.status, "invalid")

    async def test_unknown_or_foreign_poi_is_dropped_and_fed_back(self) -> None:
        day = [
            *_valid_day(),
            _stop("nha-trang:poi:001", (13, 0), (14, 0)),
            _stop("da-lat:poi:999", (14, 30), (15, 0)),
        ]
        overlap_then_foreign = _draft(_overlapping_day(), day, _valid_day())
        agent, model, _ = _agent([overlap_then_foreign, _draft(*[_valid_day()] * 3)])

        result = await agent.plan(_profile(), trip_id=uuid4())

        ids = _slot_ids(result)
        self.assertNotIn("nha-trang:poi:001", ids)
        self.assertNotIn("da-lat:poi:999", ids)
        self.assertIn("unknown poi_id nha-trang:poi:001", str(model.inputs[1][-1].content))

    async def test_travel_tool_failure_marks_leg_unverified(self) -> None:
        agent, _, _ = _agent(
            [_draft(*[_valid_day()] * 3)], travel_error=ToolError("unavailable", "openrouteservice")
        )

        result = await agent.plan(_profile(), trip_id=uuid4())

        slot = result.itinerary.days[0].slots[1]
        self.assertIsNone(slot.travel_minutes_from_prev)
        self.assertEqual(slot.travel_status, "unverified")
        self.assertIn("travel_time_unverified", [v.rule for v in result.validation.violations])

    async def test_routing_outage_is_tried_once_per_run(self) -> None:
        agent, _, _ = _agent(
            [_draft(_overlapping_day(), _valid_day(), _valid_day())],
            travel_error=ToolError("timeout", "openrouteservice", retryable=True),
        )

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(result.planner_rounds, MAX_PLANNER_ROUNDS)
        self.assertEqual(agent.travel_fake.calls, 1)
        slots = [slot for day in result.itinerary.days for slot in day.slots[1:]]
        self.assertTrue(all(slot.travel_status == "unverified" for slot in slots))

    async def test_successful_legs_are_reused_across_rounds(self) -> None:
        agent, _, _ = _agent([_draft(_overlapping_day(), _valid_day(), _valid_day())])

        await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(agent.travel_fake.calls, 1)

    async def test_duplicate_day_numbers_are_dropped_and_fed_back(self) -> None:
        duplicate = PlannerDraft(
            days=[
                PlannerDraftDay(day_number=1, stops=_overlapping_day()),
                PlannerDraftDay(day_number=1, stops=_valid_day()),
                PlannerDraftDay(day_number=2, stops=_valid_day()),
                PlannerDraftDay(day_number=3, stops=_valid_day()),
            ]
        )
        agent, model, _ = _agent([duplicate, _draft(*[_valid_day()] * 3)])

        result = await agent.plan(_profile(), trip_id=uuid4())

        numbers = [day.day_number for day in result.itinerary.days]
        self.assertEqual(numbers, [1, 2, 3])
        self.assertEqual(result.planner_rounds, 2)
        self.assertIn("duplicate day_number 1", str(model.inputs[1][-1].content))

    async def test_stops_outside_day_window_are_dropped_and_fed_back(self) -> None:
        late_day = [*_valid_day(), _stop("da-lat:poi:002", (21, 30), (22, 30))]
        early_day = [_stop("da-lat:poi:002", (3, 0), (4, 0)), *_valid_day()]
        agent, model, _ = _agent(
            [_draft(_overlapping_day(), late_day, early_day), _draft(*[_valid_day()] * 3)]
        )

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertNotIn("da-lat:poi:002", _slot_ids(result))
        feedback = str(model.inputs[1][-1].content)
        self.assertIn("outside 08:00-21:00", feedback)

    async def test_timezone_aware_draft_times_become_destination_local(self) -> None:
        vietnam = timezone(timedelta(hours=7))
        day = [
            PlannerDraftStop(
                poi_id="da-lat:poi:001",
                start_time=time(8, 30, tzinfo=vietnam),
                end_time=time(10, 0, tzinfo=vietnam),
            ),
            PlannerDraftStop.model_validate(
                {"poi_id": "da-lat:poi:003", "start_time": "10:30:00Z", "end_time": "12:00:00Z"}
            ),
        ]
        agent, _, _ = _agent([_draft(day, _valid_day(), _valid_day())])

        result = await agent.plan(_profile(), trip_id=uuid4())

        slots = result.itinerary.days[0].slots
        self.assertEqual(
            [(slot.start_time, slot.end_time) for slot in slots],
            [
                (time(8, 30), time(10, 0)),
                (time(10, 30), time(12, 0)),
            ],
        )
        self.assertTrue(all(slot.start_time.tzinfo is None for slot in slots))
        self.assertEqual(result.planner_rounds, 1)

    async def test_plan_marks_weather_unavailable_beyond_forecast_window(self) -> None:
        agent, _, _ = _agent([_draft(*[_valid_day()] * 3)], real_weather=True)
        far = datetime.now(UTC).date() + timedelta(days=60)

        result = await agent.plan(_profile(start=far), trip_id=uuid4())

        self.assertEqual(set(result.weather_status.values()), {"unavailable"})
        self.assertEqual(len(result.weather_status), 3)
        self.assertEqual(len(result.itinerary.days), 3)

    async def test_children_make_cost_unverified(self) -> None:
        height_tiered_day = [
            _stop("da-lat:poi:001", (8, 30), (10, 0)),
            _stop("da-lat:poi:007", (10, 30), (12, 0)),
        ]
        agent, _, _ = _agent([_draft(height_tiered_day, _valid_day(), _valid_day())])

        result = await agent.plan(_profile(children=[6]), trip_id=uuid4())

        day1_slots = result.itinerary.days[0].slots
        self.assertEqual(day1_slots[0].cost_vnd, 210_000)
        self.assertEqual(day1_slots[0].price_status, "verified")
        self.assertIsNone(day1_slots[1].cost_vnd)
        self.assertEqual(day1_slots[1].price_status, "unverified")

    async def test_model_never_receives_coordinates(self) -> None:
        agent, model, _ = _agent([_draft(*[_valid_day()] * 3)])

        await agent.plan(_profile(), trip_id=uuid4())

        content = model.all_content()
        self.assertIn("da-lat:poi:001", content)
        self.assertNotIn("11.9028", content)
        self.assertNotIn("108.4489", content)

    async def test_invalid_schema_round_then_valid(self) -> None:
        agent, model, _ = _agent([ToolError("invalid_data", "model"), _draft(*[_valid_day()] * 3)])

        result = await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(result.planner_rounds, 2)
        self.assertIn("invalid schema", str(model.inputs[1][-1].content))

    async def test_provider_outage_propagates(self) -> None:
        agent, _, _ = _agent([ToolError("unavailable", "model", retryable=True)])

        with self.assertRaises(ToolError) as caught:
            await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(caught.exception.code, "unavailable")

    async def test_no_parsable_draft_raises_invalid_data(self) -> None:
        agent, _, _ = _agent([ToolError("invalid_data", "model")])

        with self.assertRaises(ToolError) as caught:
            await agent.plan(_profile(), trip_id=uuid4())

        self.assertEqual(caught.exception.code, "invalid_data")

    async def test_max_stops_per_day_is_eight_and_supports_full_accommodation_day(self) -> None:
        from src.agentic.workflows.planning.contract import MAX_STOPS_PER_DAY

        self.assertEqual(MAX_STOPS_PER_DAY, 8)
        eight_stops = [
            _stop("da-lat:poi:001", (8, 0), (9, 0)),
            _stop("da-lat:poi:002", (9, 20), (10, 20)),
            _stop("da-lat:poi:003", (10, 40), (11, 40)),
            _stop("da-lat:poi:004", (12, 0), (13, 0)),
            _stop("da-lat:poi:005", (13, 20), (14, 20)),
            _stop("da-lat:poi:006", (14, 40), (15, 40)),
            _stop("da-lat:poi:007", (16, 0), (17, 0)),
            _stop("da-lat:poi:008", (17, 30), (18, 30)),
        ]
        draft = _draft(eight_stops, _valid_day(), _valid_day())
        self.assertEqual(len(draft.days[0].stops), 8)


SYNTHETIC_MODEL_CREDENTIAL = "synthetic-planner-credential"


class _CharCounter:
    """One token per character: makes the compaction threshold deterministic."""

    async def count(self, messages: Any) -> TokenCount:
        return TokenCount(sum(len(str(message.content)) for message in messages), "estimated")


def _compaction(profile: TripProfile, *, budget: int, threshold: int) -> PlannerCompaction:
    return PlannerCompaction(
        trip_state=TripState(profile=profile, completed_slot_ids=["d1-s1"]),
        state_version=2,
        budget=ContextBudget(
            context_window_tokens=budget + 2_000,
            effective_prompt_budget=budget,
            compaction_threshold=threshold,
            output_reserve_tokens=2_000,
        ),
        counter=_CharCounter(),
        model_config=AgentModelConfig(
            provider="openrouter",
            model="fake-planner",
            api_key=SYNTHETIC_MODEL_CREDENTIAL,
            timeout_ms=1000,
            max_retries=0,
            temperature=0.0,
            max_output_tokens=1024,
            context_window_tokens=budget + 2_000,
        ),
        open_issue="Resolve heavy_rain incident for slots d1-s2",
    )


def _long_day() -> list[PlannerDraftStop]:
    return [
        _stop("da-lat:poi:003", (8, 0), (9, 0)),
        _stop("da-lat:poi:007", (9, 30), (10, 30)),
        _stop("da-lat:poi:002", (11, 0), (12, 0)),
        _stop("da-lat:poi:006", (13, 30), (14, 30)),
        _stop("da-lat:poi:008", (15, 0), (16, 0)),
    ]


class PlannerCompactionTests(unittest.IsolatedAsyncioTestCase):
    async def _plan(self, compaction: PlannerCompaction | None):
        agent, model, events = _agent([_draft(_valid_day(), _valid_day(), _valid_day())])
        previous = _draft(_long_day(), _long_day(), _long_day())
        result = await agent.plan(
            _profile(),
            trip_id=uuid4(),
            feedback=["Heavy rain: replace affected outdoor activities."],
            previous_draft=previous,
            compaction=compaction,
        )
        return result, model, events

    def test_split_payload_rebuilds_the_single_message_byte_for_byte(self) -> None:
        state: Any = {
            "profile": _profile(),
            "trip_id": uuid4(),
            "round": 0,
            "feedback": ["rain"],
            "draft": _draft(_valid_day()),
        }
        new_input, history = build_planner_payload(state)
        self.assertEqual(set(history), {"previous_draft"})
        self.assertNotIn("previous_draft", new_input)
        self.assertEqual(
            build_planner_input(state), json.dumps({**new_input, **history}, ensure_ascii=False)
        )

    async def test_prompt_is_unchanged_without_compaction(self) -> None:
        result, model, events = await self._plan(None)
        self.assertEqual(len(model.inputs[0]), 2)
        self.assertIn('"previous_draft"', str(model.inputs[0][1].content))
        self.assertFalse([event for event in events if event.event_type == "compaction"])
        self.assertIsNone(result.compaction_summary)

    async def test_compaction_replaces_history_with_summary(self) -> None:
        compaction = _compaction(_profile(), budget=1_000_000, threshold=0)
        result, model, events = await self._plan(compaction)
        messages = model.inputs[0]
        self.assertEqual(len(messages), 3)
        self.assertTrue(str(messages[1].content).startswith(SUMMARY_PREAMBLE))
        self.assertNotIn('"previous_draft"', "".join(str(m.content) for m in messages[1:]))
        compactions = [event for event in events if event.event_type == "compaction"]
        self.assertEqual(len(compactions), len(model.inputs))
        self.assertEqual(compactions[0].payload.status, "success")
        assert compactions[0].payload.tokens_after is not None
        assert compactions[0].payload.tokens_before is not None
        self.assertLess(compactions[0].payload.tokens_after, compactions[0].payload.tokens_before)
        assert result.compaction_summary is not None
        self.assertEqual(result.compaction_summary["state_version"], 2)
        self.assertEqual(
            result.compaction_summary["open_issues_next_steps"][0],
            "Resolve heavy_rain incident for slots d1-s2",
        )

    async def test_under_threshold_with_compaction_sends_history_separately(self) -> None:
        compaction = _compaction(_profile(), budget=1_000_000, threshold=900_000)
        result, model, events = await self._plan(compaction)
        messages = model.inputs[0]
        self.assertEqual(len(messages), 3)
        self.assertIn('"previous_draft"', str(messages[1].content))
        self.assertNotIn('"previous_draft"', str(messages[2].content))
        self.assertFalse([event for event in events if event.event_type == "compaction"])
        self.assertIsNone(result.compaction_summary)

    async def test_compaction_over_budget_raises_invalid_data(self) -> None:
        compaction = _compaction(_profile(), budget=100, threshold=0)
        with self.assertRaises(ToolError) as caught:
            await self._plan(compaction)
        self.assertEqual(caught.exception.code, "invalid_data")


if __name__ == "__main__":
    unittest.main()
