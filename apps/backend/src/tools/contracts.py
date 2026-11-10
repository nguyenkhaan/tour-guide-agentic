from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from src.api.dtos.destination import DestinationId


class ToolPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class ToolError(Exception):
    def __init__(self, code: str, source: str, retryable: bool = False) -> None:
        self.code = code
        self.source = source
        self.retryable = retryable
        super().__init__(code)

    def as_dict(self) -> dict:
        return {
            "status": "error",
            "code": self.code,
            "message": "The requested operation could not be completed",
            "retryable": self.retryable,
            "source": self.source,
        }


class SearchPoiInput(ToolPayload):
    destination_id: DestinationId
    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, max_length=50)
    tags: tuple[str, ...] = Field(default=(), max_length=20)
    limit: int = Field(default=10, ge=1, le=30, strict=True)


class PoiSummary(ToolPayload):
    destination_id: DestinationId
    poi_id: str
    name_vi: str
    name_en: str
    category: str
    opening_hours: str | None
    opening_hours_status: Literal["verified", "unverified"]
    ticket_price_vnd: int | None = Field(ge=0, strict=True)
    price_status: Literal["verified", "unverified"]
    avg_visit_minutes: int | None = Field(ge=1, strict=True)
    tags: tuple[str, ...]
    source_url: HttpUrl
    license: str = Field(min_length=1)
    verified_at: date | None


class SearchPoiOutput(ToolPayload):
    destination_id: DestinationId
    items: tuple[PoiSummary, ...]


class WeatherInput(ToolPayload):
    destination_id: DestinationId
    date: date


class WeatherHour(ToolPayload):
    time: datetime
    temperature_c: float = Field(ge=-30, le=45, strict=True)
    precipitation_mm: float = Field(ge=0, le=500, strict=True)
    weather_code: int = Field(ge=0, le=99, strict=True)


class WeatherOutput(ToolPayload):
    destination_id: DestinationId
    date: date
    status: Literal["available"] = "available"
    source: Literal["open-meteo"] = "open-meteo"
    source_url: Literal["https://api.open-meteo.com/v1/forecast"] = (
        "https://api.open-meteo.com/v1/forecast"
    )
    fetched_at: datetime
    cache_at: datetime | None = None
    fallback_used: bool = False
    hours: tuple[WeatherHour, ...] = Field(min_length=24, max_length=24)
