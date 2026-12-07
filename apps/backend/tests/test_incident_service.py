import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import TokenCount
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import ContextBudget
from src.agentic.runtime.dependencies import AgentRuntime, PromptBudget
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.graph import build_planner_agent
from src.modules.trip.incident_dto import ChooseIncidentRequest, ReportIncidentRequest
from src.modules.trip.incident_service import (
    IncidentService,
    _drop_affected_activities,
    _incident_rejection,
    _preserves_scope,
    _refresh_protected_legs,
)
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_state_dto import TripState
from tests.test_planner_graph import START, _draft, _Model, _profile, _stop, _Travel, _Weather

SYNTHETIC_MODEL_CREDENTIAL = "synthetic-incident-credential"


class CharCounter:
    async def count(self, messages):
        return TokenCount(sum(len(str(message.content)) for message in messages), "estimated")


def prompt_budget(*, budget=1_000_000, threshold=900_000):
    """Fake D-13 budget: the default never compacts; threshold=0 always compacts."""

    def factory():
        return PromptBudget(
            model_config=AgentModelConfig(
                provider="openrouter",
                model="scripted",
                api_key=SYNTHETIC_MODEL_CREDENTIAL,
                timeout_ms=60_000,
                max_retries=0,
                temperature=0.0,
                max_output_tokens=4096,
                context_window_tokens=budget + 4096,
            ),
            budget=ContextBudget(
                context_window_tokens=budget + 4096,
                effective_prompt_budget=budget,
                compaction_threshold=threshold,
                output_reserve_tokens=4096,
            ),
            counter=CharCounter(),
        )

    return factory


class MemoryTrips:
    def __init__(self, trip_id, destination, state):
        now = datetime.now(UTC)
        self.trip = SimpleNamespace(
            trip_id=trip_id,
            destination_id=destination,
            version=1,
            state_json=state.model_dump(mode="json"),
            requested_destination=None,
            title=None,
            start_date=state.profile.start_date,
            end_date=state.profile.end_date,
            status="planned",
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )

    async def get_trip(self, user_id, trip_id):
        if user_id != "owner" or trip_id != self.trip.trip_id:
            raise HTTPException(404, "Trip not found")
        return SimpleNamespace(**vars(self.trip))

    async def update_trip_state(
        self, user_id, trip_id, *, expected_version, state_json, destination_id
    ):
        await asyncio.sleep(0)
        await self.get_trip(user_id, trip_id)
        if expected_version != self.trip.version or destination_id != self.trip.destination_id:
            raise HTTPException(409, "Trip version conflict")
        self.trip.version += 1
        self.trip.state_json = state_json
        return await self.get_trip(user_id, trip_id)

    @property
    def state(self):
        return TripState.model_validate(self.trip.state_json)


def planner(context, draft, sink, *, weather=None):
    registry = DestinationRegistry()
    runtime = AgentRuntime(
        context=context,
        model=_Model([draft]),
        trace=TraceRecorder(context, sink),
        model_provider="fake",
        model_name="scripted",
    )
    return build_planner_agent(
        runtime,
        AgentToolRegistry(
            registry, PoiSearchTool(registry), weather or _Weather(), travel=_Travel()
        ),
        SkillRegistry(),
        registry,
    )


class IncidentTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider_timeout_stops_model_strategies_but_offers_reduced_day(self):
        repo, old, *_ = await self.fixture("da-lat")
        service = self.service(repo)
        affected = old.days[0].slots[1]
        generate = AsyncMock(side_effect=ToolError("timeout", "model", retryable=True))
        with patch.object(service, "_generate_option", generate):
            pending = await service.report(
                "owner",
                repo.trip.trip_id,
                ReportIncidentRequest(
                    expected_version=1,
                    incident_type="delay",
                    affected_slot_ids=[affected.slot_id],
                ),
            )
        self.assertEqual(generate.await_count, 1)
        self.assertEqual(len(pending.options), 1)
        option = pending.options[0]
        self.assertTrue(option.validation.is_valid)
        day_one = option.itinerary.days[0].slots
        self.assertNotIn(affected.slot_id, [slot.slot_id for slot in day_one])
        self.assertEqual(day_one[0], old.days[0].slots[0])  # completed slot untouched
        self.assertEqual(option.itinerary.days[1:], old.days[1:])
        chosen = await self.service(repo).choose(
            "owner",
            repo.trip.trip_id,
            ChooseIncidentRequest(
                decision_id=pending.decision_id,
                option_id=option.option_id,
                expected_version=pending.state_version,
            ),
        )
        self.assertEqual(chosen.itinerary, option.itinerary)

    async def test_all_model_and_fallback_failures_still_return_an_error(self):
        repo, old, *_ = await self.fixture("da-lat")
        service = self.service(repo)
        generate = AsyncMock(side_effect=ToolError("timeout", "model", retryable=True))
        with (
            patch.object(service, "_generate_option", generate),
            patch.object(service, "_fallback_option", AsyncMock(return_value=None)),
        ):
            with self.assertRaises(HTTPException) as error:
                await service.report(
                    "owner",
                    repo.trip.trip_id,
                    ReportIncidentRequest(
                        expected_version=1,
                        incident_type="heavy_rain",
                        affected_slot_ids=[old.days[0].slots[1].slot_id],
                    ),
                )
        self.assertEqual(error.exception.status_code, 503)
        self.assertIsNone(repo.state.pending_decision)

    async def test_legacy_itinerary_without_lodging_slots_fails_before_planning(self):
        repo, old, *_ = await self.fixture("da-lat")
        legacy = old.model_dump(mode="json")
        hotel = dict(legacy["days"][1]["slots"][0])
        hotel.update(
            slot_id="d2-s0",
            poi_id="da-lat:poi:027",
            start_time="07:00:00",
            end_time="07:30:00",
            slot_role=None,
        )
        legacy["days"][1]["slots"].insert(0, hotel)
        state = repo.state.model_dump(mode="json")
        state["profile"]["lodging"] = None
        state["itinerary"]["itinerary"] = legacy
        repo.trip.state_json = state
        service = self.service(repo)
        generate = AsyncMock()
        with patch.object(service, "_generate_option", generate):
            with self.assertRaises(HTTPException) as error:
                await service.report(
                    "owner",
                    repo.trip.trip_id,
                    ReportIncidentRequest(
                        expected_version=1,
                        incident_type="heavy_rain",
                        affected_slot_ids=[old.days[0].slots[1].slot_id],
                    ),
                )
        self.assertEqual(error.exception.status_code, 409)
        generate.assert_not_awaited()
        self.assertEqual(repo.trip.version, 1)
        self.assertIsNone(repo.state.pending_decision)

    async def test_distinct_options_are_saved_and_resumed(self):
        repo, old, morning, _, replacement, stop = await self.fixture("da-lat")
        service = self.service(repo)
        drafts = [
            _draft([morning, stop(replacement, (11, 0), (12, 0))]),
            _draft([morning, stop(replacement, (13, 0), (14, 0))]),
        ]

        def runtime(**kwargs):
            # Incident options are multi-day plans: they need the planning timeout budget.
            self.assertEqual(kwargs.get("purpose"), "planning")
            return planner(kwargs["context"], drafts.pop(0), kwargs["trace_sink"])

        with (
            patch("src.modules.trip.incident_service.create_agent_runtime", side_effect=runtime),
            patch(
                "src.modules.trip.incident_service.create_planner_agent", side_effect=lambda x: x
            ),
        ):
            pending = await service.report(
                "owner",
                repo.trip.trip_id,
                ReportIncidentRequest(
                    expected_version=1,
                    incident_type="poi_closed",
                    affected_slot_ids=[old.days[0].slots[1].slot_id],
                ),
            )
        # Stop after one validated model option; keep the reduced-day alternative.
        self.assertEqual(len(pending.options), 2)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(await service.pending("owner", repo.trip.trip_id), pending)
        self.assertEqual(repo.state.itinerary["itinerary"], old.model_dump(mode="json"))

    async def fixture(self, city, *, start=START):
        trip_id = uuid4()
        profile = _profile(start=start).model_copy(update={"destination_id": city})
        first, affected, replacement = (
            ("003", "001", "007") if city == "da-lat" else ("001", "005", "002")
        )

        def stop(number, start, end):
            return _stop(f"{city}:poi:{number}", start, end)

        morning = stop(first, (8, 30), (10, 0))
        afternoon = stop(affected, (11, 0), (12, 30))
        old_day = [morning, afternoon]

        async def sink(event):
            pass

        context = AuthenticatedRunContext(user_id="owner", trip_id=trip_id, destination_id=city)
        old = await planner(context, _draft(old_day, old_day, old_day), sink).plan(
            profile, trip_id=trip_id
        )
        self.assertTrue(old.validation.is_valid, old.validation.violations)
        completed = old.itinerary.days[0].slots[0].slot_id
        booked = old.itinerary.days[1].slots[0].slot_id
        state = TripState(
            profile=profile,
            itinerary_confirmation="confirmed",
            itinerary={
                "itinerary": old.itinerary.model_dump(mode="json"),
                "validation": old.validation.model_dump(mode="json"),
            },
            completed_slot_ids=[completed],
            bookings=[{"status": "confirmed", "slot_id": booked}],
        )
        repo = MemoryTrips(trip_id, city, state)
        return repo, old.itinerary, morning, afternoon, replacement, stop

    def service(self, repo, budget=None):
        db = AsyncMock()
        planning = TripPlanningService(db, trip_service=repo)
        planning._read_user_preferences = AsyncMock(return_value=None)
        planning._persist_trace_after_failure = AsyncMock()
        service = IncidentService(db, planning, budget or prompt_budget())
        service.trips = repo
        return service

    async def report(self, service, repo, old, incident_type, draft, *, weather=None):
        def runtime(**kwargs):
            return planner(kwargs["context"], draft, kwargs["trace_sink"], weather=weather)

        with (
            patch("src.modules.trip.incident_service.create_agent_runtime", side_effect=runtime),
            patch(
                "src.modules.trip.incident_service.create_planner_agent",
                side_effect=lambda agent: agent,
            ),
        ):
            return await service.report(
                "owner",
                repo.trip.trip_id,
                ReportIncidentRequest(
                    expected_version=repo.trip.version,
                    incident_type=incident_type,
                    affected_slot_ids=[old.days[0].slots[1].slot_id],
                ),
            )

    async def test_eight_incidents_resume_and_choose(self):
        for city in ("da-lat", "nha-trang"):
            for kind in ("heavy_rain", "poi_closed", "delay", "fatigue"):
                with self.subTest(city=city, kind=kind):
                    repo, old, morning, afternoon, replacement, stop = await self.fixture(city)
                    original = repo.state
                    service = self.service(repo)
                    self.assertEqual(
                        (await service.pending("owner", repo.trip.trip_id)).status, "no_pending"
                    )
                    if kind == "delay":
                        change = afternoon.model_copy(
                            update={
                                "start_time": stop(replacement, (13, 0), (14, 30)).start_time,
                                "end_time": stop(replacement, (13, 0), (14, 30)).end_time,
                            }
                        )
                    elif kind == "fatigue":
                        change = stop(replacement, (11, 0), (11, 45))
                    else:
                        change = stop(replacement, (11, 0), (12, 30))
                    pending = await self.report(service, repo, old, kind, _draft([morning, change]))
                    self.assertEqual(pending.status, "awaiting_user")
                    self.assertEqual(pending.state_version, 3)
                    self.assertEqual(repo.state.itinerary, original.itinerary)
                    self.assertEqual(repo.state.last_checkpoint.node, "incident_awaiting_user")
                    # Model option (deduplicated across strategies) + reduced-day fallback.
                    self.assertEqual(len(pending.options), 2)
                    fallback = pending.options[1].itinerary.days[0].slots
                    self.assertEqual([slot.slot_id for slot in fallback], [morning_id(old)])
                    option = pending.options[0]
                    self.assertTrue(option.validation.is_valid)
                    self.assertFalse(option.requires_booking_change)
                    self.assertEqual(option.itinerary.days[0].slots[0], old.days[0].slots[0])
                    self.assertEqual(option.itinerary.days[1:], old.days[1:])
                    self.assertEqual(option.itinerary.days[0].slots[1].poi_id, change.poi_id)
                    self.assertEqual(
                        option.itinerary.days[0].slots[1].start_time, change.start_time
                    )
                    self.assertEqual(option.itinerary.days[0].slots[1].end_time, change.end_time)
                    self.assertTrue(
                        all(
                            slot.destination_id == city
                            for day in option.itinerary.days
                            for slot in day.slots
                        )
                    )
                    for _ in range(2):
                        self.assertEqual(
                            await self.service(repo).pending("owner", repo.trip.trip_id), pending
                        )
                    body = ChooseIncidentRequest(
                        decision_id=pending.decision_id,
                        option_id=option.option_id,
                        expected_version=3,
                    )
                    results = await asyncio.gather(
                        *(
                            self.service(repo).choose("owner", repo.trip.trip_id, body)
                            for _ in range(2)
                        ),
                        return_exceptions=True,
                    )
                    conflicts = [result for result in results if isinstance(result, HTTPException)]
                    self.assertEqual([error.status_code for error in conflicts], [409], results)
                    chosen = next(result for result in results if not isinstance(result, Exception))
                    self.assertEqual(chosen.itinerary, option.itinerary)
                    self.assertEqual(chosen.version, 4)
                    self.assertIsNone(repo.state.pending_decision)
                    self.assertEqual(repo.state.bookings, original.bookings)
                    self.assertEqual(repo.state.completed_slot_ids, original.completed_slot_ids)
                    ids = [slot.slot_id for day in chosen.itinerary.days for slot in day.slots]
                    self.assertEqual(len(ids), len(set(ids)))
                    with self.assertRaises(HTTPException) as error:
                        await self.service(repo).choose("owner", repo.trip.trip_id, body)
                    self.assertEqual(error.exception.status_code, 409)

    async def test_weather_failure_returns_unavailable_status(self):
        start = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        repo, old, morning, _, replacement, stop = await self.fixture("da-lat", start=start)
        original = repo.state.itinerary
        weather = AsyncMock(side_effect=ToolError("unavailable", "weather"))
        pending = await self.report(
            self.service(repo),
            repo,
            old,
            "heavy_rain",
            _draft([morning, stop(replacement, (11, 0), (12, 30))]),
            weather=weather,
        )
        self.assertEqual(pending.options[0].weather_status[start], "unavailable")
        self.assertEqual(repo.state.itinerary, original)
        self.assertIsNotNone(repo.state.pending_decision)

    async def test_rejects_foreign_owner_and_protected_slot(self):
        repo, old, *_ = await self.fixture("nha-trang")
        service = self.service(repo)
        with self.assertRaises(HTTPException) as error:
            await service.pending("other-user", repo.trip.trip_id)
        self.assertEqual(error.exception.status_code, 404)
        for protected in (old.days[0].slots[0], old.days[1].slots[0]):
            with self.assertRaises(HTTPException) as error:
                await service.report(
                    "owner",
                    repo.trip.trip_id,
                    ReportIncidentRequest(
                        expected_version=1,
                        incident_type="delay",
                        affected_slot_ids=[protected.slot_id],
                    ),
                )
            self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(repo.trip.version, 1)


class IncidentCompactionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.cases = IncidentTests()
        fixture = await self.cases.fixture("da-lat")
        self.repo, self.old, self.morning, _, self.replacement, self.stop = fixture

    def draft(self):
        return _draft([self.morning, self.stop(self.replacement, (11, 0), (12, 30))])

    def events(self, service):
        calls = service.planning._persist_trace_after_failure.await_args_list
        return [event for call in calls for event in call.args[0]]

    async def test_missing_context_window_fails_before_checkpoint(self):
        def missing():
            raise ValueError("AGENT_CONTEXT_WINDOW_TOKENS is required for context compaction")

        service = self.cases.service(self.repo, missing)
        generate = AsyncMock()
        with patch.object(service, "_generate_option", generate):
            with self.assertRaises(HTTPException) as error:
                await service.report(
                    "owner",
                    self.repo.trip.trip_id,
                    ReportIncidentRequest(
                        expected_version=1,
                        incident_type="heavy_rain",
                        affected_slot_ids=[self.old.days[0].slots[1].slot_id],
                    ),
                )
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(error.exception.detail, "Agent context window is not configured")
        self.assertEqual(self.repo.trip.version, 1)
        self.assertIsNone(self.repo.state.pending_decision)
        generate.assert_not_awaited()

    async def test_long_history_is_compacted_and_summary_stored(self):
        service = self.cases.service(self.repo, prompt_budget(threshold=0))
        affected = self.old.days[0].slots[1].slot_id
        await self.cases.report(service, self.repo, self.old, "heavy_rain", self.draft())
        summary = self.repo.state.compaction_summary
        self.assertIsNotNone(summary)
        for key in (
            "goal",
            "constraints",
            "completed_slots",
            "current_status",
            "open_issues_next_steps",
        ):
            self.assertTrue(summary[key], key)
        self.assertEqual(summary["completed_slots"], [self.old.days[0].slots[0].slot_id])
        self.assertIn(self.old.days[1].slots[0].slot_id, summary["preserved_references"])
        self.assertEqual(
            summary["open_issues_next_steps"][0],
            f"Resolve heavy_rain incident for slots {affected}; "
            "next: propose options and await user choice",
        )
        self.assertEqual(summary["state_version"], 2)
        self.assertEqual(self.repo.trip.version, 3)
        compactions = [e for e in self.events(service) if e.event_type == "compaction"]
        self.assertTrue(compactions)
        self.assertEqual(
            compactions[0].payload.summary_ref, f"{self.repo.trip.trip_id}:2:compaction"
        )

    async def test_compaction_over_budget_keeps_reduced_day_option(self):
        service = self.cases.service(self.repo, prompt_budget(budget=100, threshold=0))
        original = self.repo.state.itinerary
        pending = await self.cases.report(service, self.repo, self.old, "heavy_rain", self.draft())
        self.assertEqual(len(pending.options), 1)
        self.assertEqual(
            [slot.slot_id for slot in pending.options[0].itinerary.days[0].slots],
            [morning_id(self.old)],
        )
        self.assertIsNotNone(self.repo.state.pending_decision)
        self.assertIsNone(self.repo.state.compaction_summary)
        self.assertEqual(self.repo.state.itinerary, original)

    async def test_choose_keeps_compaction_summary(self):
        service = self.cases.service(self.repo, prompt_budget(threshold=0))
        pending = await self.cases.report(service, self.repo, self.old, "heavy_rain", self.draft())
        stored = self.repo.state.compaction_summary
        await self.cases.service(self.repo).choose(
            "owner",
            self.repo.trip.trip_id,
            ChooseIncidentRequest(
                decision_id=pending.decision_id,
                option_id=pending.options[0].option_id,
                expected_version=pending.state_version,
            ),
        )
        self.assertEqual(self.repo.state.compaction_summary, stored)


def morning_id(old):
    return old.days[0].slots[0].slot_id


class IncidentRuleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        repo, old, morning, afternoon, replacement, stop = await IncidentTests().fixture("da-lat")
        self.old, self.stop, self.replacement = old, stop, replacement

    def body(self, kind, slot):
        return ReportIncidentRequest(
            expected_version=1, incident_type=kind, affected_slot_ids=[slot.slot_id]
        )

    def with_day_one(self, itinerary, slots):
        first = itinerary.days[0].model_copy(update={"slots": tuple(slots)})
        return itinerary.model_copy(update={"days": (first, *itinerary.days[1:])})

    def test_rain_does_not_force_out_an_indoor_activity(self):
        morning, afternoon = self.old.days[0].slots
        indoor = afternoon.model_copy(update={"is_outdoor": False})
        old = self.with_day_one(self.old, [morning, indoor])
        shorter = morning.model_copy(update={"end_time": morning.end_time.replace(hour=9)})
        new = self.with_day_one(self.old, [shorter, indoor])
        self.assertIsNone(_incident_rejection(old, new, self.body("heavy_rain", indoor)))

    def test_rain_still_rejects_outdoor_activity_in_the_window(self):
        morning, afternoon = self.old.days[0].slots
        outdoor = afternoon.model_copy(update={"is_outdoor": True})
        old = self.with_day_one(self.old, [morning, outdoor])
        moved_note = outdoor.model_copy(update={"note": "still outside"})
        new = self.with_day_one(self.old, [morning, moved_note])
        self.assertEqual(
            _incident_rejection(old, new, self.body("heavy_rain", outdoor)),
            "outdoor_in_rain_window",
        )

    def test_unchanged_itinerary_is_never_an_option(self):
        morning, afternoon = self.old.days[0].slots
        indoor = afternoon.model_copy(update={"is_outdoor": False})
        old = self.with_day_one(self.old, [morning, indoor])
        self.assertEqual(
            _incident_rejection(old, old, self.body("heavy_rain", indoor)),
            "itinerary_unchanged",
        )

    def test_fatigue_accepts_fewer_activities_without_walking_data(self):
        morning, afternoon = self.old.days[0].slots
        new = self.with_day_one(self.old, [morning])
        self.assertIsNone(_incident_rejection(self.old, new, self.body("fatigue", afternoon)))

    def test_protected_slot_keeps_facts_but_new_predecessor_leg_is_unverified(self):
        morning, afternoon = self.old.days[0].slots
        replacement = morning.model_copy(
            update={"slot_id": "d1-new", "poi_id": f"da-lat:poi:{self.replacement}"}
        )
        new = self.with_day_one(self.old, [replacement, afternoon])
        refreshed = _refresh_protected_legs(self.old, new, {afternoon.slot_id})
        leg = refreshed.days[0].slots[1]
        self.assertEqual(leg.travel_status, "unverified")
        self.assertIsNone(leg.travel_minutes_from_prev)
        self.assertTrue(_preserves_scope(self.old, refreshed, {afternoon.slot_id}, {1}))
        moved = afternoon.model_copy(update={"start_time": afternoon.start_time.replace(hour=12)})
        self.assertFalse(
            _preserves_scope(
                self.old,
                self.with_day_one(self.old, [replacement, moved]),
                {afternoon.slot_id},
                {1},
            )
        )

    def test_reduced_day_drops_only_unprotected_affected_activities(self):
        morning, afternoon = self.old.days[0].slots
        dropped = _drop_affected_activities(self.old, {morning.slot_id}, set())
        self.assertEqual([slot.slot_id for slot in dropped.days[0].slots], [afternoon.slot_id])
        self.assertEqual(dropped.days[0].slots[0].travel_minutes_from_prev, 0)
        self.assertIsNone(_drop_affected_activities(self.old, {morning.slot_id}, {morning.slot_id}))
