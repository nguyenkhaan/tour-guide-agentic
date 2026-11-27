# Bind tools to authenticated context; writes require a server-bound user decision.
from __future__ import annotations

from datetime import UTC, date, datetime
from time import perf_counter
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from langchain_core.tools import StructuredTool
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.check_restricted_area.contract import (
    RestrictedAreaArguments,
    RestrictedAreaOutput,
)
from src.agentic.tools.check_restricted_area.tool import CheckRestrictedAreaTool
from src.agentic.tools.get_opening_hours.contract import OpeningHoursArguments, OpeningHoursOutput
from src.agentic.tools.get_opening_hours.tool import GetOpeningHoursTool
from src.agentic.tools.get_poi.contract import GetPoiArguments
from src.agentic.tools.get_poi.tool import GetPoiTool
from src.agentic.tools.get_travel_time.contract import (
    TravelTimeArguments,
    TravelTimeOutput,
    TravelTimeRequest,
)
from src.agentic.tools.get_travel_time.tool import RoutingUnavailableError, TravelTimeTool
from src.agentic.tools.get_trip_context.contract import (
    GetTripContextArguments,
    TripContextOutput,
)
from src.agentic.tools.get_trip_context.tool import GetTripContextTool
from src.agentic.tools.get_user_preferences.contract import GetUserPreferencesArguments
from src.agentic.tools.get_user_preferences.tool import GetUserPreferencesTool
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastArguments,
    WeatherForecastOutput,
    WeatherForecastRequest,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.memory.contract import (
    MemoryReadArguments,
    MemoryReadOutput,
    MemoryWriteArguments,
    MemoryWriteOutput,
)
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.search_poi.contract import (
    PoiSummary,
    SearchPoiArguments,
    SearchPoiOutput,
    SearchPoiRequest,
)
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.validate_itinerary_candidate.contract import (
    CandidateDayInput,
    CandidateValidationOutput,
    ValidateItineraryCandidateArguments,
)
from src.agentic.tools.validate_itinerary_candidate.tool import ValidateItineraryCandidateTool
from src.agentic.trace.event_recorder import TraceRecorder
from src.modules.memory.memory_service import MemoryService
from src.services.destination_registry import DestinationRegistry

if TYPE_CHECKING:
    from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool

REVIEWER_ACTORS = frozenset({"local_reviewer", "budget_reviewer", "safety_reviewer"})
READ_ACTORS = frozenset({"planner", "trip_companion", *REVIEWER_ACTORS})
REVIEWER_TOOLS = {
    "local_reviewer": frozenset({"search_poi", "get_poi", "get_travel_time", "retrieve_knowledge"}),
    "budget_reviewer": frozenset({"get_poi"}),
    "safety_reviewer": frozenset({"get_poi", "check_restricted_area", "get_weather_forecast"}),
}

# D-27: the trip companion is read-only; no booking, memory, state or validator tools.
COMPANION_TOOLS = frozenset(
    {
        "get_trip_context",
        "get_weather_forecast",
        "get_travel_time",
        "get_poi",
        "get_opening_hours",
        "search_poi",
        "retrieve_knowledge",
    }
)

# Preserve the reviewer permission contract imported by existing callers/tests.
ACTOR_TOOL_ALLOWLIST = REVIEWER_TOOLS
_SCOPED_ACTOR_TOOLS: dict[str, frozenset[str]] = {
    **REVIEWER_TOOLS,
    "trip_companion": COMPANION_TOOLS,
}


class _ZeroArgStrictTool(StructuredTool):
    """StructuredTool enforcing extra='forbid' even when args_schema has zero fields."""

    def _to_args_and_kwargs(
        self, tool_input: str | dict[str, Any], tool_call_id: str | None
    ) -> tuple[tuple[str, ...], dict[str, Any]]:
        if isinstance(tool_input, dict) and tool_input and self.args_schema is not None:
            self._parse_input(tool_input, tool_call_id)
        return super()._to_args_and_kwargs(tool_input, tool_call_id)


class AgentToolRegistry:
    def with_knowledge(self, knowledge: RetrieveKnowledgeTool) -> AgentToolRegistry:
        """Attach request-scoped retrieval without discarding shared public tool caches."""
        return AgentToolRegistry(
            self._destinations,
            self._poi,
            self._weather,
            knowledge=knowledge,
            travel=self._travel,
            session=self._session,
            booking=self._booking,
            memory=self._memory,
        )

    def __init__(
        self,
        destinations: DestinationRegistry,
        poi: PoiSearchTool,
        weather: WeatherForecastTool,
        knowledge: RetrieveKnowledgeTool | None = None,
        travel: TravelTimeTool | None = None,
        session: AsyncSession | None = None,
        booking: BookingToolSet | None = None,
        memory: MemoryToolSet | None = None,
    ) -> None:
        self._destinations = destinations
        self._poi = poi
        self._weather = weather
        self._knowledge = knowledge
        self._get_poi = GetPoiTool(destinations)
        self._opening_hours = GetOpeningHoursTool(destinations)
        self._restricted_area = CheckRestrictedAreaTool(destinations)
        self._travel = travel
        self._session = session
        memory_service = (
            MemoryService(session, destinations=destinations) if session is not None else None
        )
        self._memory = memory or (
            MemoryToolSet(memory_service) if memory_service is not None else None
        )
        self._user_preferences = (
            GetUserPreferencesTool(session, memory=memory_service) if session is not None else None
        )
        self._trip_context = GetTripContextTool(session) if session is not None else None
        self._validate_candidate = (
            ValidateItineraryCandidateTool(
                session,
                destinations,
                weather=weather,
                travel=travel,
            )
            if session is not None
            else None
        )
        self._booking = booking

    def with_booking(self, booking: BookingToolSet) -> AgentToolRegistry:
        return AgentToolRegistry(
            destinations=self._destinations,
            poi=self._poi,
            weather=self._weather,
            knowledge=self._knowledge,
            travel=self._travel,
            session=self._session,
            booking=booking,
            memory=self._memory,
        )

    def with_memory(self, memory: MemoryToolSet) -> AgentToolRegistry:
        """Attach a request-bound capability; cloning cannot broaden its owner/run binding."""
        return AgentToolRegistry(
            self._destinations,
            self._poi,
            self._weather,
            knowledge=self._knowledge,
            travel=self._travel,
            session=self._session,
            booking=self._booking,
            memory=memory,
        )

    def for_context(
        self,
        context: AuthenticatedRunContext,
    ) -> tuple[StructuredTool, ...]:
        self._validate_context(context)
        destination_id = context.destination_id
        if destination_id is None:
            raise ToolError("invalid_data", "tool_registry")

        async def search_poi(
            query: str = "",
            category: str | None = None,
            tags: tuple[str, ...] = (),
            limit: int = 10,
        ) -> SearchPoiOutput:
            result = await self._poi(
                SearchPoiRequest(
                    destination_id=destination_id,
                    query=query,
                    category=category,
                    tags=tags,
                    limit=limit,
                )
            )
            try:
                validated = SearchPoiOutput.model_validate(result.model_dump())
            except (AttributeError, ValidationError):
                raise ToolError("invalid_data", "search_poi") from None
            if validated.destination_id != destination_id:
                raise ToolError("invalid_data", "search_poi")
            return validated

        async def get_weather_forecast(date: date) -> WeatherForecastOutput:
            result = await self._weather(
                WeatherForecastRequest(
                    destination_id=destination_id,
                    date=date,
                )
            )
            try:
                validated = WeatherForecastOutput.model_validate(result.model_dump())
            except (AttributeError, ValidationError):
                raise ToolError("invalid_data", "get_weather_forecast") from None
            if validated.destination_id != destination_id:
                raise ToolError("invalid_data", "get_weather_forecast")
            return validated

        async def get_poi(poi_id: str) -> PoiSummary:
            result = await self._get_poi(destination_id, poi_id)
            if result.destination_id != destination_id or result.poi_id != poi_id:
                raise ToolError("invalid_data", "get_poi")
            return result

        async def get_opening_hours(poi_id: str, date: date) -> OpeningHoursOutput:
            result = await self._opening_hours(destination_id, poi_id, date)
            if result.destination_id != destination_id or result.poi_id != poi_id:
                raise ToolError("invalid_data", "get_opening_hours")
            return result

        async def check_restricted_area(poi_id: str) -> RestrictedAreaOutput:
            result = await self._restricted_area(destination_id, poi_id)
            if result.destination_id != destination_id or result.poi_id != poi_id:
                raise ToolError("invalid_data", "check_restricted_area")
            return result

        async def get_travel_time(
            from_poi_id: str, to_poi_id: str, mode: Literal["walking", "driving"]
        ) -> TravelTimeOutput:
            if self._travel is None:
                raise ToolError("unavailable", "get_travel_time")
            result = await self._travel(
                TravelTimeRequest(
                    destination_id=destination_id,
                    from_poi_id=from_poi_id,
                    to_poi_id=to_poi_id,
                    mode=mode,
                )
            )
            if (
                result.destination_id != destination_id
                or result.from_poi_id != from_poi_id
                or result.to_poi_id != to_poi_id
            ):
                raise ToolError("invalid_data", "get_travel_time")
            return result

        tools: tuple[StructuredTool, ...] = (
            StructuredTool.from_function(
                coroutine=search_poi,
                name="search_poi",
                description=("Search verified public POIs for the authenticated trip destination."),
                args_schema=SearchPoiArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["read-only"],
            ),
            StructuredTool.from_function(
                coroutine=get_weather_forecast,
                name="get_weather_forecast",
                description=("Get a 24-hour forecast for the authenticated trip destination."),
                args_schema=WeatherForecastArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["read-only"],
            ),
            StructuredTool.from_function(
                coroutine=get_poi,
                name="get_poi",
                description="Read one public POI in the authenticated trip destination.",
                args_schema=GetPoiArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["read-only"],
            ),
            StructuredTool.from_function(
                coroutine=get_opening_hours,
                name="get_opening_hours",
                description="Read sourced opening hours; unverified hours remain null.",
                args_schema=OpeningHoursArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["read-only"],
            ),
            StructuredTool.from_function(
                coroutine=check_restricted_area,
                name="check_restricted_area",
                description="Check sourced restrictions for a POI; unknown means safety is unverified.",
                args_schema=RestrictedAreaArguments,
                infer_schema=False,
                metadata={"permission": "read"},
                tags=["read-only"],
            ),
        )
        if self._travel is not None:
            tools = (
                *tools,
                StructuredTool.from_function(
                    coroutine=get_travel_time,
                    name="get_travel_time",
                    description="Get sourced POI-to-POI travel time for the authenticated destination.",
                    args_schema=TravelTimeArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
            )
        if self._session is not None:
            user_preferences_tool = self._user_preferences
            trip_context_tool = self._trip_context
            validate_candidate_tool = self._validate_candidate

            async def get_user_preferences() -> UserPreferenceSnapshot:
                if user_preferences_tool is None:
                    raise ToolError("unavailable", "get_user_preferences")
                return await user_preferences_tool(context)

            async def get_trip_context() -> TripContextOutput:
                if trip_context_tool is None:
                    raise ToolError("unavailable", "get_trip_context")
                return await trip_context_tool(context)

            async def validate_itinerary_candidate(
                days: tuple[CandidateDayInput, ...] | list[CandidateDayInput],
            ) -> CandidateValidationOutput:
                if validate_candidate_tool is None:
                    raise ToolError("unavailable", "validate_itinerary_candidate")
                args = ValidateItineraryCandidateArguments.model_validate({"days": days})
                return await validate_candidate_tool(context, args)

            tools = (
                *tools,
                _ZeroArgStrictTool.from_function(
                    coroutine=get_user_preferences,
                    name="get_user_preferences",
                    description="Read authenticated user preferences and consented active memories.",
                    args_schema=GetUserPreferencesArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
                _ZeroArgStrictTool.from_function(
                    coroutine=get_trip_context,
                    name="get_trip_context",
                    description="Read the authenticated user's active trip profile, itinerary, and completed slots.",
                    args_schema=GetTripContextArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
                StructuredTool.from_function(
                    coroutine=validate_itinerary_candidate,
                    name="validate_itinerary_candidate",
                    description="Validate a candidate itinerary against saved constraints, hours, weather, and completed slots.",
                    args_schema=ValidateItineraryCandidateArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
            )
        memory_tools = self._memory
        if memory_tools is not None and context.actor == "planner":

            async def memory_read() -> MemoryReadOutput:
                return await memory_tools.read(context)

            async def memory_write() -> MemoryWriteOutput:
                return await memory_tools.write(context)

            tools = (
                *tools,
                _ZeroArgStrictTool.from_function(
                    coroutine=memory_read,
                    name="memory_read",
                    description="Read bounded preference defaults for this authenticated destination; private memory stays on the backend.",
                    args_schema=MemoryReadArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
            )
            if memory_tools.has_write_authorization:
                tools = (
                    *tools,
                    _ZeroArgStrictTool.from_function(
                        coroutine=memory_write,
                        name="memory_write",
                        description="Execute only the user's save decision already bound by the backend. No model arguments can authorize a write.",
                        args_schema=MemoryWriteArguments,
                        infer_schema=False,
                        metadata={"permission": "write"},
                        tags=["user-confirmed"],
                    ),
                )
        if self._knowledge is not None:
            tools = (*tools, self._knowledge.bind(destination_id))
        if self._booking is not None and context.actor not in REVIEWER_ACTORS:
            try:
                tools = (*tools, *self._booking.for_context(context))
            except ToolError:
                pass
        allowed = _SCOPED_ACTOR_TOOLS.get(context.actor)
        return tuple(tool for tool in tools if allowed is None or tool.name in allowed)

    def require(
        self,
        name: str,
        context: AuthenticatedRunContext,
    ) -> StructuredTool:
        for tool in self.for_context(context):
            if tool.name == name:
                return tool
        raise ToolError("permission_denied", "tool_registry")

    async def invoke(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        context: AuthenticatedRunContext,
        trace: TraceRecorder,
        node: str,
        parent_event_id: UUID | None = None,
    ) -> Any:
        started = perf_counter()
        try:
            tool = self.require(name, context)
        except ToolError as error:
            await trace.record(
                node=node,
                event_type="guardrail",
                started=started,
                status="error",
                parent_event_id=parent_event_id,
                metadata={
                    "code": error.code,
                    "retryable": error.retryable,
                    "decision": "denied",
                    "rule": "tool_allowlist",
                },
            )
            raise
        try:
            result = await tool.ainvoke(arguments)
        except (ToolError, ValidationError) as caught:
            mapped_error = (
                caught if isinstance(caught, ToolError) else ToolError("invalid_data", name)
            )
            if name == "memory_write" and mapped_error.code in (
                "permission_denied",
                "approval_required",
            ):
                await trace.record(
                    node=node,
                    event_type="guardrail",
                    started=started,
                    status="error",
                    parent_event_id=parent_event_id,
                    metadata={
                        "tool_name": name,
                        "code": mapped_error.code,
                        "decision": "denied",
                        "rule": "memory_write_authorization",
                    },
                )
            await trace.record(
                node=node,
                event_type="tool_call",
                started=started,
                status="error",
                parent_event_id=parent_event_id,
                metadata={
                    "tool_name": name,
                    "code": mapped_error.code,
                    "retryable": mapped_error.retryable,
                    "source": mapped_error.source,
                    "rule": (
                        "routing_no_provider_no_fresh_cache"
                        if isinstance(mapped_error, RoutingUnavailableError)
                        else None
                    ),
                    "data_status": (
                        "anomalous"
                        if name == "get_weather_forecast" and mapped_error.code == "invalid_data"
                        else None
                    ),
                },
            )
            raise mapped_error from None
        fetched_at = (
            getattr(result, "fetched_at", None)
            or getattr(result, "calculated_at", None)
            or getattr(result, "checked_at", None)
            or datetime.now(UTC)
        )
        await trace.record(
            node=node,
            event_type="tool_call",
            started=started,
            status="success",
            parent_event_id=parent_event_id,
            metadata={
                "tool_name": name,
                "source": getattr(
                    result,
                    "source",
                    (
                        "mock_booking"
                        if name
                        in (
                            "search_availability",
                            "hold_booking",
                            "confirm_booking",
                            "cancel_booking",
                        )
                        else "repo"
                    ),
                ),
                "fetched_at": fetched_at,
                "cache_at": getattr(result, "cache_at", None),
                "fallback_used": getattr(result, "fallback_used", False),
                "data_status": getattr(result, "status", "available"),
            },
        )
        return result

    def _validate_context(self, context: AuthenticatedRunContext) -> None:
        if context.actor not in READ_ACTORS:
            raise ToolError("permission_denied", "tool_registry")
        if context.destination_id is None:
            raise ToolError("invalid_data", "tool_registry")
        try:
            self._destinations.get(context.destination_id)
        except ValueError:
            raise ToolError("invalid_data", "tool_registry") from None


## Kết quả: registry cấp các read tools với destination chỉ do server inject.
