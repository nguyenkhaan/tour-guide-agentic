import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.graph import build_planner_agent
from src.modules.trip.incident_dto import ChooseIncidentRequest, ReportIncidentRequest
from src.modules.trip.incident_service import IncidentService
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_state_dto import TripState
from tests.test_planner_graph import START, _draft, _Model, _profile, _stop, _Travel, _Weather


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
    async def test_distinct_options_are_saved_and_resumed(self):
        repo, old, morning, _, replacement, stop = await self.fixture("da-lat")
        service = self.service(repo)
        drafts = [
            _draft([morning, stop(replacement, (11, 0), (12, 0))]),
            _draft([morning, stop(replacement, (13, 0), (14, 0))]),
            _draft([morning, stop(replacement, (13, 0), (14, 0))]),
        ]

        def runtime(**kwargs):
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
        self.assertEqual(len(pending.options), 2)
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

    def service(self, repo):
        db = AsyncMock()
        planning = TripPlanningService(db, trip_service=repo)
        planning._read_user_preferences = AsyncMock(return_value=None)
        planning._persist_trace_after_failure = AsyncMock()
        service = IncidentService(db, planning)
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
                    self.assertEqual(len(pending.options), 1)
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

    async def test_weather_failure_keeps_original_itinerary(self):
        start = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() + timedelta(days=1)
        repo, old, morning, _, replacement, stop = await self.fixture("da-lat", start=start)
        original = repo.state.itinerary
        weather = AsyncMock(side_effect=ToolError("unavailable", "weather"))
        with self.assertRaises(HTTPException) as error:
            await self.report(
                self.service(repo),
                repo,
                old,
                "heavy_rain",
                _draft([morning, stop(replacement, (11, 0), (12, 30))]),
                weather=weather,
            )
        self.assertEqual(error.exception.status_code, 503)
        self.assertEqual(repo.state.itinerary, original)
        self.assertIsNone(repo.state.pending_decision)
        self.assertEqual(repo.state.last_checkpoint.node, "incident_before_replan")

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
