# Tạo LangChain StructuredTool chỉ đọc, tự inject destination từ authenticated context.
from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from langchain_core.tools import StructuredTool
from pydantic import ValidationError

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.tools.get_travel_time.contract import (
    TravelTimeArguments,
    TravelTimeOutput,
    TravelTimeRequest,
)
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastArguments,
    WeatherForecastOutput,
    WeatherForecastRequest,
)
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.search_poi.contract import (
    SearchPoiArguments,
    SearchPoiOutput,
    SearchPoiRequest,
)
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry

if TYPE_CHECKING:
    from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool

READ_ACTORS = frozenset({"planner", "local_reviewer", "budget_reviewer", "safety_reviewer"})


class AgentToolRegistry:
    def __init__(
        self,
        destinations: DestinationRegistry,
        poi: PoiSearchTool,
        weather: WeatherForecastTool,
        knowledge: RetrieveKnowledgeTool | None = None,
        travel: TravelTimeTool | None = None,
    ) -> None:
        self._destinations = destinations
        self._poi = poi
        self._weather = weather
        self._knowledge = knowledge
        self._travel = travel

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
        )
        travel = self._travel
        if travel is not None:

            async def get_travel_time(
                from_poi_id: str, to_poi_id: str, mode: str
            ) -> TravelTimeOutput:
                arguments = TravelTimeArguments.model_validate(
                    {"from_poi_id": from_poi_id, "to_poi_id": to_poi_id, "mode": mode}
                )
                result = await travel(
                    TravelTimeRequest(destination_id=destination_id, **arguments.model_dump())
                )
                try:
                    validated = TravelTimeOutput.model_validate(result.model_dump())
                except (AttributeError, ValidationError):
                    raise ToolError("invalid_data", "get_travel_time") from None
                if validated.destination_id != destination_id:
                    raise ToolError("invalid_data", "get_travel_time")
                return validated

            tools = (
                *tools,
                StructuredTool.from_function(
                    coroutine=get_travel_time,
                    name="get_travel_time",
                    description="Get route duration and distance between two POIs of the trip destination.",
                    args_schema=TravelTimeArguments,
                    infer_schema=False,
                    metadata={"permission": "read"},
                    tags=["read-only"],
                ),
            )
        if self._knowledge is None:
            return tools
        return (*tools, self._knowledge.bind(destination_id))

    def require(
        self,
        name: str,
        context: AuthenticatedRunContext,
    ) -> StructuredTool:
        for tool in self.for_context(context):
            if tool.name == name:
                return tool
        raise ToolError("permission_denied", "tool_registry")

    def _validate_context(self, context: AuthenticatedRunContext) -> None:
        if context.actor not in READ_ACTORS:
            raise ToolError("permission_denied", "tool_registry")
        if context.destination_id is None:
            raise ToolError("invalid_data", "tool_registry")
        try:
            self._destinations.get(context.destination_id)
        except ValueError:
            raise ToolError("invalid_data", "tool_registry") from None


## Kết quả: chỉ trả tool đọc (search_poi, get_weather_forecast, get_travel_time khi được cấu hình) với schema không lộ server context.
