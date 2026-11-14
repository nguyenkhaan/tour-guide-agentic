# Khai báo state của planner graph; không chứa session, API key, tọa độ hoặc raw model output.
from datetime import date
from typing import NotRequired, TypedDict
from uuid import UUID

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.workflows.planning.contract import PlannerDraft, WeatherStatus
from src.api.dtos.itinerary import DayWeatherDTO, ItineraryDTO, ValidationResult
from src.api.dtos.trip_profile import TripProfile


class PlanningState(TypedDict):
    profile: TripProfile
    trip_id: UUID
    round: int
    feedback: list[str]
    facts_reused: NotRequired[bool]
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


## Kết quả: state chỉ giữ profile đã kiểm, facts công khai, draft hiện tại và bản tốt nhất.
