# Khai báo schema nháp model trả về và kết quả công khai của planner graph.
from collections.abc import Awaitable, Callable
from datetime import date, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.search_poi.contract import PoiSummary
from src.shared.itinerary_dto import (
    DayWeatherDTO,
    ItineraryDTO,
    ItineraryProgressEvent,
    PlannerMemoryContext,
    SlotRole,
    ValidationResult,
)

MAX_PLANNER_ROUNDS = 4
MAX_STOPS_PER_DAY = 8
MAX_TRIP_DAYS = 5
DAY_START = time(8, 0)
DAY_END = time(21, 0)

WeatherStatus = Literal["available", "unavailable"]
ProgressCallback = Callable[[ItineraryProgressEvent], Awaitable[None] | None]


class PlannerDraftStop(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    poi_id: str = Field(min_length=1, max_length=100)
    role: SlotRole | None = None
    start_time: time
    end_time: time
    note: str | None = Field(default=None, max_length=300)


class PlannerDraftDay(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    day_number: int = Field(ge=1)
    stops: list[PlannerDraftStop] = Field(max_length=MAX_STOPS_PER_DAY)


class PlannerDraft(BaseModel):
    """Model chỉ chọn POI và giờ; giá, giờ mở cửa, di chuyển luôn do server điền."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    days: list[PlannerDraftDay] = Field(min_length=1, max_length=MAX_TRIP_DAYS)


class PlanningFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    candidates: tuple[PoiSummary, ...] = ()
    opening_hours_by_poi: dict[str, str | None] = Field(default_factory=dict)
    weather: dict[date, WeatherForecastOutput] = Field(default_factory=dict)
    weather_status: dict[date, WeatherStatus] = Field(default_factory=dict)
    daily_weather: dict[date, DayWeatherDTO] = Field(default_factory=dict)
    skill_version: str = Field(min_length=1, max_length=32)


class PlanningResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    itinerary: ItineraryDTO
    validation: ValidationResult
    planner_rounds: int = Field(ge=1, le=MAX_PLANNER_ROUNDS)
    weather_status: dict[date, WeatherStatus]
    daily_weather: dict[date, DayWeatherDTO] = Field(default_factory=dict)
    skill_version: str
    facts: PlanningFacts | None = None
    memory_context: PlannerMemoryContext | None = None


## Kết quả: draft của model không có trường dữ kiện; PlanningResult là output duy nhất ra khỏi graph.
