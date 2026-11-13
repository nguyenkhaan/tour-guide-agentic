from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DayWeatherStatus = Literal["available", "unavailable", "out_of_window"]


class DayWeatherDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    date: date
    status: DayWeatherStatus
    temp_min_c: float | None = None
    temp_max_c: float | None = None
    precipitation_mm: float | None = Field(default=None, ge=0)
    weather_code: int | None = None
    condition_vi: str | None = None
    condition_en: str | None = None
    source: str | None = None
    fetched_at: datetime | None = None
