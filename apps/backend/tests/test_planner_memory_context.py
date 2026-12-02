"""Synthetic memory -> planner -> deterministic validator/API evidence, without providers."""

import asyncio
import json
import unittest
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.runnables import RunnableLambda
from pydantic import HttpUrl

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.memory.planning import (
    PlannerMemoryPolicy,
    planning_memory_policy,
    public_preferences,
)
from src.agentic.memory.reader import _extract_dietary_tags
from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlanningFacts
from src.agentic.workflows.planning.graph import build_planner_agent
from src.agentic.workflows.planning.nodes.draft_itinerary import build_planner_input
from src.agentic.workflows.planning.nodes.enrich_slots import invoke_tool as enrich_tool
from src.modules.trip.trip_planning_service import (
    TripPlanningService,
    _build_itinerary_response,
    _build_stored_state,
)
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import TripState
from tests.test_planner_graph import _Travel, _Weather

DAY = date(2026, 11, 20)


def _profile(**updates: Any) -> TripProfile:
    return TripProfile(
        destination_id="da-lat",
        start_date=DAY,
        end_date=DAY,
        travelers=Travelers(adults=2),
        budget_vnd=BudgetVnd(total=5_000_000),
        route="plan",
        transport="car",
    ).model_copy(update=updates)


def _memory(
    kind: str = "pace", value: dict[str, Any] | None = None, **updates: Any
) -> UserPreferenceMemoryItem:
    return UserPreferenceMemoryItem.model_validate(
        {
            "memory_id": uuid4(),
            "kind": kind,
            "scope": "global",
            "destination_id": None,
            "value": value if value is not None else {"preferred_pace": "relaxed"},
            "source": "Synthetic confirmation; never send this private source to a provider.",
            **updates,
        }
    )


def _snapshot(*items: UserPreferenceMemoryItem) -> UserPreferenceSnapshot:
    return UserPreferenceSnapshot(active_memories=items)


def _poi(number: int, *tags: str) -> PoiSummary:
    return PoiSummary(
        destination_id="da-lat",
        poi_id=f"da-lat:poi:{number:03}",
        name_vi=f"Synthetic POI {number}",
        name_en=f"Synthetic POI {number}",
        category="restaurant",
        opening_hours="Mo-Su 08:00-21:00",
        opening_hours_status="verified",
        ticket_price_vnd=10_000,
        price_status="verified",
        source_urls=(),
        avg_visit_minutes=None,
        tags=tags,
        source_url=HttpUrl("https://example.com/poi"),
        verified_at=DAY,
    )


def _validation(*, walking: int = 0, unverified: int = 0) -> ValidationResult:
    return ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=0,
            has_incomplete_budget=False,
            total_activity_minutes={1: 120},
            total_walking_distance_m={1: walking},
            unverified_walking_legs=unverified,
        ),
    )


def _itinerary(poi_id: str = "da-lat:poi:001") -> ItineraryDTO:
    return ItineraryDTO(
        destination_id="da-lat",
        days=(
            DayPlanDTO(
                day_number=1,
                date=DAY,
                slots=(
                    SlotDTO(
                        slot_id="d1-s1",
                        poi_id=poi_id,
                        poi_name="Synthetic POI",
                        destination_id="da-lat",
                        start_time=time(8),
                        end_time=time(10),
                        travel_minutes_from_prev=0,
                        travel_status="verified",
                        cost_vnd=None,
                        price_status="unverified",
                        is_outdoor=False,
                        opening_hours=None,
                        opening_hours_status="unverified",
                    ),
                ),
            ),
        ),
    )


class PlannerMemoryPolicyTests(unittest.TestCase):
    def test_memory_pace_is_default_and_original_profile_is_unchanged(self) -> None:
        profile = _profile()
        policy = PlannerMemoryPolicy(profile, _snapshot(_memory()))
        self.assertIsNone(profile.pace)
        self.assertEqual(policy.effective_profile.pace, "relaxed")
        self.assertEqual(policy.summary.pace_source, "memory")
        self.assertEqual(policy.summary.max_activity_minutes_per_day, 360)
        self.assertEqual(policy.summary.applied_memory_count, 1)

    def test_current_trip_wins_without_updating_memory_and_requests_confirmation(self) -> None:
        remembered = _memory(updated_at=datetime(2026, 11, 20, tzinfo=UTC))
        snapshot = _snapshot(remembered)
        policy = PlannerMemoryPolicy(_profile(pace="packed"), snapshot)
        self.assertEqual(policy.effective_profile.pace, "packed")
        self.assertEqual(policy.summary.pace_source, "trip")
        self.assertEqual(policy.summary.max_activity_minutes_per_day, 600)
        self.assertTrue(policy.summary.requires_preference_confirmation)
        self.assertEqual(policy.preview_status(remembered), "trip_override")
        self.assertEqual(policy.summary.applied_memories, ())
        self.assertEqual(policy.summary.overridden_memories[0].memory_id, remembered.memory_id)
        self.assertEqual(snapshot.active_memories[0].value["preferred_pace"], "relaxed")

    def test_only_applied_saved_revisions_are_reported_and_facts_can_be_reused(self) -> None:
        now = datetime.now(UTC)
        liked = _memory(
            "food_preference",
            {"preference": "like", "cuisine_or_dish": "vegetarian"},
            updated_at=now,
        )
        unmatched = _memory(
            "food_preference", {"preference": "like", "cuisine_or_dish": "tofu"}, updated_at=now
        )
        allergy = _memory(
            "dietary_allergy", {"item": "peanut"}, sensitivity="sensitive", updated_at=now
        )
        temporary = _memory(updated_at=now)
        snapshot = UserPreferenceSnapshot(
            active_memories=(liked, unmatched, allergy),
            trip_only_constraints=(temporary,),
            session_expires_at=now + timedelta(minutes=1),
        )
        policy = PlannerMemoryPolicy(_profile(), snapshot)
        self.assertEqual(
            policy.rank_candidates((_poi(1, "peanut"), _poi(3, "vegetarian"))),
            (_poi(3, "vegetarian"),),
        )
        self.assertEqual(policy.summary.session_constraint_count, 1)
        self.assertEqual(policy.summary.applied_memory_count, 2)
        expected = {liked.memory_id, allergy.memory_id}
        self.assertEqual({ref.memory_id for ref in policy.summary.applied_memories}, expected)
        reused = PlannerMemoryPolicy(_profile(), snapshot)
        reused.rank_candidates(policy.candidate_facts or ())
        self.assertEqual({ref.memory_id for ref in reused.summary.applied_memories}, expected)

    def test_destination_default_wins_and_cross_destination_memory_is_ignored(self) -> None:
        global_item = _memory(value={"preferred_pace": "packed"})
        local_item = _memory(scope="destination", destination_id="da-lat")
        foreign_item = _memory(
            value={"preferred_pace": "moderate"}, scope="destination", destination_id="nha-trang"
        )
        self.assertEqual(
            PlannerMemoryPolicy(
                _profile(), _snapshot(global_item, local_item, foreign_item)
            ).effective_profile.pace,
            "relaxed",
        )
        self.assertIsNone(
            PlannerMemoryPolicy(_profile(), _snapshot(foreign_item)).effective_profile.pace
        )
        self.assertEqual(
            PlannerMemoryPolicy(
                _profile(destination_id="nha-trang"), _snapshot(global_item, local_item)
            ).effective_profile.pace,
            "packed",
        )

    def test_ambiguous_defaults_are_not_guessed(self) -> None:
        policy = PlannerMemoryPolicy(
            _profile(), _snapshot(_memory(), _memory(value={"preferred_pace": "packed"}))
        )
        self.assertIsNone(policy.effective_profile.pace)
        self.assertTrue(policy.summary.requires_preference_confirmation)

    def test_food_likes_dislikes_and_visited_use_public_candidate_order(self) -> None:
        liked = _memory("food_preference", {"preference": "like", "cuisine_or_dish": "vegetarian"})
        disliked = _memory(
            "food_preference", {"preference": "dislike", "cuisine_or_dish": "seafood"}
        )
        visited = _memory(
            "visited_poi",
            {"poi_id": "da-lat:poi:004"},
            scope="destination",
            destination_id="da-lat",
        )
        policy = PlannerMemoryPolicy(_profile(), _snapshot(liked, disliked, visited))
        ranked = policy.rank_candidates(
            (_poi(1, "seafood"), _poi(4), _poi(2), _poi(3, "vegetarian"))
        )
        self.assertEqual([p.poi_id for p in ranked], [f"da-lat:poi:{n:03}" for n in (3, 2, 4, 1)])
        self.assertEqual(policy.summary.deprioritized_candidate_count, 2)
        self.assertEqual(
            _extract_dietary_tags(
                (
                    liked,
                    disliked,
                    _memory("dietary_allergy", {"item": "peanut"}, sensitivity="sensitive"),
                )
            ),
            ("vegetarian",),
        )
        self.assertEqual(
            policy.rank_candidates(ranked, must_include=("da-lat:poi:001",))[0].poi_id,
            "da-lat:poi:001",
        )

    def test_allergy_filters_known_matches_but_does_not_claim_other_food_safe(self) -> None:
        policy = PlannerMemoryPolicy(
            _profile(),
            _snapshot(
                _memory(
                    "dietary_allergy",
                    {"item": "seafood", "note": "Synthetic health detail"},
                    sensitivity="sensitive",
                )
            ),
        )
        self.assertEqual(
            [p.poi_id for p in policy.rank_candidates((_poi(1, "seafood"), _poi(2)))],
            ["da-lat:poi:002"],
        )
        result = policy.validate(_itinerary(), _validation())
        self.assertEqual(result.status, "invalid")
        self.assertIn("memory_constraint_conflict", [v.rule for v in result.violations])
        self.assertTrue(policy.summary.has_unverified_constraints)
        self.assertNotIn("seafood", result.model_dump_json())
        self.assertNotIn("Synthetic health detail", result.model_dump_json())

    def test_private_mobility_limit_and_unknown_routes_are_not_treated_as_zero(self) -> None:
        snapshot = _snapshot(
            _memory(
                "mobility",
                {
                    "note": "Synthetic private note",
                    "requires_step_free_access": True,
                    "max_walking_km_per_day": 1,
                },
                sensitivity="sensitive",
            )
        )
        policy = PlannerMemoryPolicy(_profile(), snapshot)
        self.assertEqual(len(policy.rank_candidates((_poi(1, "stairs-required"), _poi(2)))), 1)
        result = policy.validate(
            _itinerary("da-lat:poi:002"), _validation(walking=1500, unverified=1)
        )
        self.assertIn("memory_walking_limit_exceeded", [v.rule for v in result.violations])
        self.assertIn("memory_constraint_unverified", [v.rule for v in result.violations])
        self.assertIsNone(policy.summary.max_walking_distance_m_per_day)
        self.assertNotIn("Synthetic private note", result.model_dump_json())

    def test_raw_memories_health_sources_and_free_text_do_not_enter_prompt(self) -> None:
        snapshot = _snapshot(
            _memory(),
            _memory("general_note", {"note": "PRIVATE SYNTHETIC NOTE"}),
            _memory(
                "mobility",
                {"note": "PRIVATE HEALTH", "max_walking_km_per_day": 1},
                sensitivity="sensitive",
            ),
        )
        policy = PlannerMemoryPolicy(_profile(), snapshot)
        public = public_preferences(snapshot)
        assert public is not None
        payload = build_planner_input(
            {
                "profile": policy.effective_profile,
                "trip_id": uuid4(),
                "round": 0,
                "feedback": [],
                "user_preferences": public,
            }
        )
        self.assertEqual(json.loads(payload)["trip"]["pace"], "relaxed")
        self.assertEqual(json.loads(payload)["trip"]["max_activity_minutes_per_day"], 360)
        for private in ("PRIVATE", "private source", "active_memories", "max_walking_km_per_day"):
            self.assertNotIn(private, payload)
        self.assertEqual(public.active_memories, ())


class _PaceModel:
    def __init__(self) -> None:
        self.payloads: list[dict[str, Any]] = []

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        async def invoke(messages: Any) -> Output:
            payload = json.loads(messages[-1].content)
            self.payloads.append(payload)
            # First draft overfills relaxed pace. A real validator must request repair.
            duration = (
                100 if any("pace_time_exceeded" in item for item in payload["feedback"]) else 140
            )
            return schema.model_validate(
                {
                    "days": [
                        {
                            "day_number": 1,
                            "stops": [
                                {
                                    "poi_id": f"da-lat:poi:{n:03}",
                                    "start_time": f"{hour:02}:00",
                                    "end_time": f"{hour + duration // 60:02}:{duration % 60:02}",
                                }
                                for n, hour in ((1, 8), (3, 11), (4, 14))
                            ],
                        }
                    ]
                }
            )

        return RunnableLambda(invoke)


class PlannerMemoryWorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_cannot_reintroduce_candidate_excluded_by_memory(self) -> None:
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", destination_id="da-lat", trip_id=uuid4()
        )
        runtime = AgentRuntime(
            context=context,
            model=_PaceModel(),
            trace=TraceRecorder(context, AsyncMock()),
            model_provider="fake",
            model_name="synthetic",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            cast(WeatherForecastTool, _Weather()),
            travel=cast(TravelTimeTool, _Travel()),
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        facts = PlanningFacts(
            candidates=(_poi(1, "seafood"), _poi(3), _poi(4)),
            weather_status={DAY: "unavailable"},
            skill_version="1.2.0",
        )
        with (
            patch(
                "src.agentic.workflows.planning.nodes.enrich_slots.invoke_tool", wraps=enrich_tool
            ) as calls,
            patch(
                "src.agentic.workflows.planning.nodes.validate_draft.ItineraryValidator",
                side_effect=lambda **kwargs: ItineraryValidator(),
            ),
        ):
            result = await agent.plan(
                _profile(),
                trip_id=uuid4(),
                facts=facts,
                user_preferences=_snapshot(
                    _memory("dietary_allergy", {"item": "seafood"}, sensitivity="sensitive")
                ),
            )
        self.assertNotIn(
            "da-lat:poi:001", [slot.poi_id for day in result.itinerary.days for slot in day.slots]
        )
        self.assertNotIn("get_poi", [call.args[2] for call in calls.await_args_list])
        assert result.memory_context is not None
        self.assertEqual(result.memory_context.excluded_candidate_count, 1)

    async def test_gathered_memory_is_applied_without_entering_graph_state(self) -> None:
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", destination_id="da-lat", trip_id=uuid4()
        )
        model = _PaceModel()
        runtime = AgentRuntime(
            context=context,
            model=model,
            trace=TraceRecorder(context, AsyncMock()),
            model_provider="fake",
            model_name="synthetic",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            cast(WeatherForecastTool, _Weather()),
            session=AsyncMock(),
            travel=cast(TravelTimeTool, _Travel()),
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)

        async def facts_tool(runtime: Any, tools: Any, name: str, args: Any, **kwargs: Any) -> Any:
            if name == "get_user_preferences":
                return _snapshot(_memory()).model_dump(mode="json")
            if name == "search_poi":
                return {
                    "destination_id": "da-lat",
                    "items": [_poi(n).model_dump(mode="json") for n in (1, 3, 4)],
                }
            raise ToolError("unavailable", name)

        with (
            patch(
                "src.agentic.workflows.planning.nodes.gather_facts.invoke_tool",
                side_effect=facts_tool,
            ),
            patch(
                "src.agentic.workflows.planning.nodes.validate_draft.ItineraryValidator",
                side_effect=lambda **kwargs: ItineraryValidator(),
            ),
        ):
            result = await agent.plan(_profile(), trip_id=uuid4())
        assert result.memory_context is not None
        self.assertEqual(result.memory_context.pace_source, "memory")
        self.assertEqual(result.validation.summary.total_activity_minutes[1], 300)
        self.assertNotIn("private source", json.dumps(model.payloads))
        self.assertTrue(
            all(
                payload["user_preferences"] == {"default_budget_vnd": None, "locale": None}
                for payload in model.payloads
            )
        )

    async def test_memory_reaches_model_validator_and_response_with_facts_reuse(self) -> None:
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", destination_id="da-lat", trip_id=uuid4()
        )
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        model = _PaceModel()
        runtime = AgentRuntime(
            context=context,
            model=model,
            trace=TraceRecorder(context, sink),
            model_provider="fake",
            model_name="synthetic",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            cast(WeatherForecastTool, _Weather()),
            travel=cast(TravelTimeTool, _Travel()),
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        facts = PlanningFacts(
            candidates=tuple(_poi(n) for n in (1, 3, 4)),
            weather_status={DAY: "unavailable"},
            skill_version="1.2.0",
        )
        # Keep catalogue-dependent rules out of this synthetic case; pace validation is real.
        with patch(
            "src.agentic.workflows.planning.nodes.validate_draft.ItineraryValidator",
            side_effect=lambda **kwargs: ItineraryValidator(),
        ):
            relaxed, packed = await asyncio.gather(
                agent.plan(
                    _profile(), trip_id=uuid4(), facts=facts, user_preferences=_snapshot(_memory())
                ),
                agent.plan(
                    _profile(),
                    trip_id=uuid4(),
                    facts=facts,
                    user_preferences=_snapshot(_memory(value={"preferred_pace": "packed"})),
                ),
            )
        self.assertEqual(relaxed.validation.summary.total_activity_minutes[1], 300)
        self.assertEqual(relaxed.planner_rounds, 2)
        self.assertEqual(packed.validation.summary.total_activity_minutes[1], 420)
        self.assertEqual(packed.planner_rounds, 1)
        assert relaxed.memory_context is not None
        assert packed.memory_context is not None
        self.assertEqual(relaxed.memory_context.effective_pace, "relaxed")
        self.assertEqual(packed.memory_context.effective_pace, "packed")
        self.assertIsNone(planning_memory_policy.get())
        response = _build_itinerary_response(
            trip_id=uuid4(),
            run_id=uuid4(),
            version=2,
            plan_status="draft",
            planning=relaxed,
            profile=_profile(),
        )
        assert response.memory_context is not None
        self.assertEqual(response.memory_context.pace_source, "memory")
        assert response.planning_profile is not None
        assert response.planning_profile.lodging is not None
        self.assertEqual(response.planning_profile.lodging.mode, "none")
        self.assertEqual(response.planning_profile.transport, "car")
        self.assertEqual(response.planning_profile.pace, "relaxed")
        state = TripState(profile=_profile())
        stored = _build_stored_state(state, relaxed, uuid4())
        assert stored.itinerary is not None
        self.assertEqual(stored.itinerary["planning_profile"]["pace"], "relaxed")
        temporary = relaxed.model_copy(
            update={
                "memory_context": relaxed.memory_context.model_copy(
                    update={"pace_source": "session", "session_constraint_count": 1}
                )
            }
        )
        stored = _build_stored_state(state, temporary, uuid4())
        assert stored.itinerary is not None
        self.assertIsNone(stored.itinerary["planning_profile"]["pace"])
        self.assertIsNone(stored.itinerary["memory_context"]["effective_pace"])
        self.assertNotIn("private source", response.model_dump_json())
        self.assertNotIn("private source", "".join(event.model_dump_json() for event in events))
        self.assertTrue(
            any(
                "pace_time_exceeded" in item
                for payload in model.payloads
                for item in payload["feedback"]
            )
        )

    async def test_memory_read_transaction_ends_before_planning(self) -> None:
        db = AsyncMock()
        snapshot = _snapshot(_memory())
        reader = AsyncMock()
        reader.read_user_preferences.return_value = snapshot
        service = TripPlanningService(db, memory_reader=reader)
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", destination_id="da-lat", trip_id=None
        )
        self.assertEqual(await service._read_user_preferences(context), snapshot)
        db.rollback.assert_awaited_once()

    async def test_opt_out_removes_preferences_and_derived_facts_for_this_request(self) -> None:
        pace = _memory()
        food = _memory("food_preference", {"preference": "like", "cuisine_or_dish": "vegetarian"})
        visited = _memory(
            "visited_poi",
            {"poi_id": "da-lat:poi:003"},
            scope="destination",
            destination_id="da-lat",
        )
        snapshot = UserPreferenceSnapshot(
            active_memories=(pace, food, visited),
            dietary_tags=("vegetarian",),
            visited_poi_ids=("da-lat:poi:003",),
        )
        reader = AsyncMock()
        reader.read_user_preferences.return_value = snapshot
        service = TripPlanningService(AsyncMock(), memory_reader=reader)
        context = AuthenticatedRunContext(
            user_id="synthetic-owner", destination_id="da-lat", trip_id=uuid4()
        )
        selected = await service._read_user_preferences(
            context, excluded_memory_ids=(pace.memory_id, food.memory_id, visited.memory_id)
        )
        assert selected is not None
        self.assertEqual(selected.active_memories, ())
        self.assertEqual(selected.dietary_tags, ())
        self.assertEqual(selected.visited_poi_ids, ())
        self.assertIsNone(PlannerMemoryPolicy(_profile(), selected).effective_profile.pace)
        self.assertEqual(await service._read_user_preferences(context), snapshot)
        with self.assertRaises(HTTPException) as raised:
            await service._read_user_preferences(context, excluded_memory_ids=(uuid4(),))
        self.assertEqual(raised.exception.status_code, 409)
