# contract danh cho weather forecast
from datetime import date, datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId
from src.shared.weather_dto import DayWeatherDTO

FORECAST_WINDOW_DAYS = 15
Date = date

WMO_CONDITIONS: dict[int, tuple[str, str]] = {
    0: ("Trời quang", "Clear sky"),
    1: ("Ít mây", "Mainly clear"),
    2: ("Có mây", "Partly cloudy"),
    3: ("Nhiều mây", "Overcast"),
    45: ("Sương mù", "Fog"),
    48: ("Sương mù đóng băng", "Depositing rime fog"),
    51: ("Mưa phùn nhẹ", "Light drizzle"),
    53: ("Mưa phùn vừa", "Moderate drizzle"),
    55: ("Mưa phùn dày", "Dense drizzle"),
    56: ("Mưa phùn đóng băng nhẹ", "Light freezing drizzle"),
    57: ("Mưa phùn đóng băng dày", "Dense freezing drizzle"),
    61: ("Mưa nhẹ", "Light rain"),
    63: ("Mưa vừa", "Moderate rain"),
    65: ("Mưa to", "Heavy rain"),
    66: ("Mưa đóng băng nhẹ", "Light freezing rain"),
    67: ("Mưa đóng băng nặng", "Heavy freezing rain"),
    71: ("Tuyết nhẹ", "Slight snow fall"),
    73: ("Tuyết vừa", "Moderate snow fall"),
    75: ("Tuyết dày", "Heavy snow fall"),
    77: ("Hạt tuyết", "Snow grains"),
    80: ("Mưa rào nhẹ", "Slight rain showers"),
    81: ("Mưa rào vừa", "Moderate rain showers"),
    82: ("Mưa rào rất to", "Violent rain showers"),
    85: ("Mưa tuyết nhẹ", "Slight snow showers"),
    86: ("Mưa tuyết nặng", "Heavy snow showers"),
    95: ("Dông", "Thunderstorm"),
    96: ("Dông kèm mưa đá nhẹ", "Thunderstorm with slight hail"),
    99: ("Dông kèm mưa đá lớn", "Thunderstorm with heavy hail"),
}


class WeatherForecastArguments(ToolPayload):
    date: Date = Field(
        description=(
            "Forecast date in ISO format. Use it only within the provider window and "
            "never invent weather data for a date outside that range."
        )
    )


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


def is_within_forecast_window(
    timezone_name: str, target_date: date, *, today: date | None = None
) -> bool:
    current_date = today if today is not None else datetime.now(ZoneInfo(timezone_name)).date()
    return current_date <= target_date <= current_date + timedelta(days=FORECAST_WINDOW_DAYS)


def wmo_condition_labels(weather_code: int) -> tuple[str, str]:
    return WMO_CONDITIONS.get(weather_code, ("Thời tiết biến đổi", "Variable weather"))


def summarize_weather_day(forecast: WeatherForecastOutput) -> DayWeatherDTO:
    """Aggregate 24 hourly Open-Meteo entries into a truthful daily summary DTO."""
    temp_min = round(min(hour.temperature_c for hour in forecast.hours), 2)
    temp_max = round(max(hour.temperature_c for hour in forecast.hours), 2)
    precipitation_total = round(sum(hour.precipitation_mm for hour in forecast.hours), 2)
    dominant_code = max(hour.weather_code for hour in forecast.hours)
    condition_vi, condition_en = wmo_condition_labels(dominant_code)
    return DayWeatherDTO(
        date=forecast.date,
        status="available",
        temp_min_c=temp_min,
        temp_max_c=temp_max,
        precipitation_mm=precipitation_total,
        weather_code=dominant_code,
        condition_vi=condition_vi,
        condition_en=condition_en,
        source=forecast.source,
        fetched_at=forecast.fetched_at,
    )


def unavailable_weather_day(
    target_date: date,
    *,
    status: Literal["unavailable", "out_of_window"] = "unavailable",
) -> DayWeatherDTO:
    return DayWeatherDTO(
        date=target_date,
        status=status,
        temp_min_c=None,
        temp_max_c=None,
        precipitation_mm=None,
        weather_code=None,
        condition_vi=None,
        condition_en=None,
        source="open-meteo",
        fetched_at=None,
    )


## Kết quả: định nghĩa request nội bộ và output dự báo đủ đúng 24 giờ cho một destination.
