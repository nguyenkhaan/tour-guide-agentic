# Khai báo state của planner graph; không chứa session, API key, tọa độ hoặc raw model output.
from datetime import date
from typing import Any, NotRequired, TypedDict
from uuid import UUID

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.workflows.planning.contract import PlannerDraft, WeatherStatus
from src.shared.itinerary_dto import (
    DayPlanDTO,
    DayWeatherDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
)
from src.shared.trip_profile_dto import TripProfile


class PlanningState(TypedDict):
    profile: TripProfile
    trip_id: UUID
    round: int
    feedback: list[str]
    enrichment_feedback: NotRequired[list[str]]
    facts_reused: NotRequired[bool]
    skill_name: NotRequired[str]
    skill_version: NotRequired[str]
    skill_event_id: NotRequired[UUID]
    candidates: NotRequired[tuple[PoiSummary, ...]]
    opening_hours_by_poi: NotRequired[dict[str, str | None]]
    weather: NotRequired[dict[date, WeatherForecastOutput]]
    weather_status: NotRequired[dict[date, WeatherStatus]]
    daily_weather: NotRequired[dict[date, DayWeatherDTO]]
    draft: NotRequired[PlannerDraft | None]
    itinerary: NotRequired[ItineraryDTO | None]
    validation: NotRequired[ValidationResult | None]
    best: NotRequired[tuple[ItineraryDTO, ValidationResult] | None]
    user_preferences: NotRequired[UserPreferenceSnapshot | None]
    target_days: NotRequired[tuple[int, ...]]
    must_include_poi_ids: NotRequired[tuple[str, ...]]
    must_exclude_poi_ids: NotRequired[tuple[str, ...]]
    preserved_days: NotRequired[dict[int, DayPlanDTO]]
    locked_slots: NotRequired[dict[int, tuple[SlotDTO, ...]]]
    compaction_summary: NotRequired[dict[str, Any]]


## Kết quả: state chỉ giữ profile đã kiểm, facts công khai, draft hiện tại và bản tốt nhất.
