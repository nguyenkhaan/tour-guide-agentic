# contract danh cho weather forecast
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.api.dtos.destination import DestinationId


class WeatherForecastArguments(ToolPayload):
    date: date


class WeatherForecastRequest(WeatherForecastArguments):
    destination_id: DestinationId


class WeatherHour(ToolPayload):
    time: datetime
    temperature_c: float = Field(
        ge=-30,
        le=45,
        strict=True,
    )
    precipitation_mm: float = Field(
        ge=0,
        le=500,
        strict=True,
    )
    weather_code: int = Field(
        ge=0,
        le=99,
        strict=True,
    )


class WeatherForecastOutput(ToolPayload):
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
    hours: tuple[WeatherHour, ...] = Field(
        min_length=24,
        max_length=24,
    )


## Kết quả: định nghĩa request nội bộ và output dự báo đủ đúng 24 giờ cho một destination.
