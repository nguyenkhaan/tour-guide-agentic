# Lấy POI ứng viên và dự báo từng ngày trong phạm vi skill; thời tiết lỗi thành unavailable.
import asyncio
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.memory.planning import (
    PlannerMemoryPolicy,
    planning_memory_policy,
    public_preferences,
)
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
from src.agentic.workflows.intake.nodes.validate_profile import validate_selected_poi_ids
from src.agentic.workflows.planning.contract import WeatherStatus
from src.agentic.workflows.planning.nodes.tool_call import invoke_tool
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import DayWeatherDTO

NODE_NAME = "gather_facts"
SKILL_NAME = "itinerary-planning"
CANDIDATE_LIMIT = 30
WEATHER_UNAVAILABLE_CODES = frozenset({"timeout", "unavailable", "invalid_data"})
FACT_CALL_CONCURRENCY = 8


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
        try:
            validate_selected_poi_ids(state["profile"], destinations or DestinationRegistry())
        except ValueError:
            raise ToolError("invalid_data", "planner") from None
        policy = planning_memory_policy.get()
        contract = await skills.require(state.get("skill_name", SKILL_NAME), node=NODE_NAME)
        if state.get("facts_reused"):

            async def reuse_facts(skill_event_id: UUID) -> dict[str, object]:
                reuse_policy = policy or PlannerMemoryPolicy(
                    state["profile"], state.get("user_preferences")
                )
                reused_lodging = state["profile"].lodging
                reused_accommodation = (
                    reused_lodging.accommodation_poi_id if reused_lodging else None
                )
                return {
                    "profile": reuse_policy.effective_profile,
                    "candidates": reuse_policy.rank_candidates(
                        state.get("candidates") or (),
                        must_include=(
                            *(state.get("must_include_poi_ids") or ()),
                            *((reused_accommodation,) if reused_accommodation else ()),
                        ),
                    ),
                    "opening_hours_by_poi": state.get("opening_hours_by_poi") or {},
                    "weather": state.get("weather") or {},
                    "weather_status": state.get("weather_status") or {},
                    "daily_weather": state.get("daily_weather") or {},
                    "skill_version": contract.version,
                    "skill_event_id": skill_event_id,
                    "user_preferences": public_preferences(reuse_policy.snapshot),
                }

            return await skills.run(contract, reuse_facts, node=NODE_NAME)
        dates = trip_dates(state)
        profile = state["profile"]
        dest_timezone = (
            destinations.get(profile.destination_id).timezone
            if destinations is not None and profile.destination_id
            else "Asia/Ho_Chi_Minh"
        )
        initial_prefs: UserPreferenceSnapshot | None = (
            policy.snapshot if policy is not None else state.get("user_preferences")
        )
        accommodation_id = profile.lodging.accommodation_poi_id if profile.lodging else None
        preferred_poi_ids = tuple(profile.preferred_poi_ids or ())
        if accommodation_id:
            preferred_poi_ids = (accommodation_id, *preferred_poi_ids)
        must_include = tuple(state.get("must_include_poi_ids") or ())
        must_exclude = set(state.get("must_exclude_poi_ids") or ())

        async def operation(
            skill_event_id: UUID,
        ) -> tuple[
            UUID,
            tuple[PoiSummary, ...],
            dict[str, str | None],
            dict[date, WeatherForecastOutput],
            dict[date, WeatherStatus],
            dict[date, DayWeatherDTO],
            UserPreferenceSnapshot | None,
        ]:
            limiter = asyncio.Semaphore(FACT_CALL_CONCURRENCY)

            async def bounded_call(call):
                async with limiter:
                    return await call()

            user_prefs = initial_prefs
            if user_prefs is None:
                try:
                    available_tools = {t.name for t in tools.for_context(runtime.context)}
                except ToolError:
                    available_tools = set()
                if "get_user_preferences" in available_tools:
                    try:
                        user_prefs = UserPreferenceSnapshot.model_validate(
                            await invoke_tool(
                                runtime,
                                tools,
                                "get_user_preferences",
                                {},
                                node=NODE_NAME,
                                parent_event_id=skill_event_id,
                            )
                        )
                    except ToolError:
                        user_prefs = None

            poi_items: list[PoiSummary] = []
            for priority_poi_id in (*must_include, *preferred_poi_ids):
                if priority_poi_id in must_exclude:
                    continue
                if any(existing.poi_id == priority_poi_id for existing in poi_items):
                    continue
                try:
                    item = PoiSummary.model_validate(
                        await invoke_tool(
                            runtime,
                            tools,
                            "get_poi",
                            {"poi_id": priority_poi_id},
                            node=NODE_NAME,
                            parent_event_id=skill_event_id,
                        )
                    )
                    poi_items.append(item)
                except ToolError:
                    pass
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

            for required_category in ("accommodation", "restaurant"):
                try:
                    category_poi = SearchPoiOutput.model_validate(
                        await invoke_tool(
                            runtime,
                            tools,
                            "search_poi",
                            {
                                "category": required_category,
                                "limit": 15 if required_category == "accommodation" else 10,
                            },
                            node=NODE_NAME,
                            parent_event_id=skill_event_id,
                        )
                    )
                    for item in category_poi.items:
                        if not any(existing.poi_id == item.poi_id for existing in poi_items):
                            poi_items.append(item)
                except ToolError:
                    pass

            sightseeing_count = sum(
                item.category == "sightseeing" and item.poi_id not in must_exclude
                for item in poi_items
            )
            if sightseeing_count < 3:
                broad_poi = SearchPoiOutput.model_validate(
                    await invoke_tool(
                        runtime,
                        tools,
                        "search_poi",
                        {"category": "sightseeing", "limit": CANDIDATE_LIMIT},
                        node=NODE_NAME,
                        parent_event_id=skill_event_id,
                    )
                )
                for item in broad_poi.items:
                    if not any(existing.poi_id == item.poi_id for existing in poi_items):
                        poi_items.append(item)

            poi_items = [item for item in poi_items if item.poi_id not in must_exclude]

            async def inspect_candidate(item: PoiSummary) -> tuple[PoiSummary, str | None] | None:
                await asyncio.sleep(0)
                is_restricted = False
                try:
                    restriction = RestrictedAreaOutput.model_validate(
                        await bounded_call(
                            lambda: invoke_tool(
                                runtime,
                                tools,
                                "check_restricted_area",
                                {"poi_id": item.poi_id},
                                node=NODE_NAME,
                                parent_event_id=skill_event_id,
                            )
                        )
                    )
                    is_restricted = restriction.status in ("active", "restricted", "closed") or any(
                        area.status == "active" for area in restriction.matched_areas
                    )
                except ToolError:
                    pass
                if is_restricted:
                    return None
                try:
                    hours_out = OpeningHoursOutput.model_validate(
                        await bounded_call(
                            lambda: invoke_tool(
                                runtime,
                                tools,
                                "get_opening_hours",
                                {"poi_id": item.poi_id, "date": dates[0]},
                                node=NODE_NAME,
                                parent_event_id=skill_event_id,
                            )
                        )
                    )
                    hours = hours_out.opening_hours if hours_out.status == "verified" else None
                    if hours is not None:
                        item = item.model_copy(
                            update={
                                "opening_hours": hours,
                                "opening_hours_status": "verified",
                            }
                        )
                    return item, hours
                except ToolError:
                    return item, item.opening_hours

            candidate_results = await asyncio.gather(
                *(inspect_candidate(item) for item in poi_items)
            )
            opening_hours_by_poi: dict[str, str | None] = {}
            updated_candidates: list[PoiSummary] = []
            for result in candidate_results:
                if result is None:
                    continue
                item, hours = result
                opening_hours_by_poi[item.poi_id] = hours
                updated_candidates.append(item)

            # Mutate the per-run holder rather than returning private values in graph state.
            candidate_policy = policy or PlannerMemoryPolicy(profile, user_prefs)
            if policy is not None and policy.snapshot is None and user_prefs is not None:
                policy.load_preferences(user_prefs)
            updated_candidates = list(
                candidate_policy.rank_candidates(
                    tuple(updated_candidates),
                    # The selected accommodation keeps top priority and is never
                    # deprioritised by visited/disliked memory.
                    must_include=(
                        *must_include,
                        *((accommodation_id,) if accommodation_id else ()),
                    ),
                )
            )

            async def fetch_weather(
                day: date,
            ) -> tuple[date, WeatherForecastOutput | None, WeatherStatus, DayWeatherDTO]:
                try:
                    forecast = WeatherForecastOutput.model_validate(
                        await bounded_call(
                            lambda: invoke_tool(
                                runtime,
                                tools,
                                "get_weather_forecast",
                                {"date": day},
                                node=NODE_NAME,
                                parent_event_id=skill_event_id,
                            )
                        )
                    )
                    return day, forecast, "available", summarize_weather_day(forecast)
                except ToolError as error:
                    if error.code not in WEATHER_UNAVAILABLE_CODES:
                        raise
                    day_status: Literal["out_of_window", "unavailable"] = (
                        "unavailable"
                        if is_within_forecast_window(dest_timezone, day)
                        else "out_of_window"
                    )
                    return day, None, "unavailable", unavailable_weather_day(day, status=day_status)

            weather: dict[date, WeatherForecastOutput] = {}
            status: dict[date, WeatherStatus] = {}
            daily_weather: dict[date, DayWeatherDTO] = {}
            weather_results = await asyncio.gather(*(fetch_weather(day) for day in dates))
            for day, forecast, day_status, summary in weather_results:
                if forecast is not None:
                    weather[day] = forecast
                status[day] = day_status
                daily_weather[day] = summary
            return (
                skill_event_id,
                tuple(updated_candidates),
                opening_hours_by_poi,
                weather,
                status,
                daily_weather,
                user_prefs,
            )

        (
            skill_event_id,
            candidates,
            opening_hours_by_poi,
            weather,
            status,
            daily_weather,
            user_prefs,
        ) = await skills.run(contract, operation, node=NODE_NAME)
        # Travel legs fetched later in enrich_slots are traced as children of this skill call.
        return {
            "profile": policy.effective_profile
            if policy is not None
            else PlannerMemoryPolicy(profile, user_prefs).effective_profile,
            "skill_event_id": skill_event_id,
            "candidates": candidates,
            "opening_hours_by_poi": opening_hours_by_poi,
            "weather": weather,
            "weather_status": status,
            "daily_weather": daily_weather,
            "user_preferences": public_preferences(user_prefs),
        }

    return gather_facts


## Kết quả: trả POI cùng destination và thời tiết theo ngày; ngày ngoài dự báo ghi unavailable.
