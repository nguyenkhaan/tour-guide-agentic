# Lấy dự báo Open-Meteo theo destination, kiểm dữ liệu 24 giờ và cache trong 30 phút.
from datetime import UTC, datetime, timedelta
from time import monotonic
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.services.destination_registry import DestinationRegistry

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = frozenset(
    {
        0,
        1,
        2,
        3,
        45,
        48,
        51,
        53,
        55,
        56,
        57,
        61,
        63,
        65,
        66,
        67,
        71,
        73,
        75,
        77,
        80,
        81,
        82,
        85,
        86,
        95,
        96,
        99,
    }
)


class WeatherForecastTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        http: ProviderHttpClient,
        clock=monotonic,
    ) -> None:
        self._destinations = destinations
        self._http = http
        self._clock = clock
        self._cache: dict[
            tuple[str, str, str],
            tuple[float, WeatherForecastOutput],
        ] = {}

    async def __call__(
        self,
        request: WeatherForecastRequest,
    ) -> WeatherForecastOutput:
        try:
            destination = self._destinations.get(request.destination_id)
        except ValueError:
            raise ToolError(
                "not_found",
                "open-meteo",
            ) from None

        today = datetime.now(ZoneInfo(destination.timezone)).date()

        if not today <= request.date <= today + timedelta(days=15):
            raise ToolError(
                "unavailable",
                "open-meteo",
            )

        key = (
            request.destination_id,
            destination.data_version,
            request.date.isoformat(),
        )
        cached = self._cache.get(key)

        if cached and self._clock() - cached[0] < 1800:
            return cached[1].model_copy(
                update={
                    "cache_at": cached[1].fetched_at,
                }
            )

        bounds = destination.bounds

        try:
            payload = await self._http.request(
                "GET",
                WEATHER_URL,
                source="open-meteo",
                params={
                    "latitude": (bounds.north + bounds.south) / 2,
                    "longitude": (bounds.east + bounds.west) / 2,
                    "hourly": ("temperature_2m,precipitation,weather_code"),
                    "start_date": request.date.isoformat(),
                    "end_date": request.date.isoformat(),
                    "timezone": destination.timezone,
                },
            )
        except ToolError as error:
            if error.code in {"timeout", "unavailable"}:
                raise ToolError("unavailable", "open-meteo", retryable=error.retryable) from None
            raise

        try:
            hourly = payload["hourly"]
            units = payload["hourly_units"]

            if (
                units["temperature_2m"] != "°C"
                or units["precipitation"] != "mm"
                or payload["timezone"] != destination.timezone
            ):
                raise ValueError("Invalid weather units or timezone")

            arrays = [
                hourly[name]
                for name in (
                    "time",
                    "temperature_2m",
                    "precipitation",
                    "weather_code",
                )
            ]

            if any(not isinstance(values, list) or len(values) != 24 for values in arrays):
                raise ValueError("Invalid weather intervals")

            hours: list[WeatherHour] = []

            for index, (
                time,
                temperature,
                precipitation,
                code,
            ) in enumerate(zip(*arrays, strict=True)):
                timestamp = datetime.fromisoformat(time)

                expected = datetime.combine(
                    request.date,
                    datetime.min.time(),
                ) + timedelta(hours=index)

                if timestamp != expected or code not in WEATHER_CODES or isinstance(code, bool):
                    raise ValueError("Invalid weather hour")

                hours.append(
                    WeatherHour(
                        time=timestamp.replace(tzinfo=ZoneInfo(destination.timezone)),
                        temperature_c=temperature,
                        precipitation_mm=precipitation,
                        weather_code=code,
                    )
                )

            result = WeatherForecastOutput(
                destination_id=request.destination_id,
                date=request.date,
                fetched_at=datetime.now(UTC),
                hours=tuple(hours),
            )
        except (
            KeyError,
            ValueError,
            TypeError,
            ValidationError,
        ):
            raise ToolError(
                "invalid_data",
                "open-meteo",
            ) from None

        self._cache = {
            cache_key: value
            for cache_key, value in self._cache.items()
            if self._clock() - value[0] < 1800
        }
        self._cache[key] = (
            self._clock(),
            result,
        )

        return result


## Kết quả: trả WeatherForecastOutput đã kiểm schema hoặc ToolError với mã lỗi ổn định.
