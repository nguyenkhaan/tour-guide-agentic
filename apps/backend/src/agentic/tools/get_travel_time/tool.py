# Gọi openrouteservice lấy thời gian/quãng đường giữa hai POI cùng destination, cache 7 ngày.
import math
from datetime import UTC, datetime
from time import monotonic
from typing import Any

import yaml

from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.services.destination_registry import DestinationRegistry

ORS_DIRECTIONS_URL = "https://api.heigit.org/openrouteservice/v2/directions/{mode}"
SOURCE = "openrouteservice"
CACHE_TTL_SECONDS = 7 * 24 * 3600


class TravelTimeTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        http: ProviderHttpClient,
        api_key: str | None,
        clock=monotonic,
    ) -> None:
        self._destinations = destinations
        self._http = http
        self._api_key = api_key
        self._clock = clock
        self._cache: dict[tuple[str, str, str, str, str], tuple[float, TravelTimeOutput]] = {}
        self._coordinate_cache: dict[tuple[str, str], dict[str, tuple[float, float]]] = {}

    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        try:
            destination = self._destinations.get(request.destination_id)
        except ValueError:
            raise ToolError("not_found", SOURCE) from None
        coordinates = self._coordinates(request.destination_id, destination.data_version)
        origin = coordinates.get(request.from_poi_id)
        target = coordinates.get(request.to_poi_id)
        if origin is None or target is None:
            raise ToolError("not_found", SOURCE)

        key = (
            request.destination_id,
            destination.data_version,
            request.from_poi_id,
            request.to_poi_id,
            request.mode,
        )
        cached = self._cache.get(key)
        now = self._clock()
        if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1].model_copy(update={"cache_at": datetime.now(UTC)})

        if not self._api_key:
            raise ToolError("unavailable", SOURCE)
        payload = await self._http.request(
            "POST",
            ORS_DIRECTIONS_URL.format(mode=request.mode),
            source=SOURCE,
            json={"coordinates": [[origin[1], origin[0]], [target[1], target[0]]]},
            headers={"Authorization": self._api_key, "Accept": "application/json"},
        )
        duration_s, distance = _route_summary(payload)
        output = TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            duration_minutes=math.ceil(duration_s / 60),
            distance_m=round(distance),
            fetched_at=datetime.now(UTC),
        )
        self._cache[key] = (now, output)
        return output

    def _coordinates(
        self, destination_id: str, data_version: str
    ) -> dict[str, tuple[float, float]]:
        cached = self._coordinate_cache.get((destination_id, data_version))
        if cached is not None:
            return cached
        coordinates = self._load_coordinates(destination_id)
        self._coordinate_cache[(destination_id, data_version)] = coordinates
        return coordinates

    def _load_coordinates(self, destination_id: str) -> dict[str, tuple[float, float]]:
        try:
            path = self._destinations.data_path(destination_id, "poi_path")
            records = yaml.safe_load(path.read_text(encoding="utf-8"))["pois"]
            return {
                record["poi_id"]: (float(record["lat"]), float(record["lon"]))
                for record in records
                if record.get("destination_id") == destination_id
                and record.get("lat") is not None
                and record.get("lon") is not None
            }
        except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError):
            raise ToolError("invalid_data", SOURCE) from None


def _route_summary(payload: dict[str, Any]) -> tuple[float, float]:
    try:
        summary = payload["routes"][0]["summary"]
        duration = float(summary["duration"])
        distance = float(summary["distance"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ToolError("invalid_data", SOURCE) from None
    if not (math.isfinite(duration) and math.isfinite(distance)) or duration < 0 or distance < 0:
        raise ToolError("invalid_data", SOURCE)
    return duration, distance


## Kết quả: trả phút/mét đã kiểm; thiếu key, POI khác địa điểm hoặc lỗi provider đều thành ToolError.
