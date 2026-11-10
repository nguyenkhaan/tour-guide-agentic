from datetime import date
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.services.skill_registry import SKILL_ALLOWLIST, SkillRegistry
from src.services.trace import TraceRecorder
from src.tools.contracts import SearchPoiOutput, ToolError, WeatherOutput
from src.tools.gemini_client import GeminiClient, PublicModelInput
from src.tools.tool_registry import Actor, ToolRegistry


class PreparationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: str
    poi_ids: tuple[str, ...]
    weather_status: Literal["available", "unavailable"]
    status: Literal["requires_planner_validation"] = "requires_planner_validation"


class Harness:
    def __init__(
        self,
        tools: ToolRegistry,
        skills: SkillRegistry,
        gemini: GeminiClient,
        trace: TraceRecorder,
        actor: Actor = "planner",
    ) -> None:
        self._tools = tools
        self._skills = skills
        self._gemini = gemini
        self._trace = trace
        self._actor = actor

    async def call_tool(self, name: str, arguments: dict) -> BaseModel:
        started = perf_counter()
        safe_name = name if name in {"search_poi", "get_weather_forecast"} else "denied"
        try:
            result = await self._tools.call(
                name,
                arguments,
                actor=self._actor,
                destination_id=self._trace.context.destination_id,
            )
        except ToolError as error:
            await self._trace.record("tool", started, "error", tool_name=safe_name, code=error.code)
            raise
        except Exception:
            await self._trace.record(
                "tool", started, "error", tool_name=safe_name, code="unavailable"
            )
            raise ToolError("unavailable", "tool_registry") from None
        metadata = {}
        if isinstance(result, WeatherOutput):
            metadata = {
                "source": result.source,
                "cache_at": result.cache_at,
                "fallback_used": result.fallback_used,
                "data_status": result.status,
            }
        await self._trace.record("tool", started, "success", tool_name=safe_name, **metadata)
        return result

    async def call_skill(self, name: str, forecast_date: date) -> PreparationResult:
        started = perf_counter()
        safe_name = name if name in SKILL_ALLOWLIST else "denied"
        try:
            if self._actor != "planner":
                raise ToolError("permission_denied", "skill_registry")
            skill = self._skills.load(name)
            destination_id = self._trace.context.destination_id
            poi = await self.call_tool("search_poi", {"destination_id": destination_id})
            poi_items = poi.items if isinstance(poi, SearchPoiOutput) else ()
            weather_status: Literal["available", "unavailable"] = "available"
            try:
                await self.call_tool(
                    "get_weather_forecast",
                    {"destination_id": destination_id, "date": forecast_date},
                )
            except ToolError as error:
                if error.code not in {"timeout", "unavailable", "invalid_data"}:
                    raise
                weather_status = "unavailable"
            result = PreparationResult(
                destination_id=destination_id,
                poi_ids=tuple(item.poi_id for item in poi_items),
                weather_status=weather_status,
            )
        except ToolError as error:
            await self._trace.record(
                "skill", started, "error", skill_name=safe_name, code=error.code
            )
            raise
        await self._trace.record(
            "skill", started, "success", skill_name=safe_name, skill_version=skill.version
        )
        return result

    async def call_model(self, facts: PreparationResult, output_type: type[BaseModel]) -> BaseModel:
        started = perf_counter()
        metadata = {
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "model_config_version": "1.0.0",
            "operation": "generate",
        }
        try:
            if facts.destination_id != self._trace.context.destination_id:
                raise ToolError("permission_denied", "gemini")
            result = await self._gemini.generate(
                PublicModelInput(
                    destination_id=facts.destination_id,
                    poi_ids=facts.poi_ids,
                    weather_status=facts.weather_status,
                ),
                output_type,
            )
        except ToolError as error:
            await self._trace.record(
                "model", started, "error", code=error.code, token_source="unavailable", **metadata
            )
            raise
        await self._trace.record(
            "model",
            started,
            "success",
            **metadata,
            input_tokens=result.input_tokens,
            cached_input_tokens=result.cached_input_tokens,
            output_tokens=result.output_tokens,
            token_source=result.token_source,
        )
        return result.output
