"""Blind spec-first tests for PS2.1.4 planner agent refactor (AC 1..AC 8)."""

import copy
import shutil
import tempfile
import unittest
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import yaml
from fastapi import HTTPException
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BindParameter,
    BooleanClauseList,
    ColumnElement,
    Grouping,
    Null,
)
from sqlalchemy.sql.functions import FunctionElement

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import DEFAULT_SKILLS_ROOT, SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import SearchPoiRequest
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import (
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.db import get_db
from src.models.memory_items import MemoryItemModel
from src.models.trip_states import TripStateModel
from src.models.user_profiles import UserProfileModel
from src.modules.trip import trip_dto
from src.modules.trip.trip_planning_service import TripPlanningService
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_itinerary_api import _profile, _result
from tests.test_trip_workflow_service import FakeSession, FakeTripService

PLANNING = "src.modules.trip.trip_planning_service"
TRIP_SERVICE_MOD = "src.modules.trip.trip_service"


class _FakeScalars:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def __iter__(self):
        return iter(self._rows)


class _FakeQueryResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalars(self) -> _FakeScalars:
        return _FakeScalars(self._rows)

    def all(self) -> list[Any]:
        return list(self._rows)


def _eval_sql_expr(expr: Any, row: Any, *, now: datetime) -> Any:
    if isinstance(expr, Grouping):
        return _eval_sql_expr(expr.element, row, now=now)
    if isinstance(expr, BooleanClauseList):
        op_name = getattr(expr.operator, "__name__", "")
        values = [_eval_sql_expr(clause, row, now=now) for clause in expr.clauses]
        if op_name == "and_":
            return all(values)
        if op_name == "or_":
            return any(values)
        raise AssertionError(f"Unsupported BooleanClauseList operator: {op_name}")
    if isinstance(expr, BinaryExpression):
        left = _eval_sql_expr(expr.left, row, now=now)
        right = _eval_sql_expr(expr.right, row, now=now)
        op_name = getattr(expr.operator, "__name__", "")
        if op_name in ("eq", "is_"):
            return left == right
        if op_name in ("ne", "is_not", "isnot"):
            return left != right
        if op_name == "gt":
            return left is not None and right is not None and left > right
        if op_name == "ge":
            return left is not None and right is not None and left >= right
        if op_name == "lt":
            return left is not None and right is not None and left < right
        if op_name == "le":
            return left is not None and right is not None and left <= right
        if op_name == "in_op":
            return left in right
        raise AssertionError(f"Unsupported BinaryExpression operator: {op_name}")
    if isinstance(expr, BindParameter):
        return expr.value
    if isinstance(expr, Null):
        return None
    if isinstance(expr, FunctionElement) and getattr(expr, "name", "").lower() == "now":
        return now
    if isinstance(expr, ColumnElement) and hasattr(expr, "key") and expr.key:
        return getattr(row, expr.key)
    raise AssertionError(f"Unsupported SQL expression node: {type(expr).__name__}")


class _InMemoryReadSession:
    """AsyncSession double that evaluates real SQLAlchemy WHERE clauses against ORM rows."""

    def __init__(
        self,
        *,
        profiles: list[UserProfileModel] | None = None,
        memories: list[MemoryItemModel] | None = None,
        trips: list[TripStateModel] | None = None,
        now: datetime | None = None,
    ) -> None:
        self.profiles = list(profiles or [])
        self.memories = list(memories or [])
        self.trips = list(trips or [])
        self.now = now or datetime.now(UTC)

    def _rows_for(self, statement: Any) -> list[Any]:
        froms = list(statement.get_final_froms()) if hasattr(statement, "get_final_froms") else []
        table_names = {getattr(item, "name", "") for item in froms}
        if "memory_items" in table_names:
            candidates = self.memories
        elif "user_profiles" in table_names:
            candidates = self.profiles
        elif "trip_states" in table_names:
            candidates = self.trips
        else:
            candidates = []
        where = getattr(statement, "whereclause", None)
        if where is None:
            return list(candidates)
        return [row for row in candidates if _eval_sql_expr(where, row, now=self.now)]

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeQueryResult:
        return _FakeQueryResult(self._rows_for(statement))

    async def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> _FakeScalars:
        return _FakeScalars(self._rows_for(statement))

    async def rollback(self) -> None:
        return None

    async def commit(self) -> None:
        return None


class _FakeWeatherTool:
    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        hour = WeatherHour(
            time=datetime.combine(request.date, datetime.min.time(), tzinfo=UTC),
            temperature_c=21.0,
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
            distance_meters=3000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


class _FakeModel:
    def __init__(self, outputs: list[PlannerDraft]) -> None:
        self.outputs = outputs
        self.inputs: list[Any] = []

    def structured(self, schema: type[PlannerDraft]) -> RunnableLambda:
        async def invoke(value: Any) -> PlannerDraft:
            self.inputs.append(value)
            return self.outputs[min(len(self.inputs), len(self.outputs)) - 1]

        return RunnableLambda(invoke)

    def all_content(self) -> str:
        return "\n".join(str(msg.content) for call in self.inputs for msg in call)


def _two_day_state(*, completed_slot_ids: list[str] | None = None) -> dict[str, Any]:
    day1 = DayPlanDTO(
        day_number=1,
        date=date(2026, 12, 1),
        slots=(
            SlotDTO(
                slot_id="d1-s1",
                poi_id="da-lat:poi:003",
                poi_name="Dinh III Bảo Đại",
                destination_id="da-lat",
                start_time=time(9, 0),
                end_time=time(10, 30),
                travel_minutes_from_prev=0,
                travel_status="verified",
                cost_vnd=25_000,
                price_status="verified",
                opening_hours="Mo-Su 07:00-17:30",
                opening_hours_status="verified",
            ),
        ),
    )
    day2 = DayPlanDTO(
        day_number=2,
        date=date(2026, 12, 2),
        slots=(
            SlotDTO(
                slot_id="d2-s1",
                poi_id="da-lat:poi:005",
                poi_name="Hồ Than Thở",
                destination_id="da-lat",
                start_time=time(9, 0),
                end_time=time(10, 30),
                travel_minutes_from_prev=0,
                travel_status="verified",
                cost_vnd=20_000,
                price_status="verified",
                opening_hours="Mo-Su 07:30-17:00",
                opening_hours_status="verified",
            ),
        ),
    )
    itinerary = ItineraryDTO(destination_id="da-lat", days=(day1, day2))
    profile = _profile()
    profile["start_date"] = "2026-12-01"
    profile["end_date"] = "2026-12-02"
    profile["lodging"] = {"mode": "none"}
    return {
        "profile": profile,
        "itinerary_confirmation": "confirmed",
        "completed_slot_ids": list(completed_slot_ids or []),
        "itinerary": {
            "itinerary": itinerary.model_dump(mode="json"),
            "validation": _result(uuid4()).validation.model_dump(mode="json"),
        },
    }


def _context(
    *,
    user_id: str = "user-a",
    trip_id: UUID | None = None,
    destination_id: str = "da-lat",
    actor: str = "planner",
) -> AuthenticatedRunContext:
    return AuthenticatedRunContext(
        user_id=user_id,
        trip_id=trip_id or uuid4(),
        destination_id=destination_id,
        actor=actor,  # type: ignore[arg-type]
    )


class MemoryReaderAndUserPreferencesTests(unittest.IsolatedAsyncioTestCase):
    def test_user_preference_contracts_forbid_extra_fields_and_user_id(self) -> None:
        from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot

        mem_id = uuid4()
        item = UserPreferenceMemoryItem(
            memory_id=mem_id,
            scope="destination",
            destination_id="da-lat",
            kind="food_preference",
            sensitivity="normal",
            value={"tag": "vegetarian"},
            source="User explicitly confirmed vegetarian meals",
        )
        snapshot = UserPreferenceSnapshot(
            default_budget_vnd=4_000_000,
            locale="vi",
            profile_preferences={"pace": "relaxed"},
            active_memories=(item,),
            visited_poi_ids=("da-lat:poi:002",),
            dietary_tags=("vegetarian",),
        )
        self.assertEqual(snapshot.active_memories[0].memory_id, mem_id)
        with self.assertRaises(ValidationError):
            UserPreferenceMemoryItem.model_validate({**item.model_dump(), "user_id": "user-a"})
        with self.assertRaises(ValidationError):
            UserPreferenceSnapshot.model_validate({**snapshot.model_dump(), "user_id": "user-a"})

    async def test_memory_reader_enforces_owner_expiry_destination_and_consent(self) -> None:
        from src.agentic.memory.reader import MemoryReader

        now = datetime.now(UTC)
        future = now + timedelta(days=20)
        past = now - timedelta(days=1)
        profile = UserProfileModel(
            user_id="user-a",
            display_name="Traveler A",
            preferences_json={"pace": "relaxed", "interests": ["nature"]},
            default_budget_vnd=6_000_000,
            locale="vi",
            created_at=now,
            updated_at=now,
        )
        foreign_profile = UserProfileModel(
            user_id="user-b",
            display_name="Traveler B",
            preferences_json={"pace": "packed"},
            default_budget_vnd=9_000_000,
            locale="en",
            created_at=now,
            updated_at=now,
        )
        active_global = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="global",
            destination_id=None,
            kind="food_preference",
            sensitivity="normal",
            value={"preference": "like", "cuisine_or_dish": "vegetarian"},
            source="User confirmed vegetarian",
            consent_at=None,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )
        active_dest = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="destination",
            destination_id="da-lat",
            kind="visited_poi",
            sensitivity="normal",
            value={"poi_id": "da-lat:poi:002"},
            source="Completed on previous trip",
            consent_at=None,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )
        consented_sensitive = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="global",
            destination_id=None,
            kind="dietary_allergy",
            sensitivity="sensitive",
            value={"allergy": "peanut"},
            source="User consented allergy",
            consent_at=now,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )
        unconsented_sensitive = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="global",
            destination_id=None,
            kind="mobility",
            sensitivity="sensitive",
            value={"avoid_stairs": True},
            source="No consent given",
            consent_at=None,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )
        expired_item = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="global",
            destination_id=None,
            kind="general_note",
            sensitivity="normal",
            value={"note": "expired"},
            source="Old note",
            consent_at=None,
            created_at=past - timedelta(days=90),
            updated_at=past - timedelta(days=90),
            expires_at=past,
        )
        other_dest = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-a",
            scope="destination",
            destination_id="nha-trang",
            kind="visited_poi",
            sensitivity="normal",
            value={"poi_id": "nha-trang:poi:001"},
            source="Visited Nha Trang",
            consent_at=None,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )
        foreign_mem = MemoryItemModel(
            memory_id=uuid4(),
            user_id="user-b",
            scope="global",
            destination_id=None,
            kind="general_note",
            sensitivity="normal",
            value={"note": "secret"},
            source="Foreign user",
            consent_at=None,
            created_at=now,
            updated_at=now,
            expires_at=future,
        )

        session = _InMemoryReadSession(
            profiles=[profile, foreign_profile],
            memories=[
                active_global,
                active_dest,
                consented_sensitive,
                unconsented_sensitive,
                expired_item,
                other_dest,
                foreign_mem,
            ],
            now=now,
        )
        reader = MemoryReader(session)  # type: ignore[arg-type]
        snapshot = await reader.read_user_preferences(
            _context(user_id="user-a", destination_id="da-lat")
        )

        returned_ids = {item.memory_id for item in snapshot.active_memories}
        self.assertEqual(
            returned_ids,
            {active_global.memory_id, active_dest.memory_id, consented_sensitive.memory_id},
        )
        self.assertEqual(snapshot.default_budget_vnd, 6_000_000)
        self.assertEqual(snapshot.locale, "vi")
        self.assertEqual(snapshot.profile_preferences["pace"], "relaxed")
        self.assertIn("da-lat:poi:002", snapshot.visited_poi_ids)
        self.assertNotIn("nha-trang:poi:001", snapshot.visited_poi_ids)
        self.assertTrue(
            any("vegetarian" in tag or "peanut" in tag for tag in snapshot.dietary_tags)
        )
        self.assertNotIn("user-a", snapshot.model_dump_json())
        self.assertNotIn("user_id", snapshot.model_dump_json())

    async def test_get_user_preferences_tool_hides_identity_from_schema_and_output(self) -> None:
        from src.agentic.tools.get_user_preferences.contract import GetUserPreferencesArguments

        now = datetime.now(UTC)
        session = _InMemoryReadSession(
            profiles=[
                UserProfileModel(
                    user_id="user-a",
                    display_name="Traveler A",
                    preferences_json={"pace": "relaxed"},
                    default_budget_vnd=3_500_000,
                    locale="vi",
                    created_at=now,
                    updated_at=now,
                )
            ],
            memories=[
                MemoryItemModel(
                    memory_id=uuid4(),
                    user_id="user-a",
                    scope="global",
                    destination_id=None,
                    kind="food_preference",
                    sensitivity="normal",
                    value={"tag": "vegetarian"},
                    source="User preference",
                    consent_at=None,
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=30),
                )
            ],
            now=now,
        )
        for bad in ({"user_id": "user-b"}, {"destination_id": "nha-trang"}):
            with self.assertRaises(ValidationError):
                GetUserPreferencesArguments.model_validate(bad)

        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            session=session,  # type: ignore[arg-type]
        )
        tools = {tool.name: tool for tool in registry.for_context(_context())}
        self.assertIn("get_user_preferences", tools)
        forbidden = {"destination_id", "user_id", "trip_id", "actor", "approval_id"}
        self.assertFalse(forbidden & set(tools["get_user_preferences"].args))

        with self.assertRaises(ValidationError):
            await tools["get_user_preferences"].ainvoke({"user_id": "user-b"})

        result = await tools["get_user_preferences"].ainvoke({})
        serialized = result.model_dump_json()
        self.assertNotIn("user-a", serialized)
        self.assertNotIn("user_id", serialized)
        self.assertEqual(result.default_budget_vnd, 3_500_000)


class TripContextToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_trip_context_tool_hides_identity_and_returns_sanitized_state(self) -> None:
        from src.agentic.tools.get_trip_context.contract import GetTripContextArguments

        for bad in (
            {"user_id": "user-b"},
            {"destination_id": "nha-trang"},
            {"trip_id": str(uuid4())},
        ):
            with self.assertRaises(ValidationError):
                GetTripContextArguments.model_validate(bad)

        now = datetime.now(UTC)
        trip_id = uuid4()
        state = _two_day_state(completed_slot_ids=["d1-s1"])
        state["profile"]["travelers"] = {"adults": 2, "children": [7], "child_heights_cm": [120]}
        state["profile"]["preferred_poi_ids"] = ["da-lat:poi:002"]
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Dalat Family",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=5,
            state_json=state,
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[trip_row], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            session=session,  # type: ignore[arg-type]
        )
        tools = {tool.name: tool for tool in registry.for_context(_context(trip_id=trip_id))}
        self.assertIn("get_trip_context", tools)
        forbidden = {"destination_id", "user_id", "trip_id", "actor", "approval_id"}
        self.assertFalse(forbidden & set(tools["get_trip_context"].args))

        output = await tools["get_trip_context"].ainvoke({})
        dumped = output.model_dump_json()
        self.assertNotIn("user-a", dumped)
        self.assertNotIn("user_id", dumped)
        self.assertEqual(output.itinerary_confirmation, "confirmed")
        self.assertEqual(list(output.completed_slot_ids), ["d1-s1"])
        self.assertEqual(output.profile.travelers.child_heights_cm, [120])
        self.assertEqual(output.profile.preferred_poi_ids, ["da-lat:poi:002"])
        self.assertIsNotNone(output.itinerary)
        self.assertIsNotNone(output.validation)

    async def test_get_trip_context_tool_rejects_foreign_or_missing_trip(self) -> None:
        now = datetime.now(UTC)
        trip_id = uuid4()
        foreign_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-b",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Foreign Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=1,
            state_json=_two_day_state(),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[foreign_row], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            session=session,  # type: ignore[arg-type]
        )
        tool = registry.require("get_trip_context", _context(user_id="user-a", trip_id=trip_id))
        with self.assertRaises(ToolError) as raised:
            await tool.ainvoke({})
        self.assertEqual(raised.exception.code, "not_found")


class RichPoiMetadataAndPlannerTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_poi_and_get_poi_expose_2026_11_14_metadata_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "data"
            shutil.copytree(REPOSITORY_ROOT / "data", root)
            path = root / "destinations/da-lat/pois.yaml"
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
            poi = document["pois"][0]
            source_id = poi["source_urls"][0]["source_id"]
            poi["visit_duration_range_minutes"] = {"min": 45, "max": 90, "source_id": source_id}
            poi["opening_hours_scope"] = "main_gate"
            poi["operating_rule_note"] = "Last cable car 30 minutes before closing."
            poi["access_status"] = "open_with_reservation"
            poi["last_entry_time"] = "16:00"
            poi["mass_schedule"] = {
                "weekday": ["05:30", "17:15"],
                "sunday": ["07:00", "08:30"],
                "source_id": source_id,
            }
            poi["check_in_time"] = "14:00"
            poi["check_out_time"] = "12:00"
            path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")

            registry = DestinationRegistry(root)
            search_res = await PoiSearchTool(registry)(
                SearchPoiRequest(destination_id="da-lat", limit=5)
            )
            tool_registry = AgentToolRegistry(
                registry,
                PoiSearchTool(registry),
                _FakeWeatherTool(),
            )
            get_poi_tool = tool_registry.require("get_poi", _context(destination_id="da-lat"))
            detail_res = await get_poi_tool.ainvoke({"poi_id": poi["poi_id"]})

        for obj in (search_res.items[0], detail_res):
            self.assertEqual(obj.visit_duration_range_minutes.min, 45)
            self.assertEqual(obj.visit_duration_range_minutes.max, 90)
            self.assertEqual(obj.opening_hours_scope, "main_gate")
            self.assertEqual(obj.operating_rule_note, "Last cable car 30 minutes before closing.")
            self.assertEqual(obj.access_status, "open_with_reservation")
            self.assertEqual(obj.last_entry_time, "16:00")
            self.assertEqual(obj.mass_schedule.weekday, ["05:30", "17:15"])
            self.assertEqual(obj.check_in_time, "14:00")
            self.assertEqual(obj.check_out_time, "12:00")

    async def test_planner_computes_group_ticket_cost_and_keeps_missing_child_height_unverified(
        self,
    ) -> None:
        draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001",
                            start_time=time(8, 30),
                            end_time=time(10, 0),
                        ),
                        PlannerDraftStop(
                            poi_id="da-lat:poi:007",
                            start_time=time(10, 30),
                            end_time=time(12, 0),
                        ),
                    ],
                )
            ]
        )

        async def run_for_travelers(travelers: Travelers):
            context = _context()
            events: list[TraceEvent] = []

            async def sink(event: TraceEvent) -> None:
                events.append(event)

            runtime = AgentRuntime(
                context=context,
                model=_FakeModel([draft]),  # type: ignore[arg-type]
                trace=TraceRecorder(context, sink),
                model_provider="fake",
                model_name="fake-planner",
            )
            destinations = DestinationRegistry()
            tools = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                _FakeWeatherTool(),
                travel=_FakeTravelTool(),  # type: ignore[arg-type]
            )
            agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
            profile = TripProfile(
                destination_id="da-lat",
                start_date=date(2026, 12, 20),
                end_date=date(2026, 12, 20),
                travelers=travelers,
                budget_vnd=BudgetVnd(total=5_000_000),
                interests=["nature", "photography"],
                pace="moderate",
                transport="motorbike",
                missing_info=[],
                route="plan",
            )
            return await agent.plan(profile, trip_id=context.trip_id or uuid4())

        with_heights = await run_for_travelers(
            Travelers(adults=2, children=[5], child_heights_cm=[110])
        )
        slots = with_heights.itinerary.days[0].slots
        # da-lat:poi:001: 2 * 80_000 + 1 * 50_000 = 210_000
        self.assertEqual(slots[0].cost_vnd, 210_000)
        self.assertEqual(slots[0].price_status, "verified")
        # da-lat:poi:007: >=140cm 80_000 * 2 + <120cm 0 = 160_000
        self.assertEqual(slots[1].cost_vnd, 160_000)
        self.assertEqual(slots[1].price_status, "verified")

        missing_heights = await run_for_travelers(Travelers(adults=2, children=[5]))
        slot_height_tiered = missing_heights.itinerary.days[0].slots[1]
        self.assertIsNone(slot_height_tiered.cost_vnd)
        self.assertEqual(slot_height_tiered.price_status, "unverified")

    async def test_planner_gather_facts_uses_preferred_pois_and_active_memories(self) -> None:
        from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot

        draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:023",
                            start_time=time(11, 30),
                            end_time=time(13, 0),
                        ),
                    ],
                )
            ]
        )
        context = _context()
        model = _FakeModel([draft])

        async def sink(event: TraceEvent) -> None:
            return None

        runtime = AgentRuntime(
            context=context,
            model=model,  # type: ignore[arg-type]
            trace=TraceRecorder(context, sink),
            model_provider="fake",
            model_name="fake-planner",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
        )
        agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        profile = TripProfile(
            destination_id="da-lat",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 20),
            travelers=Travelers(adults=2),
            budget_vnd=BudgetVnd(total=5_000_000),
            interests=["food"],
            pace="relaxed",
            transport="motorbike",
            preferred_poi_ids=["da-lat:poi:023"],
            missing_info=[],
            route="plan",
        )
        prefs = UserPreferenceSnapshot(
            active_memories=(
                UserPreferenceMemoryItem(
                    memory_id=uuid4(),
                    scope="global",
                    destination_id=None,
                    kind="food_preference",
                    sensitivity="normal",
                    value={"diet": "vegetarian"},
                    source="User confirmed vegetarian",
                ),
                UserPreferenceMemoryItem(
                    memory_id=uuid4(),
                    scope="destination",
                    destination_id="da-lat",
                    kind="visited_poi",
                    sensitivity="normal",
                    value={"poi_id": "da-lat:poi:002"},
                    source="Visited previously",
                ),
            ),
            visited_poi_ids=("da-lat:poi:002",),
            dietary_tags=("vegetarian",),
        )
        result = await agent.plan(
            profile,
            trip_id=context.trip_id or uuid4(),
            user_preferences=prefs,
        )
        self.assertIsNotNone(result.facts)
        candidate_ids = [poi.poi_id for poi in result.facts.candidates]
        self.assertIn("da-lat:poi:023", candidate_ids)
        # Preferred POI should be prioritized near the top, while visited_poi is demoted below it
        if "da-lat:poi:002" in candidate_ids:
            self.assertLess(
                candidate_ids.index("da-lat:poi:023"), candidate_ids.index("da-lat:poi:002")
            )
        prompt_text = model.all_content().lower()
        self.assertIn("vegetarian", prompt_text)
        self.assertNotIn("user-a", prompt_text)


class DeclarativeSkillsTests(unittest.IsolatedAsyncioTestCase):
    def test_itinerary_planning_v1_2_0_and_itinerary_adjustment_v1_0_0_contracts(self) -> None:
        contracts = {contract.name: contract for contract in SkillRegistry().check_all()}
        self.assertIn("itinerary-planning", contracts)
        self.assertIn("itinerary-adjustment", contracts)

        planning = contracts["itinerary-planning"]
        self.assertEqual(planning.version, "1.2.0")
        expected_tools = {
            "search_poi",
            "get_poi",
            "get_opening_hours",
            "check_restricted_area",
            "get_weather_forecast",
            "get_travel_time",
            "get_user_preferences",
            "get_trip_context",
            "validate_itinerary_candidate",
            "retrieve_knowledge",
        }
        self.assertTrue(expected_tools.issubset(set(planning.allowed_tools)))

        adjustment = contracts["itinerary-adjustment"]
        self.assertEqual(adjustment.version, "1.0.0")
        self.assertTrue(
            {
                "get_user_preferences",
                "get_trip_context",
                "validate_itinerary_candidate",
                "retrieve_knowledge",
            }.issubset(set(adjustment.allowed_tools))
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copytree(
                DEFAULT_SKILLS_ROOT / "itinerary-adjustment", root / "itinerary-adjustment"
            )
            (root / "itinerary-adjustment" / "helper.py").write_text(
                "print('bad')", encoding="utf-8"
            )
            with self.assertRaises(ToolError) as raised:
                SkillRegistry(root).load("itinerary-adjustment")
        self.assertEqual(raised.exception.code, "invalid_data")

    async def test_skill_runner_executes_itinerary_adjustment_for_planner_and_denies_reviewer(
        self,
    ) -> None:
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        planner_ctx = _context(actor="planner")
        runner = SkillRunner(planner_ctx, SkillRegistry(), TraceRecorder(planner_ctx, sink))
        contract = await runner.require("itinerary-adjustment", node="load_skill")

        async def operation(_skill_event_id: object) -> str:
            return "adjusted"

        result = await runner.run(contract, operation, node="adjust_plan")
        self.assertEqual(result, "adjusted")
        self.assertEqual([e.event_type for e in events], ["skill_call"])
        self.assertEqual(events[0].payload.skill_name, "itinerary-adjustment")
        self.assertEqual(events[0].payload.skill_version, "1.0.0")

        denied_events: list[TraceEvent] = []

        async def denied_sink(event: TraceEvent) -> None:
            denied_events.append(event)

        reviewer_ctx = _context(actor="safety_reviewer")
        reviewer_runner = SkillRunner(
            reviewer_ctx, SkillRegistry(), TraceRecorder(reviewer_ctx, denied_sink)
        )
        with self.assertRaises(ToolError) as raised:
            await reviewer_runner.require("itinerary-adjustment", node="load_skill")
        self.assertEqual(raised.exception.code, "permission_denied")
        self.assertEqual([e.event_type for e in denied_events], ["guardrail"])


class ValidateItineraryCandidateToolTests(unittest.IsolatedAsyncioTestCase):
    def test_validate_candidate_schema_forbids_server_context_fields(self) -> None:
        from src.agentic.tools.validate_itinerary_candidate.contract import (
            ValidateItineraryCandidateArguments,
        )

        for bad in (
            {"days": [], "user_id": "user-a"},
            {"days": [], "destination_id": "da-lat"},
            {"days": [], "trip_id": str(uuid4())},
        ):
            with self.assertRaises(ValidationError):
                ValidateItineraryCandidateArguments.model_validate(bad)

    async def test_validate_candidate_checks_completed_slots_and_validator_rules(self) -> None:
        from src.agentic.tools.validate_itinerary_candidate.contract import (
            CandidateValidationOutput,
        )

        now = datetime.now(UTC)
        trip_id = uuid4()
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            requested_destination="Đà Lạt",
            title="Dalat Trip",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            status="planned",
            version=5,
            state_json=_two_day_state(completed_slot_ids=["d1-s1"]),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=10),
        )
        session = _InMemoryReadSession(trips=[trip_row], now=now)
        destinations = DestinationRegistry()
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
            session=session,  # type: ignore[arg-type]
        )
        tools = {tool.name: tool for tool in registry.for_context(_context(trip_id=trip_id))}
        self.assertIn("validate_itinerary_candidate", tools)
        forbidden = {"destination_id", "user_id", "trip_id", "actor", "approval_id"}
        self.assertFalse(forbidden & set(tools["validate_itinerary_candidate"].args))

        valid_candidate = {
            "days": [
                {
                    "day_number": 1,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:003",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
                {
                    "day_number": 2,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:002",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
            ]
        }
        ok = await tools["validate_itinerary_candidate"].ainvoke(valid_candidate)
        self.assertIsInstance(ok, CandidateValidationOutput)
        self.assertTrue(ok.is_valid)
        self.assertTrue(ok.preserved_completed_slots)
        self.assertNotEqual(ok.status, "invalid")

        # Removing / altering the completed slot d1-s1 (da-lat:poi:003 at 09:00-10:30) fails
        altered_completed = {
            "days": [
                {
                    "day_number": 1,
                    "stops": [
                        {
                            "poi_id": "da-lat:poi:002",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
                valid_candidate["days"][1],
            ]
        }
        broken = await tools["validate_itinerary_candidate"].ainvoke(altered_completed)
        self.assertFalse(broken.preserved_completed_slots)
        self.assertFalse(broken.is_valid)
        self.assertEqual(broken.status, "invalid")

        # Cross-destination POI fails validation
        cross_dest = {
            "days": [
                valid_candidate["days"][0],
                {
                    "day_number": 2,
                    "stops": [
                        {
                            "poi_id": "nha-trang:poi:001",
                            "start_time": "09:00:00",
                            "end_time": "10:30:00",
                        }
                    ],
                },
            ]
        }
        cross = await tools["validate_itinerary_candidate"].ainvoke(cross_dest)
        self.assertFalse(cross.is_valid)
        self.assertEqual(cross.status, "invalid")
        self.assertTrue(cross.violations)


class ManualSlotAddRemoveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        weather = patch(
            "src.agentic.tools.get_weather_forecast.tool.WeatherForecastTool.__call__",
            new=_FakeWeatherTool.__call__,
        )
        weather.start()
        self.addCleanup(weather.stop)
        self.log: list[str] = []
        self.state = _two_day_state(completed_slot_ids=[])
        self.original = copy.deepcopy(self.state)
        self.row = SimpleNamespace(
            trip_id=uuid4(),
            version=5,
            destination_id="da-lat",
            status="planned",
            state_json=self.state,
        )
        self.service = TripService(FakeSession(self.log))
        self.service.get_trip = AsyncMock(return_value=self.row)
        self.service.update_trip_state = AsyncMock(return_value=SimpleNamespace(version=6))

    def test_add_and_remove_slot_dto_validation(self) -> None:
        add = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        self.assertIsNone(add.slot_id)
        rem = trip_dto.RemoveSlotItineraryRequest(
            kind="remove_slot",
            expected_version=5,
            slot_id="d1-s1",
        )
        self.assertEqual(rem.slot_id, "d1-s1")
        adapter = TypeAdapter(trip_dto.PatchItineraryRequest)
        parsed = adapter.validate_python(
            {
                "kind": "add_slot",
                "expected_version": 5,
                "day_number": 1,
                "poi_id": "da-lat:poi:001",
                "start_time": "11:00:00",
                "end_time": "12:30:00",
            }
        )
        self.assertEqual(parsed.kind, "add_slot")

        for bad in (
            {
                "kind": "add_slot",
                "expected_version": 5,
                "day_number": 6,
                "poi_id": "da-lat:poi:001",
                "start_time": "11:00:00",
                "end_time": "12:30:00",
            },
            {
                "kind": "add_slot",
                "expected_version": 5,
                "day_number": 1,
                "poi_id": "da-lat:poi:001",
                "start_time": "11:00:00",
                "end_time": "12:30:00",
                "user_id": "foreign",
            },
            {
                "kind": "remove_slot",
                "expected_version": 5,
                "slot_id": "d1-s1",
                "destination_id": "da-lat",
            },
        ):
            with self.assertRaises(ValidationError):
                adapter.validate_python(bad)

    async def test_patch_add_slot_validates_recomputes_cost_and_persists(self) -> None:
        body = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
            note="Waterfalls",
        )
        with patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
            AsyncMock(
                return_value=TravelTimeOutput(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:003",
                    to_poi_id="da-lat:poi:001",
                    mode="driving",
                    minutes=15,
                    distance_meters=3200.0,
                    source="openrouteservice",
                    source_url=None,
                    calculated_at=datetime.now(UTC),
                )
            ),
        ):
            response = await self.service.patch_itinerary("user-a", self.row.trip_id, body)
        self.assertTrue(response.applied)
        self.assertEqual(response.version, 6)
        day1_slots = response.candidate.days[0].slots
        self.assertEqual(len(day1_slots), 2)
        added = day1_slots[1]
        self.assertEqual(added.poi_id, "da-lat:poi:001")
        # 2 adults * 80_000 = 160_000
        self.assertEqual(added.cost_vnd, 160_000)
        self.assertEqual(added.travel_minutes_from_prev, 15)
        self.assertEqual(self.state, self.original)
        self.service.update_trip_state.assert_awaited_once()

    async def test_patch_add_slot_invalid_time_does_not_persist(self) -> None:
        body = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(9, 30),
            end_time=time(11, 0),
        )
        with patch(
            "src.agentic.tools.get_travel_time.tool.TravelTimeTool.__call__",
            AsyncMock(
                return_value=TravelTimeOutput(
                    destination_id="da-lat",
                    from_poi_id="da-lat:poi:003",
                    to_poi_id="da-lat:poi:001",
                    mode="driving",
                    minutes=15,
                    distance_meters=3200.0,
                    source="openrouteservice",
                    source_url=None,
                    calculated_at=datetime.now(UTC),
                )
            ),
        ):
            response = await self.service.patch_itinerary("user-a", self.row.trip_id, body)
        self.assertFalse(response.applied)
        self.assertEqual(response.version, 5)
        self.assertEqual(response.validation.status, "invalid")
        self.service.update_trip_state.assert_not_called()

    async def test_patch_add_slot_rejects_foreign_poi_and_stale_version(self) -> None:
        foreign = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=5,
            day_number=1,
            poi_id="nha-trang:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        with self.assertRaises(HTTPException) as caught:
            await self.service.patch_itinerary("user-a", self.row.trip_id, foreign)
        self.assertEqual(caught.exception.status_code, 404)

        stale = trip_dto.AddSlotItineraryRequest(
            kind="add_slot",
            expected_version=4,
            day_number=1,
            poi_id="da-lat:poi:001",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        with self.assertRaises(HTTPException) as stale_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, stale)
        self.assertEqual(stale_err.exception.status_code, 409)
        self.service.update_trip_state.assert_not_called()

    async def test_patch_remove_slot_removes_uncompleted_and_rejects_completed_or_missing(
        self,
    ) -> None:
        remove_ok = trip_dto.RemoveSlotItineraryRequest(
            kind="remove_slot",
            expected_version=5,
            slot_id="d2-s1",
        )
        response = await self.service.patch_itinerary("user-a", self.row.trip_id, remove_ok)
        self.assertTrue(response.applied)
        self.assertEqual(response.version, 6)
        self.assertEqual(response.candidate.days[1].slots, ())

        self.service.update_trip_state.reset_mock()
        self.state["completed_slot_ids"] = ["d1-s1"]
        remove_locked = trip_dto.RemoveSlotItineraryRequest(
            kind="remove_slot",
            expected_version=5,
            slot_id="d1-s1",
        )
        with self.assertRaises(HTTPException) as locked_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, remove_locked)
        self.assertEqual(locked_err.exception.status_code, 409)

        remove_missing = trip_dto.RemoveSlotItineraryRequest(
            kind="remove_slot",
            expected_version=5,
            slot_id="non-existent-slot",
        )
        with self.assertRaises(HTTPException) as missing_err:
            await self.service.patch_itinerary("user-a", self.row.trip_id, remove_missing)
        self.assertEqual(missing_err.exception.status_code, 404)
        self.service.update_trip_state.assert_not_called()


class CompletedSlotsLockingTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        database = patch.dict(app.dependency_overrides, {get_db: lambda: AsyncMock()})
        database.start()
        self.addCleanup(database.stop)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.trip_id = uuid4()

    def test_completed_slots_endpoint_auth_and_dto_validation(self) -> None:
        unauth = self.client.post(
            f"/api/trips/{self.trip_id}/completed-slots",
            json={"expected_version": 5, "slot_id": "d1-s1", "completed": True},
        )
        self.assertEqual(unauth.status_code, 401)
        self.assertEqual(set(unauth.json()), {"path", "timestamp", "detail"})

        for extra in ({"user_id": "foreign"}, {"destination_id": "nha-trang"}):
            bad = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 5, "slot_id": "d1-s1", "completed": True, **extra},
            )
            self.assertEqual(bad.status_code, 422)

    def test_completed_slots_endpoint_locks_unlocks_and_blocks_subsequent_edits(self) -> None:
        state = _two_day_state(completed_slot_ids=[])
        row = SimpleNamespace(
            trip_id=self.trip_id,
            version=5,
            destination_id="da-lat",
            status="planned",
            state_json=state,
        )

        async def fake_update(user_id: str, trip_id: UUID, **kwargs: Any) -> Any:
            if kwargs["expected_version"] != row.version:
                raise HTTPException(409, "Trip version conflict")
            row.version += 1
            row.state_json = kwargs["state_json"]
            return SimpleNamespace(version=row.version)

        fake_session = FakeSession([])
        app.dependency_overrides[get_db] = lambda: fake_session
        self.addCleanup(app.dependency_overrides.pop, get_db, None)

        with (
            patch.object(TripService, "get_trip", AsyncMock(return_value=row)),
            patch.object(TripService, "update_trip_state", side_effect=fake_update),
        ):
            locked = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 5, "slot_id": "d1-s1", "completed": True},
            )
            self.assertEqual(locked.status_code, 200)
            parsed = trip_dto.CompletedSlotsResponse.model_validate(locked.json())
            self.assertEqual(parsed.version, 6)
            self.assertEqual(parsed.completed_slot_ids, ["d1-s1"])

            # Direct PATCH note & remove_slot on locked slot must fail with 409 Conflict
            for patch_body in (
                {"kind": "note", "expected_version": 6, "slot_id": "d1-s1", "note": "Updated"},
                {"kind": "remove_slot", "expected_version": 6, "slot_id": "d1-s1"},
            ):
                blocked = self.client.patch(
                    f"/api/trips/{self.trip_id}/itinerary",
                    headers=bearer_headers("user-a"),
                    json=patch_body,
                )
                self.assertEqual(blocked.status_code, 409)
                self.assertEqual(set(blocked.json()), {"path", "timestamp", "detail"})

            # Stale version returns 409
            stale = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 5, "slot_id": "d2-s1", "completed": True},
            )
            self.assertEqual(stale.status_code, 409)

            # Missing slot returns 404
            missing = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 6, "slot_id": "missing-slot", "completed": True},
            )
            self.assertEqual(missing.status_code, 404)

            # Unlock removes d1-s1 from completed_slot_ids
            unlocked = self.client.post(
                f"/api/trips/{self.trip_id}/completed-slots",
                headers=bearer_headers("user-a"),
                json={"expected_version": 6, "slot_id": "d1-s1", "completed": False},
            )
            self.assertEqual(unlocked.status_code, 200)
            self.assertEqual(unlocked.json()["version"], 7)
            self.assertEqual(unlocked.json()["completed_slot_ids"], [])


class ScopedReplanTests(unittest.IsolatedAsyncioTestCase):
    def test_replan_request_accepts_scoped_fields_and_rejects_invalid_bounds(self) -> None:
        req = trip_dto.ReplanItineraryRequest.model_validate(
            {
                "expected_version": 5,
                "preferences": ["indoor"],
                "target_days": [2],
                "must_include_poi_ids": ["da-lat:poi:002"],
                "must_exclude_poi_ids": ["da-lat:poi:005"],
            }
        )
        self.assertEqual(req.target_days, (2,))
        self.assertEqual(req.must_include_poi_ids, ("da-lat:poi:002",))
        self.assertEqual(req.must_exclude_poi_ids, ("da-lat:poi:005",))

        for bad in (
            {"expected_version": 5, "preferences": ["indoor"], "target_days": [0]},
            {"expected_version": 5, "preferences": ["indoor"], "target_days": [6]},
            {
                "expected_version": 5,
                "preferences": ["indoor"],
                "must_include_poi_ids": ["da-lat:poi:002"],
                "must_exclude_poi_ids": ["da-lat:poi:002"],
            },
        ):
            with self.assertRaises(ValidationError):
                trip_dto.ReplanItineraryRequest.model_validate(bad)

    async def test_replan_rejects_cross_destination_must_include_or_exclude_before_model(
        self,
    ) -> None:
        for field in ("must_include_poi_ids", "must_exclude_poi_ids"):
            log: list[str] = []
            trips = FakeTripService(log, _two_day_state())
            service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]
            body = trip_dto.ReplanItineraryRequest.model_validate(
                {
                    "expected_version": 5,
                    "preferences": ["indoor"],
                    field: ["nha-trang:poi:001"],
                }
            )
            with (
                patch(f"{PLANNING}.create_agent_runtime") as runtime,
                self.assertRaises(HTTPException) as caught,
            ):
                await service.replan_itinerary("user-a", trips.row.trip_id, body)
            self.assertEqual(caught.exception.status_code, 422)
            runtime.assert_not_called()
            self.assertEqual(trips.update_calls, [])

    async def test_scoped_replan_preserves_untouched_days_and_completed_slots_and_saves_draft(
        self,
    ) -> None:
        log: list[str] = []
        state = _two_day_state(completed_slot_ids=["d1-s1"])
        trips = FakeTripService(log, state)
        service = TripPlanningService(FakeSession(log), trips)  # type: ignore[arg-type]

        model_draft = PlannerDraft(
            days=[
                PlannerDraftDay(
                    day_number=1,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:001",
                            start_time=time(9, 0),
                            end_time=time(10, 30),
                        )
                    ],
                ),
                PlannerDraftDay(
                    day_number=2,
                    stops=[
                        PlannerDraftStop(
                            poi_id="da-lat:poi:002",
                            start_time=time(9, 0),
                            end_time=time(10, 30),
                        )
                    ],
                ),
            ]
        )

        context = _context(trip_id=trips.row.trip_id)
        fake_model = _FakeModel([model_draft])

        async def sink(_event: TraceEvent) -> None:
            return None

        runtime = AgentRuntime(
            context=context,
            model=fake_model,  # type: ignore[arg-type]
            trace=TraceRecorder(context, sink),
            model_provider="fake",
            model_name="fake-planner",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            _FakeWeatherTool(),
            travel=_FakeTravelTool(),  # type: ignore[arg-type]
        )
        planner = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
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
            patch(f"{PLANNING}.create_agent_runtime", return_value=runtime),
            patch(f"{PLANNING}.create_planner_agent", return_value=planner),
            patch(f"{PLANNING}.create_planning_review_agent", return_value=review),
            patch(f"{PLANNING}.DatabaseTraceSink", return_value=AsyncMock()),
        ):
            response = await service.replan_itinerary(
                "user-a",
                trips.row.trip_id,
                trip_dto.ReplanItineraryRequest(
                    expected_version=5,
                    preferences=("indoor",),
                    target_days=(2,),
                    must_include_poi_ids=("da-lat:poi:002",),
                    must_exclude_poi_ids=("da-lat:poi:005",),
                ),
            )

        self.assertEqual(response.status, "draft")
        self.assertEqual(response.version, 6)
        self.assertEqual(trips.update_calls[0]["state_json"]["itinerary_confirmation"], "draft")
        # Day 1 (not in target_days) and its completed slot d1-s1 must remain unchanged
        day1_slots = response.itinerary.days[0].slots
        self.assertEqual(len(day1_slots), 1)
        self.assertEqual(day1_slots[0].slot_id, "d1-s1")
        self.assertEqual(day1_slots[0].poi_id, "da-lat:poi:003")
        # Day 2 (in target_days) was replanned with must_include_poi_ids and without must_exclude_poi_ids
        day2_pois = [slot.poi_id for slot in response.itinerary.days[1].slots]
        self.assertIn("da-lat:poi:002", day2_pois)
        self.assertNotIn("da-lat:poi:005", day2_pois)


class AccommodationAwarePlanningTests(unittest.IsolatedAsyncioTestCase):
    async def test_gather_facts_always_includes_accommodation_and_restaurant_for_narrow_interests(
        self,
    ) -> None:
        sample_stop_by_dest = {
            "da-lat": "da-lat:poi:001",
            "nha-trang": "nha-trang:poi:001",
        }
        for destination_id, stop_poi in sample_stop_by_dest.items():
            with self.subTest(destination_id=destination_id):
                draft = PlannerDraft(
                    days=[
                        PlannerDraftDay(
                            day_number=1,
                            stops=[
                                PlannerDraftStop(
                                    poi_id=stop_poi,
                                    start_time=time(9, 0),
                                    end_time=time(10, 30),
                                )
                            ],
                        )
                    ]
                )
                context = AuthenticatedRunContext(
                    user_id="user-a",
                    trip_id=uuid4(),
                    destination_id=destination_id,
                )
                model = _FakeModel([draft])

                async def sink(_event: TraceEvent) -> None:
                    return None

                runtime = AgentRuntime(
                    context=context,
                    model=model,  # type: ignore[arg-type]
                    trace=TraceRecorder(context, sink),
                    model_provider="fake",
                    model_name="fake-planner",
                )
                destinations = DestinationRegistry()
                tools = AgentToolRegistry(
                    destinations,
                    PoiSearchTool(destinations),
                    _FakeWeatherTool(),
                    travel=_FakeTravelTool(),  # type: ignore[arg-type]
                )
                agent = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
                profile = TripProfile(
                    destination_id=destination_id,
                    start_date=date(2026, 12, 20),
                    end_date=date(2026, 12, 20),
                    travelers=Travelers(adults=2),
                    budget_vnd=BudgetVnd(total=5_000_000),
                    interests=["nature"],
                    pace="relaxed",
                    transport="motorbike",
                    missing_info=[],
                    route="plan",
                )
                result = await agent.plan(profile, trip_id=context.trip_id or uuid4())
                self.assertIsNotNone(result.facts)
                categories = {poi.category for poi in result.facts.candidates}
                self.assertIn("accommodation", categories)
                self.assertIn("restaurant", categories)
                accommodation_ids = {
                    poi.poi_id for poi in result.facts.candidates if poi.category == "accommodation"
                }
                self.assertEqual(
                    accommodation_ids,
                    {f"{destination_id}:poi:{i:03d}" for i in range(26, 41)},
                )
                self.assertTrue(
                    all(poi.destination_id == destination_id for poi in result.facts.candidates)
                )

                system_prompt = str(model.inputs[0][0].content).lower()
                self.assertTrue(
                    "accommodation" in system_prompt
                    and "check-in" in system_prompt
                    or "lưu trú" in system_prompt,
                    "Expected planner SYSTEM_PROMPT to include accommodation & check-in guidance",
                )
                self.assertTrue(
                    "check-out" in system_prompt or "trả phòng" in system_prompt,
                    "Expected planner SYSTEM_PROMPT to include final-day check-out guidance",
                )

    def test_declarative_skills_document_accommodation_checkin_and_checkout_logistics(self) -> None:
        contracts = {contract.name: contract for contract in SkillRegistry().check_all()}
        self.assertIn("itinerary-planning", contracts)
        self.assertIn("itinerary-adjustment", contracts)

        planning_doc = (
            (DEFAULT_SKILLS_ROOT / "itinerary-planning" / "SKILL.md")
            .read_text(encoding="utf-8")
            .lower()
        )
        adjustment_doc = (
            (DEFAULT_SKILLS_ROOT / "itinerary-adjustment" / "SKILL.md")
            .read_text(encoding="utf-8")
            .lower()
        )

        self.assertIn("accommodation", planning_doc)
        self.assertIn("check-in", planning_doc)
        self.assertIn("check-out", planning_doc)
        self.assertIn("accommodation", adjustment_doc)


if __name__ == "__main__":
    unittest.main()
