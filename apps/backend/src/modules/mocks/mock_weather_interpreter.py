"""Classifies synthetic weather mock responses for fault-injection evals; not an agent tool."""

from typing import Any

from src.modules.mocks.fixture_destination_registry import FixtureDestinationRegistry


class MockWeatherInterpreter:
    def __init__(self, registry: FixtureDestinationRegistry) -> None:
        self._registry = registry

    def interpret_response(
        self, destination_id: str, status_code: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        self._registry.get(destination_id)

        if status_code != 200:
            error = payload.get("error", {})
            return {
                "destination_id": destination_id,
                "status": "unavailable",
                "error_code": error.get("code", "WEATHER_UNAVAILABLE"),
            }

        forecast = payload.get("forecast")
        is_valid = (
            payload.get("destination_id") == destination_id
            and isinstance(forecast, dict)
            and isinstance(forecast.get("weather_code"), int)
            and isinstance(forecast.get("precipitation_mm"), (int, float))
            and forecast["precipitation_mm"] >= 0
        )
        if not is_valid:
            return {
                "destination_id": destination_id,
                "status": "untrusted_data",
                "error_code": "ANOMALOUS_WEATHER_DATA",
            }

        return {
            "destination_id": destination_id,
            "status": "available",
            "forecast": forecast,
        }
