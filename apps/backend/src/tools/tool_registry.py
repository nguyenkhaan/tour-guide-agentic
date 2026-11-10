from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from src.services.destination_registry import DestinationRegistry
from src.tools.contracts import (
    SearchPoiInput,
    SearchPoiOutput,
    ToolError,
    WeatherInput,
    WeatherOutput,
)
from src.tools.poi_search import PoiSearch
from src.tools.weather_forecast import WeatherForecast

Actor = Literal["planner", "local_reviewer", "budget_reviewer", "safety_reviewer"]
READ_ACTORS = frozenset({"planner", "local_reviewer", "budget_reviewer", "safety_reviewer"})


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    input_type: type[BaseModel]
    output_type: type[BaseModel]
    handler: Callable[[Any], Awaitable[Any]]
    actors: frozenset[str]
    permission: Literal["read"] = "read"

    def schema(self) -> dict:
        return {
            "name": self.name,
            "input_schema": self.input_type.model_json_schema(),
            "output_schema": self.output_type.model_json_schema(),
            "permission": self.permission,
            "actors": sorted(self.actors),
        }


class ToolRegistry:
    def __init__(
        self, destinations: DestinationRegistry, poi: PoiSearch, weather: WeatherForecast
    ) -> None:
        self._destinations = destinations
        self._tools = MappingProxyType(
            {
                "search_poi": ToolDefinition(
                    "search_poi", SearchPoiInput, SearchPoiOutput, poi, READ_ACTORS
                ),
                "get_weather_forecast": ToolDefinition(
                    "get_weather_forecast", WeatherInput, WeatherOutput, weather, READ_ACTORS
                ),
            }
        )

    def schemas(self, actor: Actor) -> list[dict]:
        return [tool.schema() for tool in self._tools.values() if actor in tool.actors]

    async def call(
        self, name: str, arguments: dict, *, actor: Actor, destination_id: str
    ) -> BaseModel:
        tool = self._tools.get(name)
        if tool is None or actor not in tool.actors:
            raise ToolError("permission_denied", "tool_registry")
        try:
            self._destinations.get(destination_id)
            request = tool.input_type.model_validate(arguments)
        except (ValueError, ValidationError):
            raise ToolError("invalid_data", name) from None
        if getattr(request, "destination_id", None) != destination_id:
            raise ToolError("permission_denied", "tool_registry")
        try:
            result = tool.output_type.model_validate((await tool.handler(request)).model_dump())
            if getattr(result, "destination_id", None) != destination_id:
                raise ToolError("invalid_data", name)
            return result
        except ValidationError:
            raise ToolError("invalid_data", name) from None
