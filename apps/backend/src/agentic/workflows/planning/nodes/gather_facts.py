# Lấy POI ứng viên và dự báo từng ngày trong phạm vi skill; thời tiết lỗi thành unavailable.
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.planning import PlanningState
from src.agentic.tools.check_restricted_area.contract import RestrictedAreaOutput
from src.agentic.tools.get_opening_hours.contract import OpeningHoursOutput
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    is_within_forecast_window,
    summarize_weather_day,
    unavailable_weather_day,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import PoiSummary, SearchPoiOutput
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.planning.contract import WeatherStatus
from src.agentic.workflows.planning.nodes.tool_call import invoke_tool
from src.api.dtos.itinerary import DayWeatherDTO
from src.services.destination_registry import DestinationRegistry

NODE_NAME = "gather_facts"
SKILL_NAME = "itinerary-planning"
CANDIDATE_LIMIT = 30
WEATHER_UNAVAILABLE_CODES = frozenset({"timeout", "unavailable", "invalid_data"})


def trip_dates(state: PlanningState) -> list[date]:
    profile = state["profile"]
    if profile.start_date is None or profile.end_date is None:
        raise ToolError("invalid_data", "planner")
    days = (profile.end_date - profile.start_date).days + 1
    return [profile.start_date + timedelta(days=offset) for offset in range(days)]


def create_gather_facts_node(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    skills: SkillRunner,
    destinations: DestinationRegistry | None = None,
):
    async def gather_facts(state: PlanningState) -> dict[str, object]:
        contract = await skills.require(SKILL_NAME, node=NODE_NAME)
        dates = trip_dates(state)
        profile = state["profile"]
        dest_timezone = (
            destinations.get(profile.destination_id).timezone
            if destinations is not None and profile.destination_id
            else "Asia/Ho_Chi_Minh"
        )

        async def operation(
            skill_event_id: UUID,
        ) -> tuple[
            UUID,
            tuple[PoiSummary, ...],
            dict[str, str | None],
            dict[date, WeatherForecastOutput],
            dict[date, WeatherStatus],
            dict[date, DayWeatherDTO],
        ]:
            poi_items: list[PoiSummary] = []
            if profile.interests:
                for interest in profile.interests:
                    try:
                        interest_poi = SearchPoiOutput.model_validate(
                            await invoke_tool(
                                runtime,
                                tools,
                                "search_poi",
                                {"tags": (interest,), "limit": CANDIDATE_LIMIT},
                                node=NODE_NAME,
                                parent_event_id=skill_event_id,
                            )
                        )
                        for item in interest_poi.items:
                            if not any(existing.poi_id == item.poi_id for existing in poi_items):
                                poi_items.append(item)
                    except ToolError:
                        pass

            if len(poi_items) < 3:
                broad_poi = SearchPoiOutput.model_validate(
                    await invoke_tool(
                        runtime,
                        tools,
                        "search_poi",
                        {"limit": CANDIDATE_LIMIT},
                        node=NODE_NAME,
                        parent_event_id=skill_event_id,
                    )
                )
                for item in broad_poi.items:
                    if not any(existing.poi_id == item.poi_id for existing in poi_items):
                        poi_items.append(item)

            valid_candidates: list[PoiSummary] = []
            for item in poi_items:
                try:
                    restriction = RestrictedAreaOutput.model_validate(
                        await invoke_tool(
                            runtime,
                            tools,
                            "check_restricted_area",
                            {"poi_id": item.poi_id},
                            node=NODE_NAME,
                            parent_event_id=skill_event_id,
                        )
                    )
                    is_restricted = restriction.status in ("active", "restricted", "closed") or any(
                        area.status == "active" for area in restriction.matched_areas
                    )
                    if not is_restricted:
                        valid_candidates.append(item)
                except ToolError:
                    valid_candidates.append(item)

            opening_hours_by_poi: dict[str, str | None] = {}
            updated_candidates: list[PoiSummary] = []
            for item in valid_candidates:
                try:
                    hours_out = OpeningHoursOutput.model_validate(
                        await invoke_tool(
                            runtime,
                            tools,
                            "get_opening_hours",
                            {"poi_id": item.poi_id, "date": dates[0]},
                            node=NODE_NAME,
                            parent_event_id=skill_event_id,
                        )
                    )
                    hours = hours_out.opening_hours if hours_out.status == "verified" else None
                    opening_hours_by_poi[item.poi_id] = hours
                    if hours is not None:
                        updated_candidates.append(
                            item.model_copy(
                                update={
                                    "opening_hours": hours,
                                    "opening_hours_status": "verified",
                                }
                            )
                        )
                    else:
                        updated_candidates.append(item)
                except ToolError:
                    opening_hours_by_poi[item.poi_id] = item.opening_hours
                    updated_candidates.append(item)

            weather: dict[date, WeatherForecastOutput] = {}
            status: dict[date, WeatherStatus] = {}
            daily_weather: dict[date, DayWeatherDTO] = {}
            for day in dates:
                try:
                    forecast = WeatherForecastOutput.model_validate(
                        await invoke_tool(
                            runtime,
                            tools,
                            "get_weather_forecast",
                            {"date": day},
                            node=NODE_NAME,
                            parent_event_id=skill_event_id,
                        )
                    )
                    weather[day] = forecast
                    status[day] = "available"
                    daily_weather[day] = summarize_weather_day(forecast)
                except ToolError as error:
                    if error.code not in WEATHER_UNAVAILABLE_CODES:
                        raise
                    status[day] = "unavailable"
                    day_status: Literal["out_of_window", "unavailable"] = (
                        "unavailable"
                        if is_within_forecast_window(dest_timezone, day)
                        else "out_of_window"
                    )
                    daily_weather[day] = unavailable_weather_day(day, status=day_status)
            return (
                skill_event_id,
                tuple(updated_candidates),
                opening_hours_by_poi,
                weather,
                status,
                daily_weather,
            )

        (
            skill_event_id,
            candidates,
            opening_hours_by_poi,
            weather,
            status,
            daily_weather,
        ) = await skills.run(contract, operation, node=NODE_NAME)
        # Travel legs fetched later in enrich_slots are traced as children of this skill call.
        return {
            "skill_event_id": skill_event_id,
            "candidates": candidates,
            "opening_hours_by_poi": opening_hours_by_poi,
            "weather": weather,
            "weather_status": status,
            "daily_weather": daily_weather,
        }

    return gather_facts


## Kết quả: trả POI cùng destination và thời tiết theo ngày; ngày ngoài dự báo ghi unavailable.
