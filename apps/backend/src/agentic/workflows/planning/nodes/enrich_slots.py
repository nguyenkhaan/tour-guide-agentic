# Biến draft thành ItineraryDTO: dữ kiện POI từ dữ liệu, chặng di chuyển từ get_travel_time.
import asyncio
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from src.agentic.memory.planning import planning_memory_policy
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningState
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput
from src.agentic.tools.get_weather_forecast.contract import (
    summarize_weather_day,
    unavailable_weather_day,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import OUTDOOR_TAGS, TOOL_MODE, to_local_time
from src.agentic.workflows.planning.contract import DAY_END, DAY_START
from src.agentic.workflows.planning.nodes.gather_facts import trip_dates
from src.agentic.workflows.planning.nodes.tool_call import invoke_tool
from src.services.destination_registry import DestinationRegistry
from src.services.poi_pricing import quote_ticket_price
from src.shared.itinerary_dto import (
    LODGING_ROLES,
    DayPlanDTO,
    DayWeatherDTO,
    ItineraryDTO,
    SlotDTO,
    SlotRole,
    TravelMode,
)
from src.shared.trip_profile_dto import TripProfile

NODE_NAME = "enrich_slots"
POI_CATALOG_SOURCE = "poi_catalog"


def travel_mode(profile: TripProfile) -> TravelMode:
    return "foot-walking" if profile.transport == "walking" else "driving-car"


def _cost(poi: PoiSummary, profile: TripProfile) -> tuple[int | None, bool]:
    travelers = profile.travelers
    if travelers is None:
        return None, False
    quote = quote_ticket_price(poi, travelers)
    return (quote.total_vnd, quote.status == "verified" and quote.total_vnd is not None)


ROUTING_OUTAGE_CODES = frozenset({"timeout", "unavailable", "permission_denied"})
# Legs are independent, so they are fetched together; a small bound keeps provider rate limits safe.
ROUTING_CONCURRENCY = 4


@dataclass(frozen=True, slots=True)
class _AcceptedStop:
    poi: PoiSummary
    start_time: time
    end_time: time
    role: SlotRole | None
    note: str | None
    locked_match: SlotDTO | None


@dataclass(frozen=True, slots=True)
class _AcceptedDay:
    day_number: int
    day_date: date
    stops: tuple[_AcceptedStop, ...]


def create_enrich_slots_node(
    runtime: AgentRuntime, tools: AgentToolRegistry, destinations: DestinationRegistry
):
    # Request-scoped (one node per planner run): legs are reused across repair rounds and an
    # outage stops further routing calls, so a provider failure costs one timeout per run.
    legs: dict[tuple[str, str, str], TravelTimeOutput | None] = {}
    routing_down = False

    async def leg(
        previous: PoiSummary, current: PoiSummary, mode: TravelMode, parent: UUID | None
    ) -> TravelTimeOutput | None:
        nonlocal routing_down
        key = (previous.poi_id, current.poi_id, mode)
        if key in legs:
            return legs[key]
        if routing_down:
            return None
        try:
            result: TravelTimeOutput | None = TravelTimeOutput.model_validate(
                await invoke_tool(
                    runtime,
                    tools,
                    "get_travel_time",
                    {
                        "from_poi_id": previous.poi_id,
                        "to_poi_id": current.poi_id,
                        "mode": TOOL_MODE[mode],
                    },
                    node=NODE_NAME,
                    parent_event_id=parent,
                )
            )
        except ToolError as error:
            routing_down = error.code in ROUTING_OUTAGE_CODES
            result = None  # Chặng giữ unverified; không ước lượng đường chim bay.
        legs[key] = result
        return result

    async def enrich_slots(state: PlanningState) -> dict[str, object]:
        draft = state.get("draft")
        if draft is None:
            return {"itinerary": None}
        profile = state["profile"]
        lodging_disabled = profile.planning_lodging().mode == "none"
        candidates = {item.poi_id: item for item in state.get("candidates") or ()}
        opening_hours_by_poi = state.get("opening_hours_by_poi") or {}
        daily_weather = state.get("daily_weather") or {}
        raw_weather = state.get("weather") or {}
        dates = trip_dates(state)
        mode = travel_mode(profile)
        zone = ZoneInfo(destinations.get(profile.destination_id or "").timezone)
        feedback: list[str] = []
        days_by_number: dict[int, DayPlanDTO] = dict(state.get("preserved_days") or {})
        preserved_day_numbers = set(days_by_number)
        must_exclude = set(state.get("must_exclude_poi_ids") or ())
        locked_by_day = state.get("locked_slots") or {}
        seen_days: set[int] = set()
        accepted_days: list[_AcceptedDay] = []
        for draft_day in sorted(draft.days, key=lambda item: item.day_number):
            if draft_day.day_number in preserved_day_numbers:
                continue
            if draft_day.day_number > len(dates):
                feedback.append(f"day_number {draft_day.day_number} is outside the trip")
                continue
            if draft_day.day_number in seen_days:
                feedback.append(
                    f"duplicate day_number {draft_day.day_number}; keep one plan per day"
                )
                continue
            seen_days.add(draft_day.day_number)
            accepted: list[_AcceptedStop] = []
            day_date = dates[0] + timedelta(days=draft_day.day_number - 1)
            day_locked = {
                (slot.poi_id, slot.start_time, slot.end_time): slot
                for slot in locked_by_day.get(draft_day.day_number, ())
            }
            for stop in draft_day.stops:
                start_time = to_local_time(stop.start_time, zone, day_date)
                end_time = to_local_time(stop.end_time, zone, day_date)
                locked_match = day_locked.get((stop.poi_id, start_time, end_time))
                if lodging_disabled and stop.role in LODGING_ROLES and locked_match is None:
                    feedback.append(f"omit lodging stops on day {draft_day.day_number}")
                    continue
                if stop.poi_id in must_exclude and locked_match is None:
                    feedback.append(f"excluded poi_id {stop.poi_id}")
                    continue
                poi = candidates.get(stop.poi_id)
                if poi is None:
                    policy = planning_memory_policy.get()
                    if (
                        policy is not None
                        and policy.snapshot
                        and (
                            policy.snapshot.active_memories or policy.snapshot.trip_only_constraints
                        )
                    ):
                        feedback.append(f"poi_id {stop.poi_id} is not an eligible candidate")
                        continue
                    try:
                        poi_result = await invoke_tool(
                            runtime,
                            tools,
                            "get_poi",
                            {"poi_id": stop.poi_id},
                            node=NODE_NAME,
                            parent_event_id=state.get("skill_event_id"),
                        )
                        poi = PoiSummary.model_validate(poi_result)
                        candidates[poi.poi_id] = poi
                    except (ToolError, ValidationError):
                        poi = None
                if poi is None:
                    feedback.append(f"unknown poi_id {stop.poi_id}")
                    continue
                if end_time <= start_time:
                    feedback.append(f"stop {stop.poi_id} must end after it starts")
                    continue
                if start_time < DAY_START or end_time > DAY_END:
                    feedback.append(
                        f"stop {stop.poi_id} on day {draft_day.day_number} is outside "
                        f"{DAY_START:%H:%M}-{DAY_END:%H:%M}"
                    )
                    continue
                accepted.append(
                    _AcceptedStop(poi, start_time, end_time, stop.role, stop.note, locked_match)
                )
            accepted_days.append(_AcceptedDay(draft_day.day_number, day_date, tuple(accepted)))

        # Fetch every distinct leg at once instead of one blocking call per leg.
        pairs: dict[tuple[str, str], tuple[PoiSummary, PoiSummary]] = {}
        for accepted_day in accepted_days:
            for before, after in zip(accepted_day.stops, accepted_day.stops[1:], strict=False):
                pairs.setdefault((before.poi.poi_id, after.poi.poi_id), (before.poi, after.poi))
        limiter = asyncio.Semaphore(ROUTING_CONCURRENCY)
        parent_event_id = state.get("skill_event_id")

        async def bounded_leg(
            pair: tuple[PoiSummary, PoiSummary],
        ) -> TravelTimeOutput | None:
            async with limiter:
                return await leg(pair[0], pair[1], mode, parent_event_id)

        fetched = await asyncio.gather(*(bounded_leg(pair) for pair in pairs.values()))
        travel_by_pair = dict(zip(pairs, fetched, strict=True))

        for accepted_day in accepted_days:
            slots: list[SlotDTO] = []
            previous: PoiSummary | None = None
            for accepted_stop in accepted_day.stops:
                poi = accepted_stop.poi
                locked_match = accepted_stop.locked_match
                travel = None if previous is None else travel_by_pair[(previous.poi_id, poi.poi_id)]
                cost, cost_known = _cost(poi, profile)
                raw_hours = opening_hours_by_poi.get(poi.poi_id)
                hours_value: str | None
                hours_status: Literal["verified", "unverified"]
                if raw_hours is not None:
                    hours_value = raw_hours
                    hours_status = "verified"
                else:
                    hours_value = poi.opening_hours
                    hours_status = (
                        "verified" if poi.opening_hours_status == "verified" else "unverified"
                    )
                slots.append(
                    SlotDTO(
                        slot_id=(
                            locked_match.slot_id
                            if locked_match is not None
                            else f"d{accepted_day.day_number}-s{len(slots) + 1}"
                        ),
                        poi_id=poi.poi_id,
                        slot_role=locked_match.slot_role
                        if locked_match is not None
                        else accepted_stop.role,
                        poi_name=poi.name_vi,
                        destination_id=poi.destination_id,
                        start_time=accepted_stop.start_time,
                        end_time=accepted_stop.end_time,
                        travel_minutes_from_prev=(
                            0
                            if previous is None
                            else travel.minutes
                            if travel is not None
                            else None
                        ),
                        travel_status="verified"
                        if previous is None or travel is not None
                        else "unverified",
                        travel_mode=None if previous is None else mode,
                        walking_distance_m_from_prev=(
                            round(travel.distance_meters)
                            if travel is not None and mode == "foot-walking"
                            else None
                        ),
                        travel_distance_m_from_prev=(
                            round(travel.distance_meters) if travel is not None else None
                        ),
                        cost_vnd=cost,
                        cost_source=POI_CATALOG_SOURCE if cost_known else None,
                        price_status="verified" if cost_known else "unverified",
                        is_outdoor=bool(set(poi.tags) & OUTDOOR_TAGS),
                        opening_hours=hours_value,
                        opening_hours_status=hours_status,
                        note=accepted_stop.note,
                    )
                )
                previous = poi
            day_date = accepted_day.day_date
            day_weather: DayWeatherDTO | None = daily_weather.get(day_date)
            if day_weather is None:
                forecast = raw_weather.get(day_date)
                day_weather = (
                    summarize_weather_day(forecast)
                    if forecast is not None
                    else unavailable_weather_day(day_date)
                )
            for locked_slot in locked_by_day.get(accepted_day.day_number, ()):
                if not any(s.slot_id == locked_slot.slot_id for s in slots):
                    slots.append(locked_slot)
            slots.sort(key=lambda item: (item.start_time, item.end_time))
            days_by_number[accepted_day.day_number] = DayPlanDTO(
                day_number=accepted_day.day_number,
                date=day_date,
                slots=tuple(slots),
                weather=day_weather,
            )
        days = [days_by_number[number] for number in sorted(days_by_number)]
        itinerary = ItineraryDTO(
            trip_id=str(state["trip_id"]),
            destination_id=profile.destination_id or "",
            days=tuple(days),
        )
        return {"itinerary": itinerary, "enrichment_feedback": feedback}

    return enrich_slots


## Kết quả: POI lạ/khác địa điểm bị loại và đưa vào feedback; giá/giờ không bao giờ lấy từ model.
