"""Blind spec-first tests for async itinerary run polling, progress callbacks, and cancellation."""

import asyncio
import unittest
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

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
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import TripProfileExtraction
from src.agentic.workflows.intake.nodes.validate_profile import build_trip_profile
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
    PlanningResult,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning_review.graph import PlanningReviewResult
from src.agentic.workflows.review.graph import ReviewWorkflowResult
from src.app import app
from src.modules.trip.trip_dependency import get_trip_planning_service
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    CreateItineraryRequest,
    DayPlanDTO,
    ItineraryDTO,
    ItineraryProgressEvent,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference, Travelers, TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_trip_workflow_service import FakeSession, FakeTripService

SERVICE = "src.modules.trip.trip_planning_service"
START_DATE = date(2026, 12, 20)


def approved_review(draft):
    return PlanningReviewResult(
        draft=draft,
        validation=_planning_result(uuid4()).validation,
        review_results=(
            ReviewWorkflowResult(
                review_round=1,
                reports=tuple(
                    ReviewReportResponse(reviewer=name, verdict="approve", findings=())
                    for name in REVIEWER_NAMES
                ),
                missing_reviewers=(),
                errors={},
            ),
        ),
        review_rounds_completed=1,
        requires_user_attention=False,
        unresolved_high_findings=False,
    )


def _profile_dict(route: str = "plan") -> dict[str, Any]:
    extraction = TripProfileExtraction.model_validate(
        {
            "destination_id": "da-lat",
            "start_date": START_DATE,
            "end_date": START_DATE + timedelta(days=2),
            "travelers": {"adults": 2},
            "budget_vnd": {"total": 5_000_000 if route == "plan" else None},
            "lodging": {"mode": "none"},
        }
    )
    return build_trip_profile(extraction)[0].model_dump(mode="json")


def _planner_profile() -> TripProfile:
    return TripProfile(
        destination_id="da-lat",
        start_date=START_DATE,
        end_date=START_DATE + timedelta(days=2),
        travelers=Travelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=5_000_000),
        interests=["nature", "history"],
        pace="relaxed",
        transport="motorbike",
        lodging=LodgingPreference(mode="none"),
        missing_info=[],
        route="plan",
    )


def _stop(poi_id: str, start: tuple[int, int], end: tuple[int, int]) -> PlannerDraftStop:
    return PlannerDraftStop(poi_id=poi_id, start_time=time(*start), end_time=time(*end))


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


def _draft(*day_stops: list[PlannerDraftStop]) -> PlannerDraft:
    return PlannerDraft(
        days=[
            PlannerDraftDay(day_number=idx + 1, stops=stops) for idx, stops in enumerate(day_stops)
        ]
    )


def _planning_result(trip_id: UUID) -> PlanningResult:
    return PlanningResult(
        itinerary=ItineraryDTO(trip_id=str(trip_id), destination_id="da-lat", days=()),
        validation=ValidationResult(
            is_valid=True,
            status="valid",
            violations=(),
            summary=ValidationSummary(
                total_cost_vnd=240_000,
                has_incomplete_budget=False,
                total_activity_minutes={1: 180},
                total_walking_distance_m={1: 0},
                unverified_walking_legs=0,
            ),
        ),
        planner_rounds=2,
        weather_status={START_DATE: "available"},
        skill_version="1.1.0",
    )


class _FakeModel:
    def __init__(self, outputs: list[PlannerDraft]) -> None:
        self.outputs = outputs
        self.calls = 0

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(_value: Any) -> PlannerDraft:
            idx = min(self.calls, len(self.outputs) - 1)
            self.calls += 1
            return self.outputs[idx]

        return RunnableLambda(invoke)


class _FakeWeatherTool:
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


class _FakeTravelTool:
    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=3500.0,
            source="google-routes",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


class _ConcurrencyTravelTool:
    """Counts calls per leg and the peak number of legs fetched at the same time."""

    def __init__(self) -> None:
        self.calls: dict[tuple[str, str], int] = {}
        self.in_flight = 0
        self.max_in_flight = 0

    @staticmethod
    def minutes(from_poi_id: str, to_poi_id: str) -> int:
        return 5 + (int(from_poi_id[-3:]) * 7 + int(to_poi_id[-3:])) % 40

    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        key = (request.from_poi_id, request.to_poi_id)
        self.calls[key] = self.calls.get(key, 0) + 1
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            await asyncio.sleep(0.01)
        finally:
            self.in_flight -= 1
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=self.minutes(*key),
            distance_meters=1000.0,
            source="google-routes",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


def _build_test_planner(outputs: list[PlannerDraft], travel: Any = None) -> Any:
    context = AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id="da-lat")
    events: list[TraceEvent] = []

    async def sink(event: TraceEvent) -> None:
        events.append(event)

    runtime = AgentRuntime(
        context=context,
        model=_FakeModel(outputs),  # type: ignore[arg-type]
        trace=TraceRecorder(context, sink),
        model_provider="fake",
        model_name="fake-planner",
    )
    destinations = DestinationRegistry()
    tools = AgentToolRegistry(
        destinations,
        PoiSearchTool(destinations),
        _FakeWeatherTool(),
        travel=travel or _FakeTravelTool(),
    )
    return build_planner_agent(runtime, tools, SkillRegistry(), destinations)


class ItineraryRunDtoTests(unittest.TestCase):
    def test_run_status_and_step_dtos_enforce_strict_schema_and_bounds(self) -> None:
        from src.shared.itinerary_dto import ItineraryRunStatusResponse, ItineraryRunStepStatus

        now = datetime.now(UTC)
        step = ItineraryRunStepStatus(
            step="gather_facts",
            status="completed",
            round=1,
            updated_at=now,
        )
        run_status = ItineraryRunStatusResponse(
            run_id=uuid4(),
            trip_id=uuid4(),
            destination_id="da-lat",
            status="running",
            current_step="draft_itinerary",
            round=1,
            steps=(step,),
            result=None,
            error_detail=None,
            updated_at=now,
        )
        self.assertEqual(run_status.status, "running")
        self.assertEqual(run_status.current_step, "draft_itinerary")
        self.assertNotIn("user_id", run_status.model_dump())

        with self.assertRaises(ValidationError):
            ItineraryRunStepStatus(
                step="gather_facts",
                status="running",
                round=5,
                updated_at=now,
            )

        with self.assertRaises(ValidationError):
            ItineraryRunStatusResponse(
                run_id=uuid4(),
                trip_id=uuid4(),
                destination_id="da-lat",
                status="running",
                round=1,
                steps=(step,),
                updated_at=now,
                user_id="user-a",  # type: ignore[call-arg]
            )


class PlannerProgressCallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_planner_emits_real_stage_and_round_progress_events(self) -> None:
        agent = _build_test_planner(
            [
                _draft(_overlapping_day(), _valid_day(), _valid_day()),
                _draft(_valid_day(), _valid_day(), _valid_day()),
            ]
        )
        observed: list[ItineraryProgressEvent] = []

        async def on_progress(event: ItineraryProgressEvent) -> None:
            observed.append(event)

        result = await agent.plan(
            _planner_profile(), trip_id=uuid4(), progress_callback=on_progress
        )

        self.assertEqual(result.planner_rounds, 2)
        stages = [event.stage for event in observed]
        self.assertIn("gather_facts", stages)
        self.assertIn("draft_itinerary", stages)
        self.assertIn("enrich_slots", stages)
        self.assertIn("validate_draft", stages)
        self.assertTrue(all(event.destination_id == "da-lat" for event in observed))

        # Round 1 transitions must precede round 2 draft/enrich/validate transitions.
        self.assertLess(stages.index("gather_facts"), stages.index("draft_itinerary"))
        self.assertLess(stages.index("draft_itinerary"), stages.index("enrich_slots"))
        self.assertLess(stages.index("enrich_slots"), stages.index("validate_draft"))
        rounds_for_draft = [event.round for event in observed if event.stage == "draft_itinerary"]
        self.assertIn(1, rounds_for_draft)
        self.assertIn(2, rounds_for_draft)

    async def test_planner_supports_sync_progress_callback_and_default_none(self) -> None:
        agent = _build_test_planner([_draft(_valid_day(), _valid_day(), _valid_day())])
        sync_events: list[ItineraryProgressEvent] = []

        def on_sync(event: ItineraryProgressEvent) -> None:
            sync_events.append(event)

        result = await agent.plan(_planner_profile(), trip_id=uuid4(), progress_callback=on_sync)
        self.assertEqual(result.planner_rounds, 1)
        self.assertGreaterEqual(len(sync_events), 4)

        default_result = await agent.plan(_planner_profile(), trip_id=uuid4())
        self.assertEqual(default_result.planner_rounds, 1)

    async def test_enrich_slots_fetches_each_leg_once_with_bounded_concurrency(self) -> None:
        from src.agentic.workflows.planning.nodes.enrich_slots import ROUTING_CONCURRENCY

        times = [((8, 30), (9, 30)), ((10, 0), (11, 0)), ((11, 30), (12, 30)), ((14, 0), (15, 0))]
        forward = ["da-lat:poi:001", "da-lat:poi:002", "da-lat:poi:004", "da-lat:poi:005"]
        backward = ["da-lat:poi:008", "da-lat:poi:007", "da-lat:poi:006", "da-lat:poi:002"]

        def day(poi_ids: list[str]) -> list[PlannerDraftStop]:
            return [
                _stop(poi, start, end) for poi, (start, end) in zip(poi_ids, times, strict=True)
            ]

        tool = _ConcurrencyTravelTool()
        # Day 3 repeats day 1's route, so its legs must be reused rather than fetched again.
        agent = _build_test_planner([_draft(day(forward), day(backward), day(forward))], tool)

        result = await agent.plan(_planner_profile(), trip_id=uuid4())

        expected_pairs = set(zip(forward, forward[1:])) | set(zip(backward, backward[1:]))
        self.assertEqual(set(tool.calls), expected_pairs)
        self.assertTrue(all(count == 1 for count in tool.calls.values()))
        self.assertGreater(tool.max_in_flight, 1)
        self.assertLessEqual(tool.max_in_flight, ROUTING_CONCURRENCY)
        for plan_day in result.itinerary.days:
            slots = plan_day.slots
            self.assertEqual(slots[0].travel_minutes_from_prev, 0)
            for before, after in zip(slots, slots[1:]):
                self.assertEqual(after.travel_status, "verified")
                self.assertEqual(
                    after.travel_minutes_from_prev,
                    tool.minutes(before.poi_id, after.poi_id),
                )


class AsyncItineraryRunServiceTests(unittest.IsolatedAsyncioTestCase):
    def _service(
        self, *, route: str = "plan"
    ) -> tuple[TripPlanningService, FakeTripService, list[str]]:
        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile_dict(route)})
        return TripPlanningService(FakeSession(log), trips), trips, log  # type: ignore[arg-type]

    async def test_start_poll_and_complete_tracks_live_steps_and_persists_result(self) -> None:
        service, trips, _ = self._service()
        gate_enrich = asyncio.Event()
        gate_finish = asyncio.Event()

        class ControlledPlanner:
            async def plan(
                self,
                profile: TripProfile,
                *,
                trip_id: UUID,
                progress_callback: Callable[[ItineraryProgressEvent], Awaitable[None] | None]
                | None = None,
            ) -> PlanningResult:
                assert progress_callback is not None
                for stage, status, round_num in (
                    ("gather_facts", "running", 0),
                    ("gather_facts", "completed", 0),
                    ("draft_itinerary", "running", 1),
                ):
                    maybe = progress_callback(
                        ItineraryProgressEvent(
                            stage=stage,
                            round=round_num,
                            status=status,
                            destination_id=profile.destination_id,
                        )
                    )
                    if asyncio.iscoroutine(maybe):
                        await maybe
                gate_enrich.set()
                await gate_finish.wait()
                for stage, status, round_num in (
                    ("draft_itinerary", "completed", 1),
                    ("enrich_slots", "running", 1),
                    ("validate_draft", "completed", 1),
                ):
                    maybe = progress_callback(
                        ItineraryProgressEvent(
                            stage=stage,
                            round=round_num,
                            status=status,
                            destination_id=profile.destination_id,
                        )
                    )
                    if asyncio.iscoroutine(maybe):
                        await maybe
                return _planning_result(trip_id)

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=ControlledPlanner()),
            patch(
                f"{SERVICE}.create_planning_review_agent",
                return_value=SimpleNamespace(coordinate=AsyncMock(side_effect=approved_review)),
            ),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            self.assertEqual(started.status, "running")
            self.assertEqual(started.trip_id, trips.row.trip_id)
            self.assertEqual(started.destination_id, "da-lat")
            self.assertGreaterEqual(len(started.steps), 4)

            await asyncio.wait_for(gate_enrich.wait(), timeout=2.0)
            running_snapshot = await service.get_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(running_snapshot.status, "running")
            self.assertEqual(running_snapshot.current_step, "draft_itinerary")
            self.assertEqual(running_snapshot.round, 1)
            self.assertIsNone(running_snapshot.result)

            gate_finish.set()
            final_snapshot = running_snapshot
            for _ in range(40):
                final_snapshot = await service.get_itinerary_run(
                    "user-a", trips.row.trip_id, started.run_id
                )
                if final_snapshot.status != "running":
                    break
                await asyncio.sleep(0.02)

        self.assertEqual(final_snapshot.status, "completed")
        assert final_snapshot.result is not None
        # Generating an itinerary does not replace explicit user confirmation.
        self.assertEqual(final_snapshot.result.status, "draft")
        self.assertEqual(final_snapshot.result.version, 6)
        self.assertEqual(final_snapshot.result.planner_rounds, 2)
        self.assertTrue(final_snapshot.result.review_complete)
        self.assertEqual(final_snapshot.result.review_round, 1)
        self.assertCountEqual(
            [
                report["reviewer"]
                for report in trips.update_calls[0]["state_json"]["review_reports"]
            ],
            REVIEWER_NAMES,
        )
        self.assertEqual(len(trips.update_calls), 1)
        self.assertEqual(trips.update_calls[0]["status"], "draft")

    async def test_review_progress_is_visible_and_revision_resets_planner_steps(self) -> None:
        service, trips, _ = self._service()
        reviewing = asyncio.Event()
        revising = asyncio.Event()
        release_review = asyncio.Event()
        release_revision = asyncio.Event()
        captured: dict[str, Any] = {}

        def review_agent(_runtime, adapter, *, progress_callback):
            captured["adapter"] = adapter

            async def coordinate(draft):
                await progress_callback("review_started", 1)
                reviewing.set()
                await release_review.wait()
                await progress_callback("review_finished", 1)
                await progress_callback("revision_started", 1)
                revising.set()
                await release_revision.wait()
                return approved_review(draft)

            return SimpleNamespace(coordinate=coordinate)

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(
                f"{SERVICE}.create_planner_agent",
                return_value=SimpleNamespace(
                    plan=AsyncMock(return_value=_planning_result(trips.row.trip_id))
                ),
            ),
            patch(f"{SERVICE}.create_planning_review_agent", side_effect=review_agent),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            self.assertEqual([step.step for step in started.steps][-1], "review_draft")
            self.assertEqual(started.review_round, 0)

            await asyncio.wait_for(reviewing.wait(), timeout=2)
            snapshot = await service.get_itinerary_run("user-a", trips.row.trip_id, started.run_id)
            steps = {step.step: step for step in snapshot.steps}
            self.assertEqual(snapshot.status, "running")
            self.assertEqual(snapshot.current_step, "review_draft")
            self.assertEqual(snapshot.review_round, 1)
            self.assertEqual(steps["review_draft"].status, "running")
            self.assertIsNotNone(captured["adapter"]._progress_callback)

            release_review.set()
            await asyncio.wait_for(revising.wait(), timeout=2)
            snapshot = await service.get_itinerary_run("user-a", trips.row.trip_id, started.run_id)
            steps = {step.step: step for step in snapshot.steps}
            self.assertEqual(snapshot.current_step, "draft_itinerary")
            self.assertEqual(snapshot.review_round, 1)
            for name in ("draft_itinerary", "enrich_slots", "validate_draft", "review_draft"):
                self.assertEqual(steps[name].status, "pending")

            release_revision.set()
            final = snapshot
            for _ in range(40):
                final = await service.get_itinerary_run("user-a", trips.row.trip_id, started.run_id)
                if final.status != "running":
                    break
                await asyncio.sleep(0.02)
        self.assertEqual(final.status, "completed")
        self.assertEqual(
            {step.step: step for step in final.steps}["review_draft"].status, "completed"
        )

    async def test_review_draft_stays_running_until_persistence_completes(self) -> None:
        service, trips, _ = self._service()
        persisting = asyncio.Event()
        release_persist = asyncio.Event()
        original_update = trips.update_trip_state

        async def slow_update(*args: Any, **kwargs: Any) -> Any:
            persisting.set()
            await release_persist.wait()
            return await original_update(*args, **kwargs)

        trips.update_trip_state = slow_update  # type: ignore[method-assign]

        def review_agent(_runtime, _adapter, *, progress_callback):
            async def coordinate(draft):
                await progress_callback("review_started", 1)
                await progress_callback("review_finished", 1)
                return approved_review(draft)

            return SimpleNamespace(coordinate=coordinate)

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(
                f"{SERVICE}.create_planner_agent",
                return_value=SimpleNamespace(
                    plan=AsyncMock(return_value=_planning_result(trips.row.trip_id))
                ),
            ),
            patch(f"{SERVICE}.create_planning_review_agent", side_effect=review_agent),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            await asyncio.wait_for(persisting.wait(), timeout=2)

            during_persist = await service.get_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(during_persist.status, "running")
            self.assertEqual(
                {step.step: step for step in during_persist.steps}["review_draft"].status,
                "running",
            )

            release_persist.set()
            final = during_persist
            for _ in range(40):
                final = await service.get_itinerary_run("user-a", trips.row.trip_id, started.run_id)
                if final.status != "running":
                    break
                await asyncio.sleep(0.02)
        self.assertEqual(final.status, "completed")
        self.assertEqual(
            {step.step: step for step in final.steps}["review_draft"].status, "completed"
        )

    async def test_second_start_for_a_running_trip_is_rejected_until_cancelled(self) -> None:
        from src.modules.trip.trip_planning_service import (
            RUN_IN_PROGRESS_DETAIL,
            ItineraryRunStore,
        )

        log: list[str] = []
        trips = FakeTripService(log, {"profile": _profile_dict()})
        service = TripPlanningService(
            FakeSession(log),  # type: ignore[arg-type]
            trips,  # type: ignore[arg-type]
            run_store=ItineraryRunStore(),
        )
        planning = asyncio.Event()
        planner_calls = 0

        async def plan(*_args: Any, **_kwargs: Any) -> PlanningResult:
            nonlocal planner_calls
            planner_calls += 1
            planning.set()
            await asyncio.Event().wait()
            raise AssertionError("unreachable")

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=SimpleNamespace(plan=plan)),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            first = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            await asyncio.wait_for(planning.wait(), timeout=2)
            with self.assertRaises(HTTPException) as duplicate:
                await service.start_itinerary_run(
                    "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
                )
            self.assertEqual(duplicate.exception.status_code, 409)
            self.assertEqual(duplicate.exception.detail, RUN_IN_PROGRESS_DETAIL)
            self.assertEqual(planner_calls, 1)
            self.assertEqual(trips.update_calls, [])

            await service.cancel_itinerary_run("user-a", trips.row.trip_id, first.run_id)
            second = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            self.assertEqual(second.status, "running")
            self.assertNotEqual(second.run_id, first.run_id)
            await service.cancel_itinerary_run("user-a", trips.row.trip_id, second.run_id)

    async def test_run_store_caps_active_runs_per_user_and_ignores_finished_runs(self) -> None:
        from src.modules.trip.trip_planning_service import ItineraryRunStore, _ItineraryRunRecord

        store = ItineraryRunStore()

        def record(user_id: str, trip_id: UUID | None = None) -> _ItineraryRunRecord:
            return _ItineraryRunRecord.create(
                run_id=uuid4(),
                trip_id=trip_id or uuid4(),
                user_id=user_id,
                destination_id="da-lat",
            )

        store.register(record("user-a"))
        store.register(record("user-a"))
        with self.assertRaises(HTTPException) as capacity:
            store.register(record("user-a"))
        self.assertEqual(capacity.exception.status_code, 503)
        # The cap is per owner: another user is not blocked by user-a's runs.
        store.register(record("user-b"))

        cancelled = record("user-c")
        store.register(cancelled)
        cancelled.mark_cancelled()
        crashed = record("user-c")
        store.register(crashed)
        finished_task = asyncio.create_task(asyncio.sleep(0))
        await finished_task
        crashed.task = finished_task
        store.register(record("user-c", cancelled.trip_id))
        store.register(record("user-c", crashed.trip_id))

    def test_review_progress_is_ignored_after_the_run_stops(self) -> None:
        from src.modules.trip.trip_planning_service import _ItineraryRunRecord

        record = _ItineraryRunRecord.create(
            run_id=uuid4(), trip_id=uuid4(), user_id="user-a", destination_id="da-lat"
        )
        record.mark_cancelled()
        record.apply_review_progress("review_started", 1)
        response = record.to_response()
        self.assertEqual(response.review_round, 0)
        self.assertEqual(
            {step.step: step for step in response.steps}["review_draft"].status, "pending"
        )

    async def test_start_rejects_stale_version_and_non_plan_profile_with_409(self) -> None:
        service_stale, trips_stale, _ = self._service()
        with self.assertRaises(HTTPException) as stale_err:
            await service_stale.start_itinerary_run(
                "user-a", trips_stale.row.trip_id, CreateItineraryRequest(expected_version=4)
            )
        self.assertEqual(stale_err.exception.status_code, 409)
        self.assertEqual(trips_stale.update_calls, [])

        service_ask, trips_ask, _ = self._service(route="ask_user")
        with self.assertRaises(HTTPException) as profile_err:
            await service_ask.start_itinerary_run(
                "user-a", trips_ask.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
        self.assertEqual(profile_err.exception.status_code, 409)
        self.assertEqual(trips_ask.update_calls, [])

    async def test_owner_and_trip_isolation_and_clean_cancellation(self) -> None:
        service, trips, _ = self._service()
        started_event = asyncio.Event()

        class HangingPlanner:
            async def plan(
                self,
                profile: TripProfile,
                *,
                trip_id: UUID,
                progress_callback: Any = None,
            ) -> PlanningResult:
                started_event.set()
                await asyncio.sleep(10)
                raise AssertionError("Cancelled run must not reach completion")

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=HangingPlanner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            await asyncio.wait_for(started_event.wait(), timeout=2.0)

            # Foreign user receives 404 on poll and cancel; run remains unaffected.
            with self.assertRaises(HTTPException) as foreign_poll:
                await service.get_itinerary_run("user-b", trips.row.trip_id, started.run_id)
            self.assertEqual(foreign_poll.exception.status_code, 404)

            with self.assertRaises(HTTPException) as foreign_cancel:
                await service.cancel_itinerary_run("user-b", trips.row.trip_id, started.run_id)
            self.assertEqual(foreign_cancel.exception.status_code, 404)

            # Wrong trip_id for same owner also receives 404.
            with self.assertRaises(HTTPException) as wrong_trip:
                await service.get_itinerary_run("user-a", uuid4(), started.run_id)
            self.assertEqual(wrong_trip.exception.status_code, 404)

            cancelled = await service.cancel_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(cancelled.status, "cancelled")

            # Wait briefly to confirm background task stays cancelled and never writes trip_states.
            await asyncio.sleep(0.05)
            after_cancel = await service.get_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(after_cancel.status, "cancelled")
            self.assertEqual(trips.update_calls, [])

    async def test_cancel_during_review_does_not_persist_an_unreviewed_itinerary(self) -> None:
        service, trips, _ = self._service()
        reviewing = asyncio.Event()

        async def review(_draft):
            reviewing.set()
            await asyncio.Event().wait()

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(
                f"{SERVICE}.create_planner_agent",
                return_value=SimpleNamespace(
                    plan=AsyncMock(return_value=_planning_result(trips.row.trip_id))
                ),
            ),
            patch(
                f"{SERVICE}.create_planning_review_agent",
                return_value=SimpleNamespace(coordinate=review),
            ),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            await asyncio.wait_for(reviewing.wait(), timeout=2)
            cancelled = await service.cancel_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(cancelled.status, "cancelled")
            task = service._run_store.get_owned("user-a", trips.row.trip_id, started.run_id).task
            assert task is not None
            await asyncio.wait_for(task, timeout=2)
        self.assertEqual(trips.update_calls, [])

    async def test_background_tool_failure_marks_run_failed_without_persisting(self) -> None:
        service, trips, _ = self._service()

        class FailingPlanner:
            async def plan(
                self,
                profile: TripProfile,
                *,
                trip_id: UUID,
                progress_callback: Any = None,
            ) -> PlanningResult:
                raise ToolError("unavailable", "planner")

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=FailingPlanner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_itinerary_run(
                "user-a", trips.row.trip_id, CreateItineraryRequest(expected_version=5)
            )
            snapshot = started
            for _ in range(40):
                snapshot = await service.get_itinerary_run(
                    "user-a", trips.row.trip_id, started.run_id
                )
                if snapshot.status != "running":
                    break
                await asyncio.sleep(0.02)

        self.assertEqual(snapshot.status, "failed")
        self.assertIsNone(snapshot.result)
        self.assertTrue(snapshot.error_detail)
        self.assertEqual(trips.update_calls, [])


class AsyncItineraryRunsHttpAndOpenApiTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.service = SimpleNamespace(
            create_itinerary=AsyncMock(),
            start_itinerary_run=AsyncMock(),
            get_itinerary_run=AsyncMock(),
            cancel_itinerary_run=AsyncMock(),
        )
        app.dependency_overrides[get_trip_planning_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_trip_planning_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.trip_id = uuid4()
        self.run_id = uuid4()

    def test_run_endpoints_require_bearer_auth_and_forbid_extra_body_fields(self) -> None:
        unauth = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/runs", json={"expected_version": 1}
        )
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        unauth_poll = self.client.get(f"/api/trips/{self.trip_id}/itinerary/runs/{self.run_id}")
        self.assertEqual(unauth_poll.status_code, 401)

        unauth_cancel = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/runs/{self.run_id}/cancel"
        )
        self.assertEqual(unauth_cancel.status_code, 401)

        extra = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/runs",
            json={"expected_version": 1, "user_id": "attacker"},
            headers=bearer_headers("user-a"),
        )
        self.assertEqual(extra.status_code, 422)
        self.service.start_itinerary_run.assert_not_called()

    def test_run_endpoints_pass_jwt_sub_and_map_status_responses(self) -> None:
        from src.shared.itinerary_dto import ItineraryRunStatusResponse, ItineraryRunStepStatus

        now = datetime.now(UTC)
        payload = ItineraryRunStatusResponse(
            run_id=self.run_id,
            trip_id=self.trip_id,
            destination_id="da-lat",
            status="running",
            current_step="gather_facts",
            round=0,
            steps=(
                ItineraryRunStepStatus(
                    step="gather_facts", status="running", round=0, updated_at=now
                ),
            ),
            result=None,
            error_detail=None,
            updated_at=now,
        )
        self.service.start_itinerary_run.return_value = payload
        self.service.get_itinerary_run.return_value = payload
        self.service.cancel_itinerary_run.return_value = payload.model_copy(
            update={"status": "cancelled"}
        )

        start_resp = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/runs",
            json={"expected_version": 5},
            headers=bearer_headers("user-a"),
        )
        self.assertIn(start_resp.status_code, (200, 202))
        self.assertEqual(start_resp.json()["run_id"], str(self.run_id))
        self.assertEqual(start_resp.json()["status"], "running")
        self.assertNotIn("user_id", start_resp.json())
        self.assertEqual(
            self.service.start_itinerary_run.call_args.args[:2], ("user-a", self.trip_id)
        )

        poll_resp = self.client.get(
            f"/api/trips/{self.trip_id}/itinerary/runs/{self.run_id}",
            headers=bearer_headers("user-a"),
        )
        self.assertEqual(poll_resp.status_code, 200)
        self.assertEqual(
            self.service.get_itinerary_run.call_args.args, ("user-a", self.trip_id, self.run_id)
        )

        cancel_resp = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/runs/{self.run_id}/cancel",
            headers=bearer_headers("user-a"),
        )
        self.assertEqual(cancel_resp.status_code, 200)
        self.assertEqual(cancel_resp.json()["status"], "cancelled")
        self.assertEqual(
            self.service.cancel_itinerary_run.call_args.args, ("user-a", self.trip_id, self.run_id)
        )

    def test_openapi_exposes_async_run_endpoints_and_schemas(self) -> None:
        schema = app.openapi()
        paths = schema["paths"]
        self.assertIn("/api/trips/{trip_id}/itinerary/runs", paths)
        self.assertIn("/api/trips/{trip_id}/itinerary/runs/{run_id}", paths)
        self.assertIn("/api/trips/{trip_id}/itinerary/runs/{run_id}/cancel", paths)

        start_op = paths["/api/trips/{trip_id}/itinerary/runs"]["post"]
        self.assertTrue(start_op["security"])
        run_schema = schema["components"]["schemas"]["ItineraryRunStatusResponse"]
        self.assertNotIn("user_id", run_schema["properties"])
        for prop in ("run_id", "trip_id", "destination_id", "status", "steps", "round"):
            self.assertIn(prop, run_schema["properties"])


class AsyncReplanRunServiceTests(unittest.IsolatedAsyncioTestCase):
    def _saved_replan_state(self, *, completed_slot_ids: list[str] | None = None) -> dict[str, Any]:
        day1 = DayPlanDTO(
            day_number=1,
            date=START_DATE,
            slots=(
                SlotDTO(
                    slot_id="d1-s1",
                    poi_id="da-lat:poi:001",
                    poi_name="Thác Datanla",
                    destination_id="da-lat",
                    start_time=time(8, 30),
                    end_time=time(10, 0),
                    cost_vnd=120_000,
                    opening_hours="Mo-Su 07:30-17:00",
                    price_status="verified",
                ),
            ),
        )
        day2 = DayPlanDTO(
            day_number=2,
            date=START_DATE + timedelta(days=1),
            slots=(
                SlotDTO(
                    slot_id="d2-s1",
                    poi_id="da-lat:poi:003",
                    poi_name="Dinh III Bảo Đại",
                    destination_id="da-lat",
                    start_time=time(9, 0),
                    end_time=time(10, 30),
                    cost_vnd=30_000,
                    opening_hours="Mo-Su 07:00-17:30",
                    price_status="verified",
                ),
            ),
        )
        itinerary = ItineraryDTO(destination_id="da-lat", days=(day1, day2))
        state: dict[str, Any] = {
            "profile": _profile_dict("plan"),
            "itinerary_confirmation": "confirmed",
            "itinerary": {
                "itinerary": itinerary.model_dump(mode="json"),
                "validation": _planning_result(uuid4()).validation.model_dump(mode="json"),
            },
        }
        if completed_slot_ids is not None:
            state["completed_slot_ids"] = completed_slot_ids
        return state

    async def test_start_replan_run_tracks_progress_preserves_day1_and_saves_draft(self) -> None:
        from src.modules.trip.trip_dto import ReplanItineraryRequest

        log: list[str] = []
        trips = FakeTripService(log, self._saved_replan_state(completed_slot_ids=["d1-s1"]))
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        self.assertTrue(hasattr(service, "start_replan_run"), "start_replan_run is absent")

        new_day2 = DayPlanDTO(
            day_number=2,
            date=START_DATE + timedelta(days=1),
            slots=(
                SlotDTO(
                    slot_id="d2-s1-new",
                    poi_id="da-lat:poi:002",
                    poi_name="Ga Đà Lạt",
                    destination_id="da-lat",
                    start_time=time(9, 0),
                    end_time=time(10, 30),
                    cost_vnd=0,
                    opening_hours="Mo-Su 07:30-17:00",
                    price_status="verified",
                ),
            ),
        )
        planned_result = PlanningResult(
            itinerary=ItineraryDTO(
                trip_id=str(trips.row.trip_id),
                destination_id="da-lat",
                days=(
                    DayPlanDTO(
                        day_number=1,
                        date=START_DATE,
                        slots=(
                            SlotDTO(
                                slot_id="wrong-d1",
                                poi_id="da-lat:poi:005",
                                destination_id="da-lat",
                                start_time=time(8, 0),
                                end_time=time(9, 0),
                            ),
                        ),
                    ),
                    new_day2,
                ),
            ),
            validation=_planning_result(trips.row.trip_id).validation,
            planner_rounds=1,
            weather_status={START_DATE: "available"},
            skill_version="1.2.0",
        )

        class ControlledReplanPlanner:
            async def plan(
                self,
                profile: TripProfile,
                *,
                trip_id: UUID,
                feedback: Any = None,
                progress_callback: Callable[[ItineraryProgressEvent], Awaitable[None] | None]
                | None = None,
                **kwargs: Any,
            ) -> PlanningResult:
                if progress_callback is not None:
                    for stage, status in (
                        ("gather_facts", "completed"),
                        ("draft_itinerary", "completed"),
                        ("enrich_slots", "completed"),
                        ("validate_draft", "completed"),
                    ):
                        maybe = progress_callback(
                            ItineraryProgressEvent(
                                stage=stage,
                                round=1,
                                status=status,
                                destination_id=profile.destination_id,
                            )
                        )
                        if asyncio.iscoroutine(maybe):
                            await maybe
                return planned_result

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
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=ControlledReplanPlanner()),
            patch(f"{SERVICE}.create_planning_review_agent", return_value=review),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_replan_run(  # type: ignore[attr-defined]
                "user-a",
                trips.row.trip_id,
                ReplanItineraryRequest(
                    expected_version=5,
                    target_days=(2,),
                    preferences=("indoor",),
                ),
            )
            self.assertEqual(started.status, "running")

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
        self.assertEqual(snapshot.result.status, "draft")
        self.assertEqual(snapshot.result.version, 6)
        self.assertEqual(snapshot.result.itinerary.days[0].slots[0].slot_id, "d1-s1")
        self.assertEqual(snapshot.result.itinerary.days[1].slots[0].poi_id, "da-lat:poi:002")
        self.assertEqual(trips.update_calls[0]["state_json"]["itinerary_confirmation"], "draft")
        review.coordinate.assert_awaited_once()

    async def test_start_replan_run_rejects_stale_version_and_completed_slot_before_model(
        self,
    ) -> None:
        from src.modules.trip.trip_dto import ReplanItineraryRequest

        for completed, version in (([], 4), (["d1-s1"], 5)):
            log: list[str] = []
            trips = FakeTripService(
                log, self._saved_replan_state(completed_slot_ids=completed or None)
            )
            service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
            with (
                patch(f"{SERVICE}.create_agent_runtime") as runtime,
                self.assertRaises(HTTPException) as caught,
            ):
                await service.start_replan_run(  # type: ignore[attr-defined]
                    "user-a",
                    trips.row.trip_id,
                    ReplanItineraryRequest(expected_version=version, preferences=("indoor",)),
                )
            self.assertEqual(caught.exception.status_code, 409)
            runtime.assert_not_called()
            self.assertEqual(trips.update_calls, [])

    async def test_start_replan_run_enforces_owner_isolation_and_clean_cancellation(self) -> None:
        from src.modules.trip.trip_dto import ReplanItineraryRequest

        log: list[str] = []
        trips = FakeTripService(log, self._saved_replan_state())
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
        started_event = asyncio.Event()

        class HangingPlanner:
            async def plan(self, *args: Any, **kwargs: Any) -> PlanningResult:
                started_event.set()
                await asyncio.sleep(10)
                raise AssertionError("Cancelled replan run must not complete")

        with (
            patch(f"{SERVICE}.create_agent_runtime", return_value=SimpleNamespace()),
            patch(f"{SERVICE}.create_planner_agent", return_value=HangingPlanner()),
            patch(f"{SERVICE}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            started = await service.start_replan_run(  # type: ignore[attr-defined]
                "user-a",
                trips.row.trip_id,
                ReplanItineraryRequest(expected_version=5, preferences=("indoor",)),
            )
            await asyncio.wait_for(started_event.wait(), timeout=2.0)

            with self.assertRaises(HTTPException) as foreign_err:
                await service.get_itinerary_run("user-b", trips.row.trip_id, started.run_id)
            self.assertEqual(foreign_err.exception.status_code, 404)

            cancelled = await service.cancel_itinerary_run(
                "user-a", trips.row.trip_id, started.run_id
            )
            self.assertEqual(cancelled.status, "cancelled")
            self.assertEqual(trips.update_calls, [])


class AsyncReplanRunsHttpAndOpenApiTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.service = SimpleNamespace(
            create_itinerary=AsyncMock(),
            start_itinerary_run=AsyncMock(),
            start_replan_run=AsyncMock(),
            get_itinerary_run=AsyncMock(),
            cancel_itinerary_run=AsyncMock(),
        )
        app.dependency_overrides[get_trip_planning_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_trip_planning_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.trip_id = uuid4()
        self.run_id = uuid4()

    def test_replan_run_endpoint_requires_auth_rejects_extra_fields_and_returns_202(self) -> None:
        from src.shared.itinerary_dto import ItineraryRunStatusResponse, ItineraryRunStepStatus

        unauth = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/replan/runs",
            json={"expected_version": 5, "preferences": ["indoor"]},
        )
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        spoof = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/replan/runs",
            headers=bearer_headers("user-a"),
            json={"expected_version": 5, "preferences": ["indoor"], "user_id": "user-b"},
        )
        self.assertEqual(spoof.status_code, 422)
        self.service.start_replan_run.assert_not_called()

        now = datetime.now(UTC)
        payload = ItineraryRunStatusResponse(
            run_id=self.run_id,
            trip_id=self.trip_id,
            destination_id="da-lat",
            status="running",
            current_step="gather_facts",
            round=1,
            steps=(
                ItineraryRunStepStatus(
                    step="gather_facts", status="running", round=1, updated_at=now
                ),
            ),
            result=None,
            error_detail=None,
            updated_at=now,
        )
        self.service.start_replan_run.return_value = payload

        ok = self.client.post(
            f"/api/trips/{self.trip_id}/itinerary/replan/runs",
            headers=bearer_headers("user-a"),
            json={"expected_version": 5, "preferences": ["indoor"], "target_days": [2]},
        )
        self.assertEqual(ok.status_code, 202)
        self.assertEqual(ok.json()["run_id"], str(self.run_id))
        self.assertNotIn("user_id", ok.json())
        self.assertEqual(self.service.start_replan_run.call_args.args[:2], ("user-a", self.trip_id))

    def test_openapi_exposes_async_replan_run_endpoint(self) -> None:
        schema = app.openapi()
        self.assertIn("/api/trips/{trip_id}/itinerary/replan/runs", schema["paths"])
        replan_op = schema["paths"]["/api/trips/{trip_id}/itinerary/replan/runs"]["post"]
        self.assertTrue(replan_op["security"])


if __name__ == "__main__":
    unittest.main()
