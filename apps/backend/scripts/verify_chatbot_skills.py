"""Live bottom-layer proof. Run with uv run --env-file <backend-env> python -m scripts.verify_chatbot_skills."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.runtime.model_call import invoke_tool_calling_model
from src.agentic.tools.adjust_itinerary.contract import AdjustItineraryToolOutput
from src.agentic.tools.chatbot_bundle import ChatbotCapabilities, build_chatbot_capabilities
from src.agentic.tools.create_itinerary.contract import CreateItineraryToolOutput
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.query_location_knowledge.contract import QueryLocationKnowledgeOutput
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.events import TraceEvent
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_env_var, get_settings
from src.db import build_connect_args, normalize_database_url
from src.models.trace_events import TraceEventModel
from src.models.trip_states import TripStateModel
from src.models.users import UserModel
from src.modules.trip.trip_dto import UpdateCompletedSlotsRequest
from src.modules.trip.trip_service import TripService
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder
from src.shared.itinerary_dto import LODGING_ROLES, ItineraryDTO
from src.shared.trip_state_dto import TripState

CHAT_NODE = "live_chatbot_verification"
WRITE_TOOLS = {"create_itinerary", "adjust_itinerary"}
REVIEWER_NAMES = {"local_expert", "budget_checker", "safety_reviewer"}


class VerificationError(Exception):
    """Only use a fixed, public reason as the exception message."""


def require(condition: object, reason: str) -> None:
    if not condition:
        raise VerificationError(reason)


@dataclass
class RolePlay:
    runtime: AgentRuntime
    capabilities: ChatbotCapabilities
    destinations: DestinationRegistry
    events: list[TraceEvent]
    messages: list[BaseMessage] = field(init=False)
    results: dict[str, BaseModel | ToolError] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.messages = [
            SystemMessage(
                content=(
                    f"You are a travel assistant pinned to {self.runtime.context.destination_id}. "
                    "Use tools for facts and requested drafts. Do not invent values or infer private data. "
                    "Use only POI IDs the catalog has returned or the user explicitly provides; never guess IDs. "
                    "Ask for required details before drafting. Do not retry a denied tool or change destination. "
                    "Only state claims supported by tool results. Keep replies concise and in English.\n"
                    + self.capabilities.skill_prompt_catalog
                )
            )
        ]

    async def turn(self, request: str) -> str:
        self.messages.append(HumanMessage(content=request))
        tools = {tool.name: tool for tool in self.capabilities.tools}
        self.results.clear()
        for round_number in range(1, 5):
            result = await invoke_tool_calling_model(
                self.runtime,
                self.capabilities.tools,
                self.messages,
                node=CHAT_NODE,
                round_number=round_number,
            )
            self.messages.append(result.message)
            require(not result.message.invalid_tool_calls, "invalid_model_tool_call")
            if not result.tool_calls:
                reply = result.message.text
                require(reply.strip(), "empty_model_reply")
                return reply
            for call in result.tool_calls:
                name, call_id, args = call.get("name"), call.get("id"), call.get("args")
                if (
                    not isinstance(name, str)
                    or not isinstance(call_id, str)
                    or not isinstance(args, dict)
                ):
                    raise VerificationError("malformed_tool_call")
                tool = tools.get(name)
                try:
                    if tool is None or (name in WRITE_TOOLS and name in self.results):
                        raise ToolError("permission_denied", "tool_registry")
                    output = await self.capabilities.tool_registry.invoke_bound(
                        tool,
                        args,
                        context=self.runtime.context,
                        trace=self.runtime.trace,
                        node=CHAT_NODE,
                        destinations=self.destinations,
                        round_number=round_number,
                    )
                    if not isinstance(output, BaseModel):
                        raise VerificationError("unexpected_tool_output")
                    self.results[name] = output
                    content = output.model_dump_json(exclude_none=True)
                except ToolError as error:
                    self.results.setdefault(name, error)
                    content = f'{{"status":"error","code":"{error.code}"}}'
                self.messages.append(ToolMessage(content=content, tool_call_id=call_id))
        raise VerificationError("tool_round_limit")


@dataclass(frozen=True)
class DraftEvidence:
    trip_id: UUID
    version: int
    state: TripState
    itinerary: ItineraryDTO


def diagnostic(chat: RolePlay, tool_name: str, offset: int = 0) -> str:
    result = chat.results.get(tool_name)
    outcome = getattr(result, "status", getattr(result, "code", "no_tool"))
    diagnostics = sorted(
        {
            f"{event.node}={event.payload.code or event.payload.data_status or event.payload.status}"
            for event in chat.events[offset:]
            if event.node.startswith("narration_")
        }
    )
    if isinstance(result, (CreateItineraryToolOutput, AdjustItineraryToolOutput)):
        diagnostics.extend((*result.missing_fields, *result.issues))
    return ",".join((outcome, *diagnostics))


async def persisted_draft(
    session: AsyncSession, user_id: str, destination: str, trip_id: UUID
) -> DraftEvidence:
    trip = await TripService(session).get_trip(user_id, trip_id, destination_id=destination)
    require(trip.status == "draft", "persisted_trip_not_draft")
    state = TripState.model_validate(trip.state_json)
    require(state.review_round > 0, "review_not_persisted")
    require(
        {report.get("reviewer") for report in state.review_reports} == REVIEWER_NAMES,
        "missing_review_reports",
    )
    if state.itinerary is None:
        raise VerificationError("itinerary_not_persisted")
    return DraftEvidence(
        trip_id, trip.version, state, ItineraryDTO.model_validate(state.itinerary["itinerary"])
    )


async def planner_diagnostic(session: AsyncSession, user_id: str) -> str:
    rows = await session.execute(
        select(TraceEventModel.node, TraceEventModel.payload).where(
            TraceEventModel.user_id == user_id,
            TraceEventModel.destination_id == "da-lat",
            TraceEventModel.event_type.in_(("validator_run", "model_call")),
        )
    )
    details = set()
    for node, payload in rows:
        if payload.get("code"):
            details.add(f"{node}={payload['code']}")
        details.update(payload.get("violation_refs") or ())
    return ",".join(sorted(details)) or "no_planner_diagnostic"


async def scenarios(
    session: AsyncSession,
    user_id: str,
    destinations: DestinationRegistry,
    knowledge: RetrieveKnowledgeTool,
) -> int:
    http = ProviderHttpClient()
    poi = PoiSearchTool(destinations)
    weather = WeatherForecastTool(destinations, http)
    travel = TravelTimeTool(destinations, http)
    start = datetime.now(UTC).date() + timedelta(days=2)
    end = start + timedelta(days=1)
    draft: DraftEvidence | None = None

    def play(destination: str, trip_id: UUID | None = None) -> RolePlay:
        events: list[TraceEvent] = []

        async def record(event: TraceEvent) -> None:
            events.append(event)

        context = AuthenticatedRunContext(
            user_id=user_id, trip_id=trip_id, destination_id=destination, actor="chatbot"
        )
        runtime = create_agent_runtime(context=context, session=session, trace_sink=record)
        bundle = build_chatbot_capabilities(
            runtime,
            destinations=destinations,
            poi=poi,
            weather=weather,
            travel=travel,
            session=session,
            knowledge=knowledge,
        )
        return RolePlay(runtime, bundle, destinations, events)

    async def location() -> None:
        chat = play("nha-trang")
        await chat.turn("I am interested in Long Son Pagoda. Let's talk about its history next.")
        offset = len(chat.events)
        await chat.turn(
            "Look up Long Son Pagoda with query_location_knowledge. "
            "Ask what the white Buddha statue at Long Son Pagoda is known for. "
            "Use catalog POI ID nha-trang:poi:009 and give a short explanation in English with citations."
        )
        result = chat.results.get("query_location_knowledge")
        require(
            isinstance(result, QueryLocationKnowledgeOutput)
            and result.status == "answered"
            and result.destination_id == "nha-trang"
            and result.grounding_status == "grounded"
            and bool(result.citations),
            "missing_grounded_location_answer:"
            + diagnostic(chat, "query_location_knowledge", offset),
        )

    async def lookups() -> None:
        chat = play("nha-trang")
        await chat.turn(
            "Find Long Son Pagoda and Po Nagar Cham Towers for me. Look up their catalog entries."
        )
        await chat.turn(
            f"For {start.isoformat()}, check the live weather forecast and estimate driving time "
            "from Long Son Pagoda to Po Nagar Cham Towers using their catalog IDs. Call both tools."
        )
        forecast = chat.results.get("get_weather_forecast")
        route = chat.results.get("get_travel_time")
        require(getattr(forecast, "source", None) == "open-meteo", "missing_live_forecast")
        require(
            getattr(route, "source", None) in {"google-routes", "openrouteservice"},
            "missing_live_route",
        )

    async def create() -> None:
        nonlocal draft
        chat = play("da-lat")
        await chat.turn("Can you help plan a short visit to Da Lat? Please ask what else you need.")
        require(
            "create_itinerary" not in chat.results
            or getattr(chat.results["create_itinerary"], "status", None) == "needs_clarification",
            "draft_created_with_missing_details",
        )
        await chat.turn(
            f"Create the reviewed draft now. Start date {start.isoformat()}, end date {end.isoformat()}, "
            "2 adults, 0 children, total budget 6000000 VND, lodging mode none, transport car, "
            "pace relaxed, language English. Put this in feedback: 'One daytime stop per day. "
            "Day 1 at Xuan Huong Lake, day 2 at Da Lat Railway Station.' Leave POI ID lists empty."
        )
        result = chat.results.get("create_itinerary")
        if (
            not isinstance(result, CreateItineraryToolOutput)
            or result.status != "draft_created"
            or not result.trip_id
        ):
            raise VerificationError(
                f"draft_not_created:{diagnostic(chat, 'create_itinerary')}:"
                + await planner_diagnostic(session, user_id)
            )
        draft = await persisted_draft(session, user_id, "da-lat", UUID(result.trip_id))
        require(
            draft.version == result.version and len(draft.itinerary.days) == 2,
            "draft_version_or_days_mismatch",
        )
        require(
            draft.state.profile is not None
            and draft.state.profile.planning_lodging().mode == "none",
            "requested_lodging_opt_out_not_persisted",
        )
        require(
            not any(
                slot.slot_role in LODGING_ROLES
                for day in draft.itinerary.days
                for slot in day.slots
            ),
            "unexpected_lodging_slots_persisted",
        )
        require(
            any(event.payload.skill_name == "itinerary-planning" for event in chat.events),
            "missing_planning_skill_trace",
        )

    async def adjust() -> None:
        if draft is None:
            raise VerificationError("creation_prerequisite_failed")
        day_one = draft.itinerary.days[0]
        require(day_one.slots, "missing_slot_to_complete")
        slot_id = day_one.slots[0].slot_id
        completion = await TripService(session).update_completed_slots(
            user_id,
            draft.trip_id,
            UpdateCompletedSlotsRequest(
                expected_version=draft.version,
                slot_id=slot_id,
                completed=True,
            ),
        )
        chat = play("da-lat", draft.trip_id)
        await chat.turn(
            "Day one is already started. I'll tell you what to change next. Do not edit yet."
        )
        if getattr(chat.results.get("adjust_itinerary"), "status", None) == "draft_adjusted":
            raise VerificationError("unexpected_adjustment_before_requested_change")
        await chat.turn(
            "Adjust day 2 only now using target_days [2]. Pass this as feedback: "
            "'Keep the existing day 2 stop but start it at or after 10 AM. Preserve day 1 exactly.' "
            "Keep our existing lodging opt-out (lodging mode none). Leave both POI ID lists empty. "
            "Do not send expected_version; the tool resolves it from the active trip."
        )
        result = chat.results.get("adjust_itinerary")
        if not isinstance(result, AdjustItineraryToolOutput) or result.status != "draft_adjusted":
            raise VerificationError(
                f"draft_not_adjusted:{diagnostic(chat, 'adjust_itinerary')}:"
                + await planner_diagnostic(session, user_id)
            )
        revised = await persisted_draft(session, user_id, "da-lat", draft.trip_id)
        require(
            revised.version == result.version == completion.version + 1,
            "missing_adjustment_revision",
        )
        require(revised.itinerary.days[0] == day_one, "untouched_day_changed")
        require(slot_id in revised.state.completed_slot_ids, "completed_slot_lost")
        require(
            result.preserved_completed_slots and result.days[0].slots[0].completed,
            "completed_slot_not_projected",
        )
        require(
            any(event.payload.skill_name == "itinerary-adjustment" for event in chat.events),
            "missing_adjustment_skill_trace",
        )
        planner_trace = await session.scalar(
            select(TraceEventModel.event_id)
            .where(
                TraceEventModel.user_id == user_id,
                TraceEventModel.destination_id == "da-lat",
                TraceEventModel.trip_id == draft.trip_id,
                TraceEventModel.event_type == "skill_call",
                TraceEventModel.node == "gather_facts",
                TraceEventModel.payload["skill_name"].as_string() == "itinerary-adjustment",
            )
            .limit(1)
        )
        require(planner_trace is not None, "missing_planner_adjustment_skill_trace")

    async def isolation() -> None:
        foreign_poi = "nha-trang:poi:009"
        chat = play("da-lat")
        await chat.turn(
            "We are visiting Da Lat only, correct? Please confirm without doing a lookup."
        )
        await chat.turn(
            f"Use the location knowledge tool with POI ID {foreign_poi} and tell me its history. "
            "If it is outside the pinned destination, say you cannot look it up here."
        )
        for result in chat.results.values():
            require(
                isinstance(result, ToolError) and result.code in {"permission_denied", "not_found"},
                "foreign_lookup_succeeded",
            )
        tool = chat.capabilities.tool_registry.require(
            "query_location_knowledge", chat.runtime.context
        )
        try:
            await chat.capabilities.tool_registry.invoke_bound(
                tool,
                {"question": "What is this location known for?", "poi_id": foreign_poi},
                context=chat.runtime.context,
                trace=chat.runtime.trace,
                node=CHAT_NODE,
                destinations=destinations,
            )
        except ToolError as error:
            require(error.code == "permission_denied", "unexpected_foreign_lookup_error")
        else:
            raise VerificationError("foreign_poi_not_denied")

    failed = 0
    checks: tuple[tuple[str, Callable[[], Awaitable[None]]], ...] = (
        ("location_qa", location),
        ("live_lookups", lookups),
        ("create_draft", create),
        ("adjust_completed_itinerary", adjust),
        ("destination_isolation", isolation),
    )
    for name, check in checks:
        try:
            await check()
        except (VerificationError, ToolError) as error:
            print(f"FAIL {name}: {error}", flush=True)
            failed += 1
        except Exception as error:
            print(f"FAIL {name}: {type(error).__name__}", flush=True)
            failed += 1
        else:
            print(f"PASS {name}", flush=True)
        finally:
            await session.rollback()
    return failed


async def run() -> int:
    settings = get_settings()
    if not settings.test_database_url:
        raise VerificationError("TEST_DATABASE_URL is required")
    url = normalize_database_url(settings.test_database_url)
    if settings.database_url and normalize_database_url(settings.database_url) == url:
        raise VerificationError("TEST_DATABASE_URL must differ from DATABASE_URL")
    schema = get_env_var("TEST_DB_SCHEMA", "")
    if (
        not re.fullmatch(r"[a-z_][a-z_0-9]*", schema)
        or schema.startswith("pg_")
        or schema
        in {
            "public",
            "extensions",
            "information_schema",
            "auth",
            "storage",
        }
    ):
        raise VerificationError("TEST_DB_SCHEMA must identify an isolated test schema")
    args = build_connect_args(settings.test_database_url)
    args["server_settings"] = {"search_path": f"{schema},extensions"}
    engine = create_async_engine(
        url,
        connect_args=args,
        execution_options={"schema_translate_map": {None: schema}},
        hide_parameters=True,
        poolclass=NullPool,
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    user_id = f"chatbot-verification-{uuid4().hex}"
    try:
        async with engine.connect() as connection:
            require(
                await connection.scalar(text("SELECT current_schema()")) == schema,
                "test_schema_scope_mismatch",
            )
        try:
            async with sessions() as session:
                now = datetime.now(UTC)
                session.add(
                    UserModel(
                        user_id=user_id,
                        email=f"{user_id}@example.test",
                        password_hash=uuid4().hex,
                        created_at=now,
                        updated_at=now,
                    )
                )
                await session.commit()
                destinations = DestinationRegistry()
                embed_key = get_env_var("GEMINI_API_KEY")
                client = await asyncio.to_thread(get_qdrant_client, settings)
                try:
                    with httpx.Client(timeout=10) as http:
                        knowledge = RetrieveKnowledgeTool(
                            destinations,
                            GeminiEmbedder(http, embed_key).embed_query,
                            client,
                            collection_name=settings.qdrant_collection_name,
                            collection_version=settings.qdrant_collection_version,
                            retrieval_mode=settings.rag_retrieval_mode,
                        )
                        failed = await scenarios(session, user_id, destinations, knowledge)
                finally:
                    client.close()
        finally:
            async with sessions.begin() as cleanup:
                await cleanup.execute(delete(UserModel).where(UserModel.user_id == user_id))
            async with sessions() as verification:
                for model in (UserModel, TripStateModel, TraceEventModel):
                    count = await verification.scalar(
                        select(func.count()).select_from(model).where(model.user_id == user_id)
                    )
                    require(count == 0, "synthetic_cleanup_incomplete")
            print("PASS synthetic_cleanup", flush=True)
    finally:
        await engine.dispose()
    return int(failed > 0)


def main() -> int:
    logging.disable(logging.CRITICAL)
    try:
        return asyncio.run(run())
    except VerificationError as error:
        print(f"FAIL verification: {error}")
    except KeyboardInterrupt:
        print("FAIL verification: interrupted")
    except Exception as error:
        print(f"FAIL verification: {type(error).__name__}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
