import json
from datetime import UTC, datetime, timedelta
from math import ceil, isfinite
from pathlib import Path
from typing import Callable

from pydantic import HttpUrl, ValidationError

from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.tools.shared.poi_catalog import PoiRecord, require_poi
from src.core import setting
from src.core.setting import ORS_API_KEY
from src.services.destination_registry import DestinationRegistry

_INITIAL_ORS_API_KEY = ORS_API_KEY


def _default_ors_key() -> str | None:
    if ORS_API_KEY != _INITIAL_ORS_API_KEY:
        return ORS_API_KEY
    return setting.ORS_API_KEY


ORS_BASE = "https://api.heigit.org/openrouteservice/v2/directions/"
ORS_MATRIX_BASE = "https://api.heigit.org/openrouteservice/v2/matrix/"
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
GOOGLE_FIELD_MASK = "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline"
GOOGLE_TRAVEL_MODES = {"walking": "WALK", "driving": "DRIVE"}
CACHE_LIFETIME = timedelta(days=7)
MAX_CACHE_ENTRIES = 512
PROFILES = {"walking": "foot-walking", "driving": "driving-car"}


class RoutingUnavailableError(ToolError):
    diagnostic = "routing_no_provider_no_fresh_cache"

    def __init__(self) -> None:
        super().__init__("unavailable", "openrouteservice")


def decode_polyline5(encoded: object) -> tuple[tuple[float, float], ...] | None:
    """Decode a Google/ORS precision-5 encoded polyline string into (lat, lon) pairs."""
    if not isinstance(encoded, str) or not encoded:
        return None
    points: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lon = 0
    length = len(encoded)
    try:
        while index < length:
            for coord_idx in range(2):
                shift = 0
                result = 0
                while True:
                    if index >= length:
                        return None
                    byte = ord(encoded[index]) - 63
                    index += 1
                    if byte < 0 or byte > 63:
                        return None
                    result |= (byte & 0x1F) << shift
                    shift += 5
                    if byte < 0x20:
                        break
                delta = ~(result >> 1) if (result & 1) else (result >> 1)
                if coord_idx == 0:
                    lat += delta
                else:
                    lon += delta
            lat_deg = round(lat / 1e5, 5)
            lon_deg = round(lon / 1e5, 5)
            if not (-90.0 <= lat_deg <= 90.0 and -180.0 <= lon_deg <= 180.0):
                return None
            points.append((lat_deg, lon_deg))
    except (ValueError, OverflowError):
        return None
    return tuple(points) if len(points) >= 2 else None


def _parse_matrix_route_coordinates(raw: object) -> tuple[tuple[float, float], ...] | None:
    if raw is None:
        return None
    if not isinstance(raw, list):
        raise ValueError("Invalid matrix route_coordinates")
    points: list[tuple[float, float]] = []
    for pair in raw:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("Invalid matrix route coordinate pair")
        lat, lon = pair[0], pair[1]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lat, lon)):
            raise ValueError("Invalid matrix route coordinate type")
        lat_f = float(lat)
        lon_f = float(lon)
        if (
            not isfinite(lat_f)
            or not isfinite(lon_f)
            or not (-90.0 <= lat_f <= 90.0)
            or not (-180.0 <= lon_f <= 180.0)
        ):
            raise ValueError("Invalid matrix route coordinate range")
        points.append((lat_f, lon_f))
    return tuple(points) if len(points) >= 2 else None


class TravelTimeTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
        http: ProviderHttpClient,
        key_provider: Callable[[], str | None] = _default_ors_key,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        google_key_provider: Callable[[], str | None] = lambda: setting.GOOGLE_MAPS_API_KEY,
        max_cache_entries: int = MAX_CACHE_ENTRIES,
    ) -> None:
        self._destinations = destinations
        self._http = http
        self._key_provider = key_provider
        self._google_key_provider = google_key_provider
        self._clock = clock
        self._max_cache_entries = max(1, max_cache_entries)
        self._cache: dict[tuple[str, str, str, str, str], TravelTimeOutput] = {}
        self._matrix_indexes: dict[
            tuple[str, str, Path, int, int], dict[tuple[str, str, str], dict[str, object]]
        ] = {}

    def _is_fresh(self, entry: TravelTimeOutput, now: datetime) -> bool:
        return entry.calculated_at <= now < entry.calculated_at + CACHE_LIFETIME

    def _prune_cache(self, now: datetime) -> None:
        expired = [k for k, v in self._cache.items() if not self._is_fresh(v, now)]
        for k in expired:
            self._cache.pop(k, None)

    def _store_cache(
        self, key: tuple[str, str, str, str, str], result: TravelTimeOutput, now: datetime
    ) -> None:
        self._prune_cache(now)
        self._cache.pop(key, None)
        while len(self._cache) >= self._max_cache_entries:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[key] = result

    def _load_matrix_index(
        self, request: TravelTimeRequest
    ) -> dict[tuple[str, str, str], dict[str, object]] | None:
        path = self._destinations.data_path(request.destination_id, "travel_matrix_path")
        if not path.is_file():
            return None
        try:
            stat = path.stat()
            manifest = self._destinations.get(request.destination_id)
            cache_key = (
                request.destination_id,
                manifest.data_version,
                path,
                stat.st_mtime_ns,
                stat.st_size,
            )
            cached = self._matrix_indexes.get(cache_key)
            if cached is not None:
                return cached
            document = json.loads(path.read_text(encoding="utf-8"))
            if document["destination_id"] != request.destination_id:
                raise ValueError("Travel matrix destination mismatch")
            if document["data_version"] != manifest.data_version:
                return None
            records = document["routes"]
            if not isinstance(records, list):
                raise ValueError("Invalid travel matrix")
            index: dict[tuple[str, str, str], dict[str, object]] = {}
            seen: set[tuple[str, str, str]] = set()
            for raw in records:
                if not isinstance(raw, dict):
                    raise ValueError("Invalid travel matrix entry")
                if raw.get("destination_id") != request.destination_id:
                    raise ValueError("Cross-destination matrix entry")
                from_id, to_id, mode = (raw["from_poi_id"], raw["to_poi_id"], raw["mode"])
                if not isinstance(from_id, str) or not isinstance(to_id, str):
                    raise ValueError("Invalid matrix POI ID")
                if not from_id.startswith(request.destination_id + ":poi:") or not to_id.startswith(
                    request.destination_id + ":poi:"
                ):
                    raise ValueError("Cross-destination matrix POI")
                if mode not in PROFILES or from_id == to_id:
                    raise ValueError("Invalid matrix route")
                route_key = (from_id, to_id, mode)
                if route_key in seen:
                    raise ValueError("Duplicate travel matrix route")
                seen.add(route_key)
                index[route_key] = raw
            self._matrix_indexes[cache_key] = index
            if len(self._matrix_indexes) > 8:
                self._matrix_indexes.pop(next(iter(self._matrix_indexes)))
            return index
        except (OSError, KeyError, TypeError, ValueError, ValidationError):
            raise ToolError("invalid_data", "travel_matrix") from None

    def _matrix_entry(self, request: TravelTimeRequest, now: datetime) -> TravelTimeOutput | None:
        try:
            index = self._load_matrix_index(request)
            if index is None:
                return None
            selected = index.get((request.from_poi_id, request.to_poi_id, request.mode))
            if selected is None:
                return None
            if selected["source"] != "openrouteservice" or selected.get("source_url") not in {
                ORS_BASE + PROFILES[request.mode],
                ORS_MATRIX_BASE + PROFILES[request.mode],
            }:
                raise ValueError("Unverified travel matrix source")
            calculated_at_raw = selected["calculated_at"]
            if not isinstance(calculated_at_raw, str):
                raise ValueError("Invalid matrix timestamp")
            calculated_at = datetime.fromisoformat(calculated_at_raw)
            if calculated_at.tzinfo is None:
                raise ValueError("Naive matrix timestamp")
            if not calculated_at <= now < calculated_at + CACHE_LIFETIME:
                return None
            distance = selected["distance_m"]
            if not isinstance(distance, (int, float)) or not isfinite(distance):
                raise ValueError("Invalid matrix distance")
            minutes = selected["travel_minutes"]
            source_url = selected["source_url"]
            if (
                isinstance(minutes, bool)
                or not isinstance(minutes, int)
                or not isinstance(source_url, str)
            ):
                raise ValueError("Invalid matrix route values")
            route_coordinates = _parse_matrix_route_coordinates(selected.get("route_coordinates"))
            return TravelTimeOutput(
                destination_id=request.destination_id,
                from_poi_id=request.from_poi_id,
                to_poi_id=request.to_poi_id,
                mode=request.mode,
                minutes=minutes,
                distance_meters=distance,
                source="openrouteservice",
                source_url=HttpUrl(source_url),
                calculated_at=calculated_at,
                cache_at=calculated_at,
                fallback_used=True,
                route_coordinates=route_coordinates,
            )
        except (KeyError, TypeError, ValueError, ValidationError):
            raise ToolError("invalid_data", "travel_matrix") from None
        return None

    def cached_matrix_entry(self, request: TravelTimeRequest) -> TravelTimeOutput | None:
        return self._matrix_entry(request, self._clock())

    async def _call_google_routes(
        self,
        request: TravelTimeRequest,
        origin: PoiRecord,
        target: PoiRecord,
        google_key: str,
        now: datetime,
    ) -> TravelTimeOutput:
        try:
            payload = await self._http.request(
                "POST",
                GOOGLE_ROUTES_URL,
                source="google-routes",
                headers={
                    "Content-Type": "application/json",
                    "X-Goog-Api-Key": google_key,
                    "X-Goog-FieldMask": GOOGLE_FIELD_MASK,
                },
                json={
                    "origin": {
                        "location": {"latLng": {"latitude": origin.lat, "longitude": origin.lon}}
                    },
                    "destination": {
                        "location": {"latLng": {"latitude": target.lat, "longitude": target.lon}}
                    },
                    "travelMode": GOOGLE_TRAVEL_MODES[request.mode],
                },
            )
            routes = payload["routes"]
            if not isinstance(routes, list) or len(routes) != 1 or not isinstance(routes[0], dict):
                raise ValueError("Invalid Google route count")
            route = routes[0]
            duration_raw = route["duration"]
            if not isinstance(duration_raw, str) or not duration_raw.endswith("s"):
                raise ValueError("Invalid Google duration")
            seconds = float(duration_raw[:-1])
            meters = route["distanceMeters"]
            if isinstance(meters, bool) or not isinstance(meters, (int, float)):
                raise ValueError("Invalid Google distance")
            if not isfinite(seconds) or not isfinite(meters) or seconds <= 0 or meters < 0:
                raise ValueError("Invalid Google route range")
            polyline_obj = route.get("polyline")
            encoded = (
                polyline_obj.get("encodedPolyline") if isinstance(polyline_obj, dict) else None
            )
            route_coordinates = decode_polyline5(encoded)
            return TravelTimeOutput(
                destination_id=request.destination_id,
                from_poi_id=request.from_poi_id,
                to_poi_id=request.to_poi_id,
                mode=request.mode,
                minutes=ceil(seconds / 60),
                distance_meters=float(meters),
                source="google-routes",
                source_url=HttpUrl(GOOGLE_ROUTES_URL),
                calculated_at=now,
                route_coordinates=route_coordinates,
            )
        except ToolError as error:
            if error.code in {"timeout", "unavailable"}:
                raise ToolError("unavailable", "google-routes", retryable=error.retryable) from None
            raise
        except (KeyError, TypeError, ValueError, ValidationError, OverflowError):
            raise ToolError("invalid_data", "google-routes") from None

    async def _call_openrouteservice(
        self,
        request: TravelTimeRequest,
        origin: PoiRecord,
        target: PoiRecord,
        api_key: str,
        now: datetime,
    ) -> TravelTimeOutput:
        url = ORS_BASE + PROFILES[request.mode]
        try:
            payload = await self._http.request(
                "POST",
                url,
                source="openrouteservice",
                headers={"Authorization": api_key, "Content-Type": "application/json"},
                json={
                    "coordinates": [[origin.lon, origin.lat], [target.lon, target.lat]],
                    "instructions": False,
                },
            )
            routes = payload["routes"]
            if not isinstance(routes, list) or len(routes) != 1:
                raise ValueError("Invalid route count")
            summary = routes[0]["summary"]
            seconds = summary["duration"]
            meters = summary["distance"]
            if any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                for value in (seconds, meters)
            ):
                raise ValueError("Invalid route values")
            if not isfinite(seconds) or not isfinite(meters) or seconds <= 0 or meters < 0:
                raise ValueError("Invalid route range")
            route_coordinates = decode_polyline5(routes[0].get("geometry"))
            return TravelTimeOutput(
                destination_id=request.destination_id,
                from_poi_id=request.from_poi_id,
                to_poi_id=request.to_poi_id,
                mode=request.mode,
                minutes=ceil(seconds / 60),
                distance_meters=meters,
                source="openrouteservice",
                source_url=HttpUrl(url),
                calculated_at=now,
                route_coordinates=route_coordinates,
            )
        except ToolError as error:
            if error.code in {"timeout", "unavailable"}:
                raise ToolError(
                    "unavailable", "openrouteservice", retryable=error.retryable
                ) from None
            raise
        except (KeyError, TypeError, ValueError, ValidationError, OverflowError):
            raise ToolError("invalid_data", "openrouteservice") from None

    async def __call__(
        self, request: TravelTimeRequest, *, refresh: bool = False
    ) -> TravelTimeOutput:
        origin = require_poi(self._destinations, request.destination_id, request.from_poi_id)
        target = require_poi(self._destinations, request.destination_id, request.to_poi_id)
        if origin.poi_id == target.poi_id:
            raise ToolError("invalid_data", "get_travel_time")
        now = self._clock()
        key = (
            request.destination_id,
            self._destinations.get(request.destination_id).data_version,
            request.from_poi_id,
            request.to_poi_id,
            request.mode,
        )
        cached = self._cache.get(key)
        if cached is not None:
            if not self._is_fresh(cached, now):
                self._cache.pop(key, None)
            elif not refresh:
                self._cache.pop(key, None)
                self._cache[key] = cached
                return cached.model_copy(update={"cache_at": cached.calculated_at})

        matrix = None if refresh else self._matrix_entry(request, now)
        google_key = self._google_key_provider()
        ors_key = self._key_provider()
        last_error: ToolError | None = None

        if google_key:
            try:
                result = await self._call_google_routes(request, origin, target, google_key, now)
                self._store_cache(key, result, now)
                return result
            except ToolError as error:
                last_error = error

        if ors_key:
            try:
                result = await self._call_openrouteservice(request, origin, target, ors_key, now)
                self._store_cache(key, result, now)
                return result
            except ToolError as error:
                last_error = error

        if matrix is not None:
            return matrix
        if last_error is not None:
            raise last_error
        raise RoutingUnavailableError()
