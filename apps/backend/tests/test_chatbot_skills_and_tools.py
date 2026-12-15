import re
import unittest
from datetime import UTC, datetime, timedelta
from importlib import import_module, util
from inspect import signature
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills import registry as skill_registry_module
from src.agentic.skills.registry import DEFAULT_SKILLS_ROOT, SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool, public_query
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.modules.booking.booking_service import BookingService
from src.modules.mocks.mock_booking import mock_booking_gateway
from src.modules.narration.narration_dto import CitationResponse, NarrationResponse
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse
from tests.test_agentic_tool_registry import _PoiHandler, _WeatherHandler
from tests.test_chatbot_model_tool_calling import _StructuredOnlyProvider
from tests.test_planner_graph import START, _agent, _draft, _profile, _Travel, _valid_day

SKILL_NAMES = ("itinerary-adjustment", "itinerary-planning", "location-qa")
SKILL_SECTIONS = (
    "description",
    "when to use",
    "input",
    "output",
    "steps",
    "constraints",
    "examples",
    "final check",
)
WORKFLOW_TOOLS = {"create_itinerary", "adjust_itinerary", "query_location_knowledge"}
LOOKUP_TOOLS = {
    "search_poi",
    "get_poi",
    "get_opening_hours",
    "get_weather_forecast",
    "get_travel_time",
}
CHATBOT_LOOKUP_TOOLS = LOOKUP_TOOLS | {"get_current_datetime"}
FORBIDDEN_FIELDS = {
    "user_id": "synthetic-other-user",
    "trip_id": str(uuid4()),
    "destination_id": "nha-trang",
    "actor": "planner",
    "approval_id": str(uuid4()),
}
VALID_INCLUDE = "da-lat:poi:002"
VALID_EXCLUDE = "da-lat:poi:003"
VALID_ACCOMMODATION = "da-lat:poi:026"
UNKNOWN_POI = "da-lat:poi:synthetic-unknown"
FOREIGN_POI = "nha-trang:poi:002"
PRIVATE_PROMPT = "synthetic private trip note for offline testing"
PRIVATE_EMAIL = "traveler@example.com"
PUBLIC_QUESTION = "What is documented about this landmark?"
PUBLIC_ANSWER = "The reviewed guide describes a landmark."
CREATE_ARGS = {
    "start_date": START.isoformat(),
    "end_date": (START + timedelta(days=1)).isoformat(),
    "adults": 2,
    "children": 0,
    "budget_total_vnd": 4_000_000,
    "lodging_mode": "none",
}
ADJUST_ARGS = {"target_days": [2], "expected_version": 2}


class ChatbotSkillTests(unittest.IsolatedAsyncioTestCase):
    def test_location_qa_is_part_of_the_reviewed_declarative_skill_set(self) -> None:
        contracts = {contract.name: contract for contract in SkillRegistry().check_all()}
        self.assertEqual(tuple(contracts), SKILL_NAMES)
        directory = DEFAULT_SKILLS_ROOT / "location-qa"
        self.assertEqual({path.name for path in directory.iterdir()}, {"SKILL.md", "contract.json"})
        skill_document = (directory / "SKILL.md").read_text(encoding="utf-8")
        sections = tuple(re.findall(r"^## (.+)$", skill_document.lower(), flags=re.MULTILINE))
        self.assertCountEqual(sections, SKILL_SECTIONS)
        self.assertIn("retrieve_knowledge", contracts["location-qa"].allowed_tools)

    def test_skill_catalog_is_deterministic_descriptive_and_does_not_include_directives(
        self,
    ) -> None:
        registry = SkillRegistry()
        self.assertTrue(
            hasattr(registry, "render_prompt_catalog"), "missing skill catalog entrypoint"
        )
        first = registry.render_prompt_catalog()
        self.assertEqual(first, registry.render_prompt_catalog())
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                self.assertIn(name, first)
                self.assertIn(registry.load(name).description, first)
        self.assertNotRegex(
            first, r"(?i)```|#!|\b(?:sudo|curl|subprocess)\b|(?:api[_ -]?key|token)\s*[:=]"
        )

    def test_skill_catalog_supports_explicit_subset(self) -> None:
        registry = SkillRegistry()
        self.assertTrue(
            hasattr(registry, "render_prompt_catalog"), "missing skill catalog entrypoint"
        )
        subset = registry.render_prompt_catalog(("location-qa",))
        self.assertIn("location-qa", subset)
        self.assertIn(registry.load("location-qa").description, subset)
        self.assertNotIn("itinerary-adjustment", subset)
        self.assertNotIn("itinerary-planning", subset)

    def test_shared_catalog_renderer_projects_only_the_selected_contract(self) -> None:
        self.assertTrue(hasattr(skill_registry_module, "render_skill_prompt_catalog"))
        contract = SkillRegistry().load("itinerary-adjustment")
        render = skill_registry_module.render_skill_prompt_catalog
        self.assertEqual(
            render((contract,)), SkillRegistry().render_prompt_catalog((contract.name,))
        )
        self.assertIn(contract.description, render((contract,)))

    async def test_chatbot_and_planner_can_run_listed_skills_and_trace_the_skill(self) -> None:
        for actor in ("chatbot", "planner"):
            with self.subTest(actor=actor):
                runner, events = self._runner(actor)
                contract = await runner.require("itinerary-adjustment", node="load_skill")
                seen_parents = []

                async def operation(parent):
                    seen_parents.append(parent)
                    return "prepared"

                result = await runner.run(contract, operation, node="adjust")
                self.assertEqual(result, "prepared")
                self.assertEqual([event.event_type for event in events], ["skill_call"])
                self.assertEqual(events[0].payload.skill_name, "itinerary-adjustment")
                self.assertEqual(events[0].event_id, seen_parents[0])

    async def test_reviewer_and_companion_skill_denial_emits_guardrail(self) -> None:
        for actor in ("local_reviewer", "budget_reviewer", "safety_reviewer", "trip_companion"):
            with self.subTest(actor=actor):
                runner, events = self._runner(actor)
                with self.assertRaises(ToolError) as raised:
                    await runner.require("itinerary-planning", node="load_skill")
                self.assertEqual(
                    (raised.exception.code, raised.exception.source),
                    ("permission_denied", "skill_registry"),
                )
                self.assertEqual([event.event_type for event in events], ["guardrail"])
                self.assertEqual(events[0].payload.rule, "skill_actor_permission")
                self.assertEqual(events[0].payload.decision, "denied")

    def _runner(self, actor: str) -> tuple[SkillRunner, list[TraceEvent]]:
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        context = self._authenticated_context(actor)
        return SkillRunner(context, SkillRegistry(), TraceRecorder(context, sink)), events

    def _authenticated_context(self, actor: str) -> AuthenticatedRunContext:
        try:
            return AuthenticatedRunContext.model_validate(
                {
                    "user_id": "synthetic-user",
                    "trip_id": uuid4(),
                    "destination_id": "da-lat",
                    "actor": actor,
                }
            )
        except ValidationError as error:
            self.fail(
                f"Authenticated context must accept the declared {actor} actor: {error.error_count()} validation errors"
            )


class ChatbotPlannerSkillTests(unittest.IsolatedAsyncioTestCase):
    async def test_planner_initial_call_traces_planning_skill(self) -> None:
        draft = _draft(*[_valid_day()] * 3)
        planner, _, events = _agent([draft])
        result = await planner.plan(_profile(), trip_id=uuid4())
        self.assertEqual(len(result.itinerary.days), 3)
        self.assertEqual(self._skills(events), {"itinerary-planning"})

    async def test_planner_previous_draft_selects_adjustment_skill(self) -> None:
        draft = _draft(*[_valid_day()] * 3)
        planner, _, events = _agent([draft])
        result = await planner.plan(_profile(), trip_id=uuid4(), previous_draft=draft)
        self.assertEqual(len(result.itinerary.days), 3)
        self.assertEqual(self._skills(events), {"itinerary-adjustment"})

    async def test_planner_reusing_facts_still_traces_explicit_adjustment_skill(self) -> None:
        draft = _draft(*[_valid_day()] * 3)
        planner, _, events = _agent([draft])
        profile, trip_id = _profile(), uuid4()
        initial = await planner.plan(profile, trip_id=trip_id)
        self.assertIsNotNone(initial.facts)
        self.assertIn("skill_name", signature(planner.plan).parameters)
        events.clear()
        result = await planner.plan(
            profile, trip_id=trip_id, facts=initial.facts, skill_name="itinerary-adjustment"
        )
        self.assertEqual(len(result.itinerary.days), 3)
        self.assertEqual(self._skills(events), {"itinerary-adjustment"})

    @staticmethod
    def _skills(events: list[TraceEvent]) -> set[str | None]:
        return {event.payload.skill_name for event in events if event.event_type == "skill_call"}


def _itinerary(context: AuthenticatedRunContext, *, version: int) -> ItineraryResponse:
    trip_id = context.trip_id or uuid4()
    return ItineraryResponse.model_validate(
        {
            "trip_id": trip_id,
            "run_id": context.run_id,
            "destination_id": context.destination_id,
            "version": version,
            "status": "draft",
            "validation_status": "valid",
            "planner_rounds": 1,
            "weather_status": {},
            "itinerary": {
                "trip_id": str(trip_id),
                "destination_id": context.destination_id,
                "days": [
                    {
                        "day_number": day,
                        "date": START + timedelta(days=day - 1),
                        "slots": [
                            {
                                "slot_id": f"day-{day}-slot-1",
                                "poi_id": poi,
                                "poi_name": f"Public fixture landmark {day}",
                                "destination_id": context.destination_id,
                                "start_time": "08:30:00",
                                "end_time": "10:00:00",
                                "slot_role": "activity",
                                "note": PRIVATE_PROMPT,
                            }
                        ],
                    }
                    for day, poi in enumerate((VALID_INCLUDE, VALID_EXCLUDE), start=1)
                ],
            },
            "validation": {
                "is_valid": True,
                "status": "valid",
                "violations": (),
                "summary": {
                    "total_cost_vnd": 0,
                    "has_incomplete_budget": True,
                    "total_activity_minutes": {},
                    "total_walking_distance_m": {},
                    "unverified_walking_legs": 0,
                },
            },
            "review_round": 1,
            "review_complete": True,
            "requires_user_attention": False,
        }
    )


def _narration(context: AuthenticatedRunContext, *, grounded: bool) -> NarrationResponse:
    citation = CitationResponse(
        chunk_id="fixture-chunk",
        doc_id="fixture-guide",
        section="Overview",
        source_url="https://example.com/public-guide",
        quote="A reviewed public landmark.",
    )
    return NarrationResponse(
        run_id=context.run_id,
        destination_id=context.destination_id,
        language="en",
        status="completed" if grounded else "insufficient_evidence",
        answer=PUBLIC_ANSWER if grounded else "The sources do not verify this.",
        citations=(citation,) if grounded else (),
        insufficient_evidence=not grounded,
        retryable=False,
        progress=(),
    )


def _schema_fields(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value.get("properties", {})).union(
            *(_schema_fields(child) for child in value.values())
        )
    if isinstance(value, list):
        return set().union(*(_schema_fields(child) for child in value))
    return set()


class ChatbotBoundWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.destinations = DestinationRegistry()
        self.poi = _PoiHandler()
        self.weather = _WeatherHandler()
        self.travel = _Travel()
        self.events: list[TraceEvent] = []
        self.create = AsyncMock()
        self.adjust = AsyncMock()
        self.narrate = AsyncMock()
        self.resolve_version = AsyncMock(return_value=2)

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    def _context(
        self, *, trip_id=..., destination="da-lat", actor="chatbot"
    ) -> AuthenticatedRunContext:
        return AuthenticatedRunContext.model_validate(
            {
                "user_id": "synthetic-user",
                "trip_id": uuid4() if trip_id is ... else trip_id,
                "destination_id": destination,
                "actor": actor,
            }
        )

    def _bundle_module(self):
        name = "src.agentic.tools.chatbot_bundle"
        self.assertIsNotNone(util.find_spec(name), "missing chatbot capabilities entrypoint")
        return import_module(name)

    def _bundle(self, context: AuthenticatedRunContext):
        module = self._bundle_module()
        runtime = AgentRuntime(
            context=context,
            model=_StructuredOnlyProvider(),
            trace=TraceRecorder(context, self._sink),
            model_provider="fake",
            model_name="synthetic-offline-model",
        )
        return module.build_chatbot_capabilities(
            runtime,
            destinations=self.destinations,
            poi=self.poi,
            weather=self.weather,
            travel=self.travel,
            create_itinerary_runner=self.create,
            adjust_itinerary_runner=self.adjust,
            location_knowledge_runner=self.narrate,
            version_resolver=self.resolve_version,
        )

    def _fixture(self, **context_fields):
        self._bundle_module()
        context = self._context(**context_fields)
        self.create.reset_mock(side_effect=True)
        self.adjust.reset_mock(side_effect=True)
        self.narrate.reset_mock(side_effect=True)
        self.resolve_version.reset_mock()
        self.events.clear()
        self.create.return_value = _itinerary(context, version=1)
        self.adjust.return_value = _itinerary(context, version=3)
        self.narrate.return_value = _narration(context, grounded=True)
        return self._bundle(context)

    def _unpinned_bundle(self, *, session: AsyncSession | None = None):
        module = self._bundle_module()
        context = self._context(trip_id=None, destination=None)
        self.create.reset_mock(side_effect=True)
        self.adjust.reset_mock(side_effect=True)
        self.narrate.reset_mock(side_effect=True)
        self.resolve_version.reset_mock()
        self.events.clear()
        runtime = AgentRuntime(
            context=context,
            model=_StructuredOnlyProvider(),
            trace=TraceRecorder(context, self._sink),
            model_provider="fake",
            model_name="synthetic-offline-model",
        )
        return module.build_chatbot_capabilities(
            runtime,
            destinations=self.destinations,
            poi=self.poi,
            weather=self.weather,
            travel=self.travel,
            session=session,
            create_itinerary_runner=self.create,
            adjust_itinerary_runner=self.adjust,
            location_knowledge_runner=self.narrate,
            version_resolver=self.resolve_version,
        )

    def _scoped(self, destination: str, *, trip_id=None) -> AuthenticatedRunContext:
        return AuthenticatedRunContext(
            user_id="synthetic-user",
            trip_id=trip_id,
            destination_id=destination,
            actor="chatbot",
        )

    async def _invoke(self, bundle, name: str, arguments: dict):
        tool = bundle.tool_registry.require(name, bundle.context)
        return await bundle.tool_registry.invoke_bound(
            tool,
            arguments,
            context=bundle.context,
            trace=TraceRecorder(bundle.context, self._sink),
            node="chatbot_tool",
            destinations=self.destinations,
        )

    def _assert_tool_trace(self, name: str, permission: str, *private_values: str) -> None:
        events = [
            event
            for event in self.events
            if event.event_type == "tool_call" and event.payload.tool_name == name
        ]
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event.payload.permission, permission)
        self.assertEqual(event.payload.status, "success")
        for value in private_values:
            self.assertNotIn(value, event.model_dump_json())

    def _assert_skill_trace(self, name: str) -> None:
        self.assertIn(
            name,
            {event.payload.skill_name for event in self.events if event.event_type == "skill_call"},
        )

    def test_bundle_wires_chatbot_skills_registry_and_scoped_tools(self) -> None:
        bundle = self._fixture()
        self.assertEqual({skill.name for skill in bundle.skills}, set(SKILL_NAMES))
        self.assertEqual(bundle.skill_prompt_catalog, SkillRegistry().render_prompt_catalog())
        self.assertEqual(bundle.context.actor, "chatbot")
        bound = bundle.tool_registry.for_context(bundle.context)
        self.assertEqual(
            {tool.name for tool in bundle.tools}, WORKFLOW_TOOLS | CHATBOT_LOOKUP_TOOLS
        )
        self.assertEqual({tool.name for tool in bound}, {tool.name for tool in bundle.tools})
        for tool in bound:
            with self.subTest(tool=tool.name):
                fields = _schema_fields(tool.get_input_schema().model_json_schema())
                self.assertTrue(
                    fields.isdisjoint(FORBIDDEN_FIELDS), fields & FORBIDDEN_FIELDS.keys()
                )

    async def test_current_datetime_is_available_without_a_destination(self) -> None:
        bundle = self._unpinned_bundle()
        output = await self._invoke(bundle, "get_current_datetime", {})
        self.assertEqual(output.timezone, "Asia/Ho_Chi_Minh")
        self.assertIsNotNone(output.current_datetime.tzinfo)
        self._assert_tool_trace("get_current_datetime", "read")
        self.assertIsNone(self.events[-1].destination_id)

    async def test_current_datetime_reads_fresh_clock_across_vietnam_year_boundary(self) -> None:
        bundle = self._unpinned_bundle()
        instants = iter(
            (
                datetime(2026, 12, 31, 16, 59, tzinfo=UTC),
                datetime(2026, 12, 31, 17, 1, tzinfo=UTC),
            )
        )
        with patch("src.agentic.tools.get_current_datetime.tool.datetime") as clock:
            clock.now.side_effect = lambda timezone: next(instants).astimezone(timezone)
            before = await self._invoke(bundle, "get_current_datetime", {})
            after = await self._invoke(bundle, "get_current_datetime", {})
        self.assertEqual(before.current_datetime.isoformat(), "2026-12-31T23:59:00+07:00")
        self.assertEqual(after.current_datetime.isoformat(), "2027-01-01T00:01:00+07:00")
        self.assertEqual(clock.now.call_count, 2)

    async def test_current_datetime_rejects_model_supplied_clock_and_context_values(self) -> None:
        bundle = self._unpinned_bundle()
        for field, value in (
            ("current_datetime", "2024-06-02T00:00:00+07:00"),
            ("timezone", "UTC"),
            ("destination_id", "da-lat"),
            ("user_id", "synthetic-other-user"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(ToolError) as error:
                    await self._invoke(bundle, "get_current_datetime", {field: value})
                self.assertEqual(error.exception.code, "invalid_data")

    def test_unpinned_chatbot_bundle_exposes_scoped_destination_and_trip_fields(self) -> None:
        try:
            bundle = self._unpinned_bundle()
        except ToolError as error:
            self.fail(
                f"Unpinned chatbot capabilities must be bindable: {error.code} from {error.source}"
            )
        tools = {tool.name: tool for tool in bundle.tools}
        self.assertEqual(set(tools), WORKFLOW_TOOLS | CHATBOT_LOOKUP_TOOLS)
        destination_scoped = {"create_itinerary", "query_location_knowledge", *LOOKUP_TOOLS}
        for name in sorted(destination_scoped):
            with self.subTest(tool=name):
                fields = _schema_fields(tools[name].get_input_schema().model_json_schema())
                self.assertIn("destination_id", fields)
                self.assertNotIn("trip_id", fields)
        adjust_fields = _schema_fields(
            tools["adjust_itinerary"].get_input_schema().model_json_schema()
        )
        self.assertIn("trip_id", adjust_fields)
        self.assertNotIn("destination_id", adjust_fields)
        for name, tool in tools.items():
            with self.subTest(tool=name):
                fields = _schema_fields(tool.get_input_schema().model_json_schema())
                self.assertTrue(fields.isdisjoint({"user_id", "actor", "approval_id"}))

    async def test_unpinned_chatbot_rejects_a_missing_destination_before_planning(self) -> None:
        bundle = self._unpinned_bundle()
        with self.assertRaises(ToolError) as raised:
            await self._invoke(bundle, "create_itinerary", CREATE_ARGS)
        self.assertEqual(raised.exception.code, "invalid_data")
        self.create.assert_not_awaited()

    async def test_unpinned_chatbot_rejects_an_unknown_destination_before_planning(self) -> None:
        bundle = self._unpinned_bundle()
        with self.assertRaises(ToolError) as raised:
            await self._invoke(
                bundle, "create_itinerary", CREATE_ARGS | {"destination_id": "synthetic-unknown"}
            )
        self.assertEqual(raised.exception.code, "invalid_data")
        self.create.assert_not_awaited()

    async def test_unpinned_chatbot_scopes_create_and_trace_to_the_requested_destination(
        self,
    ) -> None:
        bundle = self._unpinned_bundle()
        self.create.return_value = _itinerary(self._scoped("nha-trang"), version=1)
        result = await self._invoke(
            bundle, "create_itinerary", CREATE_ARGS | {"destination_id": "nha-trang"}
        )
        self.create.assert_awaited_once()
        context, profile, _input_dto = self.create.await_args.args
        self.assertEqual(
            (context.user_id, context.destination_id, context.trip_id, context.actor),
            ("synthetic-user", "nha-trang", None, "chatbot"),
        )
        self.assertEqual(profile.destination_id, "nha-trang")
        self.assertEqual(result.destination_id, "nha-trang")
        tool_events = [
            event
            for event in self.events
            if event.event_type == "tool_call" and event.payload.tool_name == "create_itinerary"
        ]
        self.assertEqual(tool_events[0].destination_id, "nha-trang")
        skill_events = [
            event
            for event in self.events
            if event.event_type == "skill_call" and event.payload.skill_name == "itinerary-planning"
        ]
        self.assertEqual(skill_events[0].destination_id, "nha-trang")

    async def test_pinned_chatbot_rejects_a_mismatched_destination(self) -> None:
        bundle = self._fixture(trip_id=None)
        with self.assertRaises(ToolError) as raised:
            await self._invoke(
                bundle, "create_itinerary", CREATE_ARGS | {"destination_id": "nha-trang"}
            )
        self.assertEqual(raised.exception.code, "invalid_data")
        self.create.assert_not_awaited()

    async def test_pinned_chatbot_rejects_a_mismatched_trip_id(self) -> None:
        bundle = self._fixture()
        with self.assertRaises(ToolError) as raised:
            await self._invoke(bundle, "adjust_itinerary", ADJUST_ARGS | {"trip_id": str(uuid4())})
        self.assertEqual(raised.exception.code, "invalid_data")
        self.adjust.assert_not_awaited()

    async def test_unpinned_chatbot_resolves_the_owned_trip_and_scopes_adjustment(self) -> None:
        trip_id = uuid4()
        calls: list[tuple[str, object]] = []
        trip = SimpleNamespace(
            trip_id=trip_id, destination_id="nha-trang", version=2, state_json={}
        )

        class FakeTripService:
            def __init__(self, session) -> None:
                self._session = session

            async def get_trip(self, user_id: str, target_trip_id, **kwargs):
                calls.append((user_id, target_trip_id))
                return trip

        with patch("src.modules.trip.trip_service.TripService", FakeTripService):
            bundle = self._unpinned_bundle(session=AsyncMock(spec=AsyncSession))
            self.adjust.return_value = _itinerary(
                self._scoped("nha-trang", trip_id=trip_id), version=3
            )
            result = await self._invoke(
                bundle, "adjust_itinerary", ADJUST_ARGS | {"trip_id": str(trip_id)}
            )

        self.assertEqual(calls, [("synthetic-user", trip_id)])
        self.adjust.assert_awaited_once()
        context, request = self.adjust.await_args.args
        self.assertEqual(
            (context.user_id, context.destination_id, context.trip_id, context.actor),
            ("synthetic-user", "nha-trang", trip_id, "chatbot"),
        )
        self.assertEqual(request.expected_version, 2)
        self.assertEqual((result.status, result.destination_id), ("draft_adjusted", "nha-trang"))
        self.assertEqual(result.trip_id, str(trip_id))

    async def test_unpinned_chatbot_reports_no_active_trip_without_leaking_a_destination(
        self,
    ) -> None:
        class FakeTripService:
            def __init__(self, session) -> None:
                self._session = session

            async def get_trip(self, user_id: str, target_trip_id, **kwargs):
                raise HTTPException(404, "Trip not found")

        with patch("src.modules.trip.trip_service.TripService", FakeTripService):
            bundle = self._unpinned_bundle(session=AsyncMock(spec=AsyncSession))
            result = await self._invoke(
                bundle, "adjust_itinerary", ADJUST_ARGS | {"trip_id": str(uuid4())}
            )

        self.assertEqual(result.status, "needs_clarification")
        self.assertIsNone(result.destination_id)
        self.assertIsNone(result.trip_id)
        self.assertIn("no_active_trip", result.issues)
        self.adjust.assert_not_awaited()

    def test_non_chatbot_actors_still_reject_unpinned_contexts(self) -> None:
        bundle = self._fixture()
        for actor in (
            "planner",
            "trip_companion",
            "local_reviewer",
            "budget_reviewer",
            "safety_reviewer",
        ):
            with self.subTest(actor=actor):
                with self.assertRaises(ToolError) as raised:
                    bundle.tool_registry.for_context(self._context(destination=None, actor=actor))
                self.assertEqual(raised.exception.code, "invalid_data")

    async def test_unpinned_lookup_tools_scope_each_call_and_trace(self) -> None:
        bundle = self._unpinned_bundle()
        result = await self._invoke(
            bundle, "search_poi", {"destination_id": "nha-trang", "query": "", "limit": 5}
        )
        self.assertEqual(self.poi.request.destination_id, "nha-trang")
        self.assertEqual(result.destination_id, "nha-trang")
        tool_events = [
            event
            for event in self.events
            if event.event_type == "tool_call" and event.payload.tool_name == "search_poi"
        ]
        self.assertEqual(tool_events[0].destination_id, "nha-trang")

    def test_other_actors_keep_their_original_toolsets_with_chatbot_workflows_enabled(self) -> None:
        bundle = self._fixture()
        baseline = {
            "planner": LOOKUP_TOOLS | {"check_restricted_area"},
            "trip_companion": LOOKUP_TOOLS,
            "local_reviewer": {"search_poi", "get_poi", "get_travel_time"},
            "budget_reviewer": {"get_poi"},
            "safety_reviewer": {"get_poi", "get_weather_forecast", "check_restricted_area"},
        }
        for actor, expected in baseline.items():
            with self.subTest(actor=actor):
                context = self._context(actor=actor)
                names = {tool.name for tool in bundle.tool_registry.for_context(context)}
                self.assertEqual(names, expected)

    def test_registry_clones_keep_chatbot_tools_without_adding_privileges(self) -> None:
        bundle = self._fixture()
        registry = bundle.tool_registry
        booking = BookingToolSet(BookingService(gateway=mock_booking_gateway))
        knowledge = Mock(spec=RetrieveKnowledgeTool)
        for port, clone in (
            ("knowledge", lambda: registry.with_knowledge(knowledge)),
            ("booking", lambda: registry.with_booking(booking)),
            ("memory", lambda: registry.with_memory(Mock(spec=MemoryToolSet))),
        ):
            with self.subTest(port=port):
                self.assertEqual(
                    {tool.name for tool in clone().for_context(bundle.context)},
                    WORKFLOW_TOOLS | CHATBOT_LOOKUP_TOOLS,
                )

    def test_attach_workflows_without_mutating_original_registry(self) -> None:
        bundle = self._fixture()
        module = self._bundle_module()
        create_tool_module = import_module("src.agentic.tools.create_itinerary.tool")
        workflow = create_tool_module.CreateItineraryTool(self.destinations, runner=self.create)
        registry = AgentToolRegistry(self.destinations, self.poi, self.weather, travel=self.travel)
        attached = registry.with_chatbot_workflows(
            module.ChatbotWorkflowTools(create_itinerary=workflow)
        )
        self.assertEqual(
            {tool.name for tool in registry.for_context(bundle.context)}, CHATBOT_LOOKUP_TOOLS
        )
        self.assertEqual(
            {tool.name for tool in attached.for_context(bundle.context)},
            CHATBOT_LOOKUP_TOOLS | {"create_itinerary"},
        )

    async def test_create_delegates_a_pinned_profile_and_projects_the_reviewed_draft(self) -> None:
        bundle = self._fixture(trip_id=None)
        result = await self._invoke(
            bundle, "create_itinerary", CREATE_ARGS | {"feedback": [PRIVATE_PROMPT]}
        )
        self.create.assert_awaited_once()
        context, profile, input_dto = self.create.await_args.args
        self.assertEqual(context, bundle.context)
        self.assertEqual(
            (profile.destination_id, profile.start_date, profile.end_date),
            (bundle.context.destination_id, START, START + timedelta(days=1)),
        )
        self.assertEqual((profile.travelers.adults, profile.budget_vnd.total), (2, 4_000_000))
        self.assertEqual(input_dto.feedback, (PRIVATE_PROMPT,))
        draft = self.create.return_value
        self.assertEqual(
            (result.status, result.trip_status, result.destination_id),
            ("draft_created", "draft", bundle.context.destination_id),
        )
        self.assertEqual(
            (result.trip_id, result.version, result.validation_status),
            (str(draft.trip_id), 1, "valid"),
        )
        self.assertTrue(result.review_status)
        self._assert_projected_days(result, draft)
        self._assert_skill_trace("itinerary-planning")
        self._assert_tool_trace("create_itinerary", "write", PRIVATE_PROMPT)

    async def test_create_rejects_each_invalid_input_before_planning(self) -> None:
        cases = (
            ("missing start", {"start_date": None}),
            ("missing end", {"end_date": None}),
            ("reversed dates", {"end_date": (START - timedelta(days=1)).isoformat()}),
            ("six days", {"end_date": (START + timedelta(days=5)).isoformat()}),
            ("zero adults", {"adults": 0}),
            ("negative children", {"children": -1}),
            ("seven travelers", {"children": 5, "child_ages": [6, 7, 8, 9, 10]}),
            ("missing child age", {"children": 1}),
            ("missing budget", {"budget_total_vnd": None}),
            ("zero budget", {"budget_total_vnd": 0}),
            ("selected lodging without POI", {"lodging_mode": "selected"}),
            (
                "selected lodging with unknown POI",
                {"lodging_mode": "selected", "accommodation_poi_id": UNKNOWN_POI},
            ),
            (
                "selected lodging with foreign POI",
                {"lodging_mode": "selected", "accommodation_poi_id": "nha-trang:poi:026"},
            ),
            (
                "overlapping POIs",
                {"must_include_poi_ids": [VALID_INCLUDE], "must_exclude_poi_ids": [VALID_INCLUDE]},
            ),
            ("unknown included POI", {"must_include_poi_ids": [UNKNOWN_POI]}),
            ("foreign included POI", {"must_include_poi_ids": [FOREIGN_POI]}),
            ("unknown excluded POI", {"must_exclude_poi_ids": [UNKNOWN_POI]}),
            ("foreign excluded POI", {"must_exclude_poi_ids": [FOREIGN_POI]}),
        )
        for case, fault in cases:
            with self.subTest(case=case):
                bundle = self._fixture(trip_id=None)
                result = await self._invoke(bundle, "create_itinerary", CREATE_ARGS | fault)
                self._assert_clarification(result)
                self.create.assert_not_awaited()

    async def test_create_accepts_six_travelers_when_all_child_ages_are_supplied(self) -> None:
        bundle = self._fixture(trip_id=None)
        arguments = CREATE_ARGS | {"adults": 1, "children": 5, "child_ages": [6, 7, 8, 9, 10]}
        result = await self._invoke(bundle, "create_itinerary", arguments)
        self.assertEqual(result.status, "draft_created")
        self.create.assert_awaited_once()
        profile = self.create.await_args.args[1]
        self.assertEqual(profile.travelers.adults, 1)
        self.assertEqual(profile.travelers.children, [6, 7, 8, 9, 10])

    async def test_create_accepts_valid_selected_lodging_and_disjoint_pois(self) -> None:
        bundle = self._fixture(trip_id=None)
        result = await self._invoke(
            bundle,
            "create_itinerary",
            CREATE_ARGS
            | {
                "lodging_mode": "selected",
                "accommodation_poi_id": VALID_ACCOMMODATION,
                "must_include_poi_ids": [VALID_INCLUDE],
                "must_exclude_poi_ids": [VALID_EXCLUDE],
            },
        )
        self.create.assert_awaited_once()
        _, profile, input_dto = self.create.await_args.args
        self.assertEqual(profile.planning_lodging().accommodation_poi_id, VALID_ACCOMMODATION)
        self.assertEqual(input_dto.must_include_poi_ids, (VALID_INCLUDE,))
        self.assertEqual(input_dto.must_exclude_poi_ids, (VALID_EXCLUDE,))
        self.assertEqual(result.status, "draft_created")

    async def test_create_maps_service_validation_rejection_without_returning_a_draft(self) -> None:
        bundle = self._fixture(trip_id=None)
        self.create.side_effect = HTTPException(422, "Synthetic itinerary validation rejected")
        result = await self._invoke(bundle, "create_itinerary", CREATE_ARGS)
        self.create.assert_awaited_once()
        self.assertEqual(result.status, "validation_failed")
        self.assertTrue(result.issues)
        self.assertEqual(result.days, ())

    async def test_create_maps_invalid_validation_dto_without_returning_a_draft(self) -> None:
        bundle = self._fixture(trip_id=None)
        data = self.create.return_value.model_dump()
        data["validation_status"] = "invalid"
        data["validation"].update(
            status="invalid",
            is_valid=False,
            violations=(
                {"rule": "slot_overlap", "severity": "error", "message": "Overlapping slots"},
            ),
        )
        self.create.return_value = ItineraryResponse.model_validate(data)
        result = await self._invoke(bundle, "create_itinerary", CREATE_ARGS)
        self.create.assert_awaited_once()
        self.assertEqual(result.status, "validation_failed")
        self.assertTrue(result.issues)
        self.assertEqual(result.days, ())

    async def test_adjust_delegates_scoped_versioned_request_and_returns_the_reviewed_revision(
        self,
    ) -> None:
        bundle = self._fixture()
        result = await self._invoke(
            bundle, "adjust_itinerary", ADJUST_ARGS | {"feedback": [PRIVATE_PROMPT]}
        )
        self.adjust.assert_awaited_once()
        context, request = self.adjust.await_args.args
        self.assertEqual(context, bundle.context)
        self.assertEqual((request.target_days, request.expected_version), ((2,), 2))
        self.assertIn(PRIVATE_PROMPT, request.instruction or "")
        self.resolve_version.assert_not_awaited()
        self.assertEqual(
            (result.status, result.trip_status, result.destination_id),
            ("draft_adjusted", "draft", bundle.context.destination_id),
        )
        self.assertEqual((result.trip_id, result.version), (str(context.trip_id), 3))
        self.assertTrue(result.preserved_completed_slots)
        self._assert_projected_days(result, self.adjust.return_value)
        self._assert_skill_trace("itinerary-adjustment")
        self._assert_tool_trace("adjust_itinerary", "write", PRIVATE_PROMPT)

    async def test_adjust_uses_resolved_version_only_when_no_version_was_supplied(self) -> None:
        bundle = self._fixture()
        result = await self._invoke(bundle, "adjust_itinerary", {"target_days": [2]})
        self.resolve_version.assert_awaited_once_with(bundle.context)
        self.adjust.assert_awaited_once()
        self.assertEqual(self.adjust.await_args.args[1].expected_version, 2)
        self.assertEqual((result.status, result.version), ("draft_adjusted", 3))

    async def test_adjust_requires_a_server_owned_trip(self) -> None:
        bundle = self._fixture(trip_id=None)
        result = await self._invoke(bundle, "adjust_itinerary", ADJUST_ARGS)
        self._assert_clarification(result)
        self.adjust.assert_not_awaited()
        self.resolve_version.assert_not_awaited()

    async def test_adjust_requires_a_directive_with_an_otherwise_valid_version(self) -> None:
        bundle = self._fixture()
        result = await self._invoke(bundle, "adjust_itinerary", {"expected_version": 2})
        self._assert_clarification(result)
        self.adjust.assert_not_awaited()

    async def test_adjust_rejects_each_invalid_directive_before_replanning(self) -> None:
        cases = (
            (
                "overlapping POIs",
                {"must_include_poi_ids": [VALID_INCLUDE], "must_exclude_poi_ids": [VALID_INCLUDE]},
            ),
            ("unknown included POI", {"must_include_poi_ids": [UNKNOWN_POI]}),
            ("foreign included POI", {"must_include_poi_ids": [FOREIGN_POI]}),
            ("unknown excluded POI", {"must_exclude_poi_ids": [UNKNOWN_POI]}),
            ("foreign excluded POI", {"must_exclude_poi_ids": [FOREIGN_POI]}),
            ("selected lodging without POI", {"lodging_mode": "selected"}),
            (
                "selected lodging with unknown POI",
                {"lodging_mode": "selected", "accommodation_poi_id": UNKNOWN_POI},
            ),
            (
                "selected lodging with foreign POI",
                {"lodging_mode": "selected", "accommodation_poi_id": "nha-trang:poi:026"},
            ),
        )
        for case, fault in cases:
            with self.subTest(case=case):
                bundle = self._fixture()
                result = await self._invoke(bundle, "adjust_itinerary", ADJUST_ARGS | fault)
                self._assert_clarification(result)
                self.adjust.assert_not_awaited()

    async def test_adjust_maps_each_service_conflict_without_returning_a_revision(self) -> None:
        for version, reason in ((1, "Stale version"), (2, "Completed slot conflict")):
            with self.subTest(reason=reason):
                bundle = self._fixture()
                self.adjust.side_effect = HTTPException(409, reason)
                result = await self._invoke(
                    bundle, "adjust_itinerary", ADJUST_ARGS | {"expected_version": version}
                )
                self.adjust.assert_awaited_once()
                self.assertEqual(self.adjust.await_args.args[1].expected_version, version)
                self.assertEqual(result.status, "conflict")
                self.assertTrue(result.issues)
                self.assertEqual(result.days, ())

    async def test_location_answer_preserves_grounded_citations_and_redacts_trace(self) -> None:
        bundle = self._fixture()
        question = f"{PUBLIC_QUESTION} {PRIVATE_PROMPT}"
        result = await self._invoke(
            bundle,
            "query_location_knowledge",
            {"question": question, "poi_id": VALID_INCLUDE, "language": "en", "mode": "detailed"},
        )
        self.narrate.assert_awaited_once_with(
            bundle.context, public_query(question), VALID_INCLUDE, "en", "detailed"
        )
        self.assertEqual(
            (result.status, result.destination_id, result.language, result.mode),
            ("answered", bundle.context.destination_id, "en", "detailed"),
        )
        self.assertEqual((result.answer, result.poi_id), (PUBLIC_ANSWER, VALID_INCLUDE))
        self.assertNotEqual(result.grounding_status, "unverified")
        self.assertEqual(len(result.citations), 1)
        citation = self.narrate.return_value.citations[0]
        self.assertEqual(
            result.citations[0].model_dump(),
            {
                "chunk_id": citation.chunk_id,
                "doc_id": citation.doc_id,
                "section": citation.section,
                "quote": citation.quote,
                "source_url": str(citation.source_url),
            },
        )
        self._assert_tool_trace(
            "query_location_knowledge", "read", question, PRIVATE_PROMPT, PUBLIC_ANSWER
        )

    async def test_location_rejects_a_real_foreign_poi_before_retrieval(self) -> None:
        bundle = self._fixture(destination="nha-trang")
        with self.assertRaises(ToolError) as raised:
            await self._invoke(
                bundle,
                "query_location_knowledge",
                {
                    "question": PUBLIC_QUESTION,
                    "poi_id": VALID_INCLUDE,
                    "language": "en",
                },
            )
        self.assertEqual(
            (raised.exception.code, raised.exception.source),
            ("permission_denied", "query_location_knowledge"),
        )
        self.narrate.assert_not_awaited()
        self.assertTrue(
            any(
                event.event_type == "guardrail" or event.payload.status == "error"
                for event in self.events
            )
        )
        self.assertNotIn(VALID_INCLUDE, "".join(event.model_dump_json() for event in self.events))

    async def test_location_applies_public_query_privacy_before_retrieval(self) -> None:
        for private_value in (PRIVATE_EMAIL, "My medical history: private"):
            with self.subTest(private_value=private_value):
                bundle = self._fixture()
                question = f"{PUBLIC_QUESTION} {private_value}"
                arguments = {"question": question, "language": "en"}
                try:
                    sanitized = public_query(question)
                except ToolError as privacy_error:
                    with self.assertRaises(ToolError) as raised:
                        await self._invoke(bundle, "query_location_knowledge", arguments)
                    self.assertEqual(raised.exception.code, privacy_error.code)
                    self.narrate.assert_not_awaited()
                else:
                    self.assertNotIn(private_value, sanitized)
                    await self._invoke(bundle, "query_location_knowledge", arguments)
                    self.narrate.assert_awaited_once_with(
                        bundle.context, sanitized, None, "en", "short"
                    )
                self.assertNotIn(
                    private_value, "".join(event.model_dump_json() for event in self.events)
                )

    async def test_location_reports_insufficient_evidence_without_fabricating_facts(self) -> None:
        bundle = self._fixture()
        self.narrate.return_value = _narration(bundle.context, grounded=False)
        question = "What are the ticket price and opening hours?"
        result = await self._invoke(
            bundle, "query_location_knowledge", {"question": question, "language": "en"}
        )
        self.narrate.assert_awaited_once_with(
            bundle.context, public_query(question), None, "en", "short"
        )
        self.assertEqual(
            (result.status, result.destination_id),
            ("insufficient_evidence", bundle.context.destination_id),
        )
        self.assertEqual(result.citations, ())
        self.assertTrue(result.warnings)
        self.assertNotRegex(result.answer, r"\d")

    def _assert_clarification(self, result) -> None:
        self.assertEqual(result.status, "needs_clarification")
        self.assertTrue(result.missing_fields or result.issues)
        self.assertIsNone(result.version)
        self.assertEqual(result.days, ())

    def _assert_projected_days(self, result, draft: ItineraryResponse) -> None:
        self.assertEqual(len(result.days), len(draft.itinerary.days))
        for projected, day in zip(result.days, draft.itinerary.days, strict=True):
            self.assertEqual((projected.day_number, projected.date), (day.day_number, day.date))
            self.assertEqual(len(projected.slots), len(day.slots))
            for projected_slot, slot in zip(projected.slots, day.slots, strict=True):
                self.assertEqual(
                    (projected_slot.slot_id, projected_slot.poi_id, projected_slot.poi_name),
                    (slot.slot_id, slot.poi_id, slot.poi_name),
                )
                self.assertEqual(projected_slot.slot_role, slot.slot_role)
                self.assertEqual(projected_slot.start_time, slot.start_time.isoformat())
                self.assertEqual(projected_slot.end_time, slot.end_time.isoformat())
