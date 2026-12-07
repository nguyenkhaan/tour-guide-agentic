import math
import re
from collections.abc import Mapping
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    LODGING_ROLES,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationStatus,
    ValidationSummary,
    Violation,
)
from src.shared.trip_profile_dto import TripPace, TripProfile

DEFAULT_TIMEZONE = "Asia/Ho_Chi_Minh"
MINUTES_PER_DAY = 24 * 60
SECONDS_PER_HOUR = 3600
HEAVY_RAIN_WINDOW_HOURS = 3
HEAVY_RAIN_THRESHOLD_MM = 10.0
MAX_OUTDOOR_MINUTES_IN_HAZARD_WEATHER = 120
THUNDERSTORM_WMO_CODES = frozenset({95, 96, 99})
EARTH_RADIUS_METERS = 6_371_000.0

PACE_MAX_ACTIVITY_MINUTES: dict[TripPace, int] = {
    "relaxed": 360,
    "moderate": 480,
    "packed": 600,
}

PACE_MAX_WALKING_METERS: dict[TripPace, int] = {
    "relaxed": 4000,
    "moderate": 7000,
    "packed": 10000,
}

_OSM_WEEKDAYS: dict[str, int] = {
    "mo": 0,
    "tu": 1,
    "we": 2,
    "th": 3,
    "fr": 4,
    "sa": 5,
    "su": 6,
}
_WEEKDAY_SEGMENT_RE = re.compile(
    r"^(mo|tu|we|th|fr|sa|su)(?:-(mo|tu|we|th|fr|sa|su))?$",
    re.IGNORECASE,
)
_TIME_RANGE_RE = re.compile(r"^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$")
_POI_SUFFIX_RE = re.compile(r"^[a-zA-Z0-9_-]+$")
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _time_to_seconds(value: time) -> int:
    return value.hour * 3600 + value.minute * 60 + value.second


def _slot_duration_minutes(slot: SlotDTO) -> int:
    start_sec = _time_to_seconds(slot.start_time)
    end_sec = _time_to_seconds(slot.end_time)
    if end_sec <= start_sec:
        return 0
    return (end_sec - start_sec) // 60


def _parse_weekday_spec(spec: str) -> list[int] | None:
    days: list[int] = []
    for segment in spec.split(","):
        if not segment:
            return None
        match = _WEEKDAY_SEGMENT_RE.fullmatch(segment)
        if match is None:
            return None
        start_day = _OSM_WEEKDAYS[match.group(1).lower()]
        end_token = match.group(2)
        if end_token is None:
            if start_day not in days:
                days.append(start_day)
            continue
        end_day = _OSM_WEEKDAYS[end_token.lower()]
        if start_day <= end_day:
            span = list(range(start_day, end_day + 1))
        else:
            span = list(range(start_day, 7)) + list(range(0, end_day + 1))
        for day in span:
            if day not in days:
                days.append(day)
    return days if days else None


def _parse_time_ranges(spec: str) -> list[tuple[int, int]] | None:
    ranges: list[tuple[int, int]] = []
    for part in spec.split(","):
        if not part:
            return None
        match = _TIME_RANGE_RE.fullmatch(part)
        if match is None:
            return None
        start_h, start_m, end_h, end_m = (int(group) for group in match.groups())
        if not (0 <= start_h <= 23 and 0 <= start_m <= 59):
            return None
        if not ((0 <= end_h <= 23 and 0 <= end_m <= 59) or (end_h == 24 and end_m == 0)):
            return None
        start_min = start_h * 60 + start_m
        end_min = end_h * 60 + end_m
        if start_min == end_min:
            return None
        ranges.append((start_min, end_min))
    return ranges if ranges else None


def parse_opening_hours(raw: str) -> dict[int, list[tuple[int, int]]] | None:
    """Parse common OSM opening_hours expressions into weekday -> minute intervals."""
    stripped = raw.strip()
    if not stripped:
        return None
    if stripped == "24/7":
        return {day: [(0, MINUTES_PER_DAY)] for day in range(7)}

    schedule: dict[int, list[tuple[int, int]]] = {day: [] for day in range(7)}
    parsed_any_rule = False

    for clause in stripped.split(";"):
        normalized = re.sub(r"\s*([-,])\s*", r"\1", clause.strip())
        if not normalized:
            continue

        parts = normalized.split(None, 1)
        if len(parts) == 1:
            token = parts[0]
            if token.lower() in {"off", "closed"}:
                for day in range(7):
                    schedule[day] = []
                parsed_any_rule = True
                continue
            time_ranges = _parse_time_ranges(token)
            if time_ranges is None:
                return None
            days = list(range(7))
        else:
            day_spec, time_spec = parts
            if day_spec.lower() in {"ph", "sh"}:
                # Public/school holiday overrides do not invalidate regular weekday parsing.
                continue
            parsed_days = _parse_weekday_spec(day_spec)
            if parsed_days is None:
                return None
            days = parsed_days
            if time_spec.lower() in {"off", "closed"}:
                for day in days:
                    schedule[day] = []
                parsed_any_rule = True
                continue
            time_ranges = _parse_time_ranges(time_spec)
            if time_ranges is None:
                return None

        for day in days:
            schedule[day] = []
        for day in days:
            for start_min, end_min in time_ranges:
                if end_min > start_min:
                    schedule[day].append((start_min, end_min))
                else:
                    schedule[day].append((start_min, MINUTES_PER_DAY))
                    schedule[(day + 1) % 7].append((0, end_min))
        parsed_any_rule = True

    return schedule if parsed_any_rule else None


def is_within_opening_hours(
    opening_hours: str,
    day_date: date,
    start_time: time,
    end_time: time,
) -> bool | None:
    """Return True/False if opening_hours can be evaluated, or None if unparseable."""
    schedule = parse_opening_hours(opening_hours)
    if schedule is None:
        return None
    start_sec = _time_to_seconds(start_time)
    end_sec = _time_to_seconds(end_time)
    if end_sec < start_sec:
        return False
    intervals = schedule[day_date.weekday()]
    return any(
        open_min * 60 <= start_sec and end_sec <= close_min * 60
        for open_min, close_min in intervals
    )


def _slot_overlapping_hours(start_time: time, end_time: time) -> list[int]:
    start_sec = _time_to_seconds(start_time)
    end_sec = _time_to_seconds(end_time)
    if end_sec <= start_sec:
        return []
    return [
        hour
        for hour in range(24)
        if start_sec < (hour + 1) * SECONDS_PER_HOUR and end_sec > hour * SECONDS_PER_HOUR
    ]


def max_3h_window_precipitation(
    forecast: WeatherForecastOutput,
    start_time: time,
    end_time: time,
) -> float:
    """Compute the maximum precipitation across any 3-hour window overlapping the slot."""
    overlapping_hours = _slot_overlapping_hours(start_time, end_time)
    if len(overlapping_hours) < HEAVY_RAIN_WINDOW_HOURS:
        return 0.0
    precip_by_hour = {hour.time.hour: hour.precipitation_mm for hour in forecast.hours}
    max_sum = 0.0
    for idx in range(len(overlapping_hours) - HEAVY_RAIN_WINDOW_HOURS + 1):
        window_hours = overlapping_hours[idx : idx + HEAVY_RAIN_WINDOW_HOURS]
        window_sum = math.fsum(precip_by_hour.get(hour, 0.0) for hour in window_hours)
        if window_sum > max_sum:
            max_sum = window_sum
    return max_sum


def has_thunderstorm_during_slot(
    forecast: WeatherForecastOutput,
    start_time: time,
    end_time: time,
) -> bool:
    """Return True if any hour overlapping the slot carries thunderstorm WMO code 95/96/99."""
    overlapping_hours = set(_slot_overlapping_hours(start_time, end_time))
    if not overlapping_hours:
        return False
    return any(
        hour.time.hour in overlapping_hours and hour.weather_code in THUNDERSTORM_WMO_CODES
        for hour in forecast.hours
    )


def _resolve_timezone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo(DEFAULT_TIMEZONE)


def _parse_effective_bound(
    value: Any,
    *,
    is_end: bool,
    tz: ZoneInfo,
) -> tuple[bool, datetime | None]:
    if value is None:
        return True, None
    if isinstance(value, datetime):
        return True, value if value.tzinfo is not None else value.replace(tzinfo=tz)
    if isinstance(value, date):
        bound_time = time(23, 59, 59, 999999) if is_end else time(0, 0, 0)
        return True, datetime.combine(value, bound_time, tzinfo=tz)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return True, None
        if _DATE_ONLY_RE.fullmatch(raw):
            try:
                parsed_date = date.fromisoformat(raw)
            except ValueError:
                return False, None
            bound_time = time(23, 59, 59, 999999) if is_end else time(0, 0, 0)
            return True, datetime.combine(parsed_date, bound_time, tzinfo=tz)
        try:
            parsed_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return False, None
        return True, parsed_dt if parsed_dt.tzinfo is not None else parsed_dt.replace(tzinfo=tz)
    return False, None


def is_restriction_effective_at(
    restriction: Mapping[str, Any],
    day_date: date,
    start_time: time,
    end_time: time,
    tz_name: str = DEFAULT_TIMEZONE,
) -> bool:
    """Check whether a restriction record is effective during the given slot window."""
    tz = _resolve_timezone(tz_name)
    from_ok, effective_from = _parse_effective_bound(
        restriction.get("effective_from"),
        is_end=False,
        tz=tz,
    )
    until_ok, effective_until = _parse_effective_bound(
        restriction.get("effective_until"),
        is_end=True,
        tz=tz,
    )
    if not from_ok or not until_ok:
        return False
    if (
        effective_from is not None
        and effective_until is not None
        and effective_from > effective_until
    ):
        return False

    slot_start = datetime.combine(day_date, start_time, tzinfo=tz)
    slot_end = datetime.combine(day_date, end_time, tzinfo=tz)
    if slot_end <= slot_start:
        if effective_from is not None and slot_start < effective_from:
            return False
        if effective_until is not None and slot_start > effective_until:
            return False
        return True

    if effective_from is not None and slot_end <= effective_from:
        return False
    if effective_until is not None and slot_start >= effective_until:
        return False
    return True


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2
    )
    return EARTH_RADIUS_METERS * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _point_in_polygon(lat: float, lon: float, ring: list[tuple[float, float]]) -> bool:
    if len(ring) < 3:
        return False
    inside = False
    j = len(ring) - 1
    for i, (lat_i, lon_i) in enumerate(ring):
        lat_j, lon_j = ring[j]
        if (lon_i > lon) != (lon_j > lon):
            slope = (lat_j - lat_i) / (lon_j - lon_i)
            intersect_lat = lat_i + slope * (lon - lon_i)
            if lat < intersect_lat:
                inside = not inside
        j = i
    return inside


def _extract_lat_lon(raw: Any) -> tuple[float, float] | None:
    if not isinstance(raw, Mapping):
        return None
    lat = raw.get("lat")
    lon = raw.get("lon", raw.get("lng"))
    if isinstance(lat, bool) or isinstance(lon, bool):
        return None
    if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
        if math.isfinite(lat) and math.isfinite(lon):
            return float(lat), float(lon)
    return None


def _extract_polygon_ring(restriction: Mapping[str, Any]) -> list[tuple[float, float]] | None:
    raw_polygon = restriction.get("polygon")
    if isinstance(raw_polygon, list):
        ring: list[tuple[float, float]] = []
        for point in raw_polygon:
            coords = _extract_lat_lon(point)
            if coords is not None:
                ring.append(coords)
            elif (
                isinstance(point, (list, tuple))
                and len(point) >= 2
                and isinstance(point[0], (int, float))
                and isinstance(point[1], (int, float))
                and not isinstance(point[0], bool)
                and not isinstance(point[1], bool)
            ):
                ring.append((float(point[0]), float(point[1])))
        if len(ring) >= 3:
            return ring

    geometry = restriction.get("geometry")
    if isinstance(geometry, Mapping) and str(geometry.get("type", "")).lower() == "polygon":
        coordinates = geometry.get("coordinates")
        if isinstance(coordinates, list) and coordinates and isinstance(coordinates[0], list):
            ring = []
            for pair in coordinates[0]:
                if (
                    isinstance(pair, (list, tuple))
                    and len(pair) >= 2
                    and isinstance(pair[0], (int, float))
                    and isinstance(pair[1], (int, float))
                    and not isinstance(pair[0], bool)
                    and not isinstance(pair[1], bool)
                ):
                    # GeoJSON coordinates follow [lon, lat].
                    ring.append((float(pair[1]), float(pair[0])))
            if len(ring) >= 3:
                return ring
    return None


class ItineraryValidator:
    """Deterministic validator checking schedule, hours, pace, walking, budget, weather, restrictions, and isolation."""

    def __init__(
        self,
        restrictions: list[dict[str, Any]] | None = None,
        weather_forecasts: dict[date, WeatherForecastOutput] | None = None,
        *,
        poi_locations: Mapping[str, tuple[float, float]] | None = None,
        destination_registry: DestinationRegistry | None = None,
    ) -> None:
        self._restrictions = list(restrictions) if restrictions is not None else []
        self._weather_forecasts = dict(weather_forecasts) if weather_forecasts is not None else {}
        self._poi_locations: dict[str, tuple[float, float]] = (
            dict(poi_locations) if poi_locations is not None else {}
        )
        self._destination_registry = destination_registry
        self._loaded_poi_destinations: set[str] = set()

    def _get_destination_timezone(self, destination_id: str) -> str:
        registry = self._get_registry()
        if registry is None:
            return DEFAULT_TIMEZONE
        try:
            return registry.get(destination_id).timezone
        except ValueError:
            return DEFAULT_TIMEZONE

    def _get_registry(self) -> DestinationRegistry | None:
        if self._destination_registry is None:
            try:
                self._destination_registry = DestinationRegistry()
            except ValueError:
                return None
        return self._destination_registry

    def _get_poi_coordinates(self, destination_id: str, poi_id: str) -> tuple[float, float] | None:
        if poi_id in self._poi_locations:
            return self._poi_locations[poi_id]
        if destination_id in self._loaded_poi_destinations:
            return None
        self._loaded_poi_destinations.add(destination_id)

        registry = self._get_registry()
        if registry is None:
            return None
        try:
            raw_pois = registry.list_pois(destination_id)
        except (OSError, ValueError, yaml.YAMLError):
            return None
        for entry in raw_pois:
            if not isinstance(entry, Mapping):
                continue
            entry_poi_id = entry.get("poi_id")
            coords = _extract_lat_lon(entry)
            if (
                isinstance(entry_poi_id, str)
                and coords is not None
                and entry_poi_id not in self._poi_locations
            ):
                self._poi_locations[entry_poi_id] = coords
        return self._poi_locations.get(poi_id)

    def _is_valid_poi_namespace(self, destination_id: str, poi_id: str) -> bool:
        expected_prefix = f"{destination_id}:poi:"
        if not poi_id.startswith(expected_prefix):
            return False
        suffix = poi_id[len(expected_prefix) :]
        return bool(_POI_SUFFIX_RE.fullmatch(suffix))

    def _restriction_matches_slot(
        self,
        restriction: Mapping[str, Any],
        destination_id: str,
        slot: SlotDTO,
    ) -> bool:
        if restriction.get("poi_id") == slot.poi_id or restriction.get("area_id") == slot.poi_id:
            return True

        for key in ("poi_ids", "affected_poi_ids"):
            raw_ids = restriction.get(key)
            if isinstance(raw_ids, (list, tuple, set, frozenset)) and slot.poi_id in raw_ids:
                return True

        # Per D-11, never turn a landmark_pin without verified boundaries into a geofence.
        if restriction.get("geometry_scope") == "landmark_pin":
            return False

        polygon_ring = _extract_polygon_ring(restriction)
        center = _extract_lat_lon(restriction.get("center"))
        radius = restriction.get("radius_meters")
        if center is None and isinstance(restriction.get("geometry"), Mapping):
            geometry = restriction["geometry"]
            center = _extract_lat_lon(geometry.get("center"))
            if radius is None:
                radius = geometry.get("radius_meters")

        has_circle = (
            center is not None
            and isinstance(radius, (int, float))
            and not isinstance(radius, bool)
            and radius > 0
        )
        if polygon_ring is None and not has_circle:
            return False

        poi_coords = self._get_poi_coordinates(destination_id, slot.poi_id)
        if poi_coords is None:
            return False
        poi_lat, poi_lon = poi_coords

        if polygon_ring is not None and _point_in_polygon(poi_lat, poi_lon, polygon_ring):
            return True
        if has_circle and center is not None and isinstance(radius, (int, float)):
            return _haversine_meters(poi_lat, poi_lon, center[0], center[1]) <= float(radius)
        return False

    def _validate_slot_isolation(
        self,
        itinerary_destination_id: str,
        slot: SlotDTO,
    ) -> list[Violation]:
        violations: list[Violation] = []
        if slot.destination_id != itinerary_destination_id:
            violations.append(
                Violation(
                    rule="destination_mismatch",
                    severity="error",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Slot '{slot.slot_id}' has destination_id '{slot.destination_id}', "
                        f"which does not match itinerary destination_id '{itinerary_destination_id}'."
                    ),
                    suggestion=f"Replace or remove slot '{slot.slot_id}' so all slots belong to '{itinerary_destination_id}'.",
                )
            )
        if not self._is_valid_poi_namespace(itinerary_destination_id, slot.poi_id):
            violations.append(
                Violation(
                    rule="poi_namespace_invalid",
                    severity="error",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Slot '{slot.slot_id}' has poi_id '{slot.poi_id}' outside required "
                        f"namespace '{itinerary_destination_id}:poi:<id>'."
                    ),
                    suggestion=f"Use a valid POI identifier starting with '{itinerary_destination_id}:poi:'.",
                )
            )
        return violations

    def _validate_slot_opening_hours(self, day_date: date, slot: SlotDTO) -> list[Violation]:
        if (
            slot.opening_hours is None
            or not slot.opening_hours.strip()
            or slot.opening_hours_status == "unverified"
        ):
            return [
                Violation(
                    rule="opening_hours_unverified",
                    severity="warning",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Opening hours for '{slot.poi_id}' in slot '{slot.slot_id}' are unverified; "
                        "cannot confirm the venue is open."
                    ),
                    suggestion="Verify opening hours directly with the venue before arrival.",
                )
            ]

        within_hours = is_within_opening_hours(
            slot.opening_hours,
            day_date,
            slot.start_time,
            slot.end_time,
        )
        if within_hours is None:
            return [
                Violation(
                    rule="opening_hours_unverified",
                    severity="warning",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Opening hours '{slot.opening_hours}' for '{slot.poi_id}' in slot "
                        f"'{slot.slot_id}' could not be parsed; venue hours remain unverified."
                    ),
                    suggestion="Confirm opening hours format or check venue schedule manually.",
                )
            ]
        if not within_hours:
            return [
                Violation(
                    rule="outside_opening_hours",
                    severity="error",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Slot '{slot.slot_id}' ({slot.start_time.strftime('%H:%M')}-"
                        f"{slot.end_time.strftime('%H:%M')} on {day_date.isoformat()}) falls outside "
                        f"verified opening hours '{slot.opening_hours}'."
                    ),
                    suggestion="Reschedule this activity within the venue's open hours or pick another POI.",
                )
            ]
        return []

    def _validate_slot_weather(
        self,
        day_date: date,
        forecast: WeatherForecastOutput | None,
        slot: SlotDTO,
    ) -> list[Violation]:
        if forecast is None or not slot.is_outdoor:
            return []
        if _slot_duration_minutes(slot) <= MAX_OUTDOOR_MINUTES_IN_HAZARD_WEATHER:
            return []

        violations: list[Violation] = []
        precip_3h = max_3h_window_precipitation(forecast, slot.start_time, slot.end_time)
        if round(precip_3h, 6) >= HEAVY_RAIN_THRESHOLD_MM:
            violations.append(
                Violation(
                    rule="weather_hazard_rain",
                    severity="error",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Outdoor slot '{slot.slot_id}' exceeds 2 hours during heavy rain "
                        f"({precip_3h:.1f} mm over 3 hours on {day_date.isoformat()})."
                    ),
                    suggestion="Shorten the outdoor slot to 2 hours or less, or swap to an indoor alternative.",
                )
            )
        if has_thunderstorm_during_slot(forecast, slot.start_time, slot.end_time):
            violations.append(
                Violation(
                    rule="weather_hazard_thunderstorm",
                    severity="error",
                    slot_ref=slot.slot_id,
                    message=(
                        f"Outdoor slot '{slot.slot_id}' exceeds 2 hours during forecasted "
                        f"thunderstorm conditions on {day_date.isoformat()}."
                    ),
                    suggestion="Move this outdoor activity to a safer window or replace it with an indoor option.",
                )
            )
        return violations

    def _validate_slot_restrictions(
        self,
        itinerary_destination_id: str,
        day_date: date,
        slot: SlotDTO,
        tz_name: str,
    ) -> list[Violation]:
        violations: list[Violation] = []
        for restriction in self._restrictions:
            restriction_dest = restriction.get("destination_id")
            if restriction_dest is not None and restriction_dest != itinerary_destination_id:
                continue

            status = str(restriction.get("status", "")).strip().lower()
            if status not in {"active", "unknown"}:
                continue

            if not self._restriction_matches_slot(restriction, itinerary_destination_id, slot):
                continue

            area_label = str(
                restriction.get("name") or restriction.get("area_id") or "restricted area"
            )
            if status == "active":
                if not is_restriction_effective_at(
                    restriction,
                    day_date,
                    slot.start_time,
                    slot.end_time,
                    tz_name=tz_name,
                ):
                    continue
                violations.append(
                    Violation(
                        rule="restricted_area_active",
                        severity="error",
                        slot_ref=slot.slot_id,
                        message=(
                            f"Slot '{slot.slot_id}' at '{slot.poi_id}' falls within active "
                            f"restricted area '{area_label}' on {day_date.isoformat()}."
                        ),
                        suggestion="Remove or replace this activity with a safe destination outside the active restriction.",
                    )
                )
            else:
                violations.append(
                    Violation(
                        rule="restricted_area_unknown",
                        severity="warning",
                        slot_ref=slot.slot_id,
                        message=(
                            f"Slot '{slot.slot_id}' at '{slot.poi_id}' intersects '{area_label}' "
                            "with unverified restriction status ('unknown'); safety cannot be confirmed."
                        ),
                        suggestion="Check current local advisories and venue status before visiting.",
                    )
                )
        return violations

    def validate(
        self,
        itinerary: ItineraryDTO,
        trip_profile: TripProfile | None = None,
    ) -> ValidationResult:
        """Deterministically validate an itinerary against timing, hours, pace, routing, budget, weather, restrictions, and isolation rules."""
        violations: list[Violation] = []
        total_cost_vnd = 0
        incomplete_budget_slots: list[str] = []
        total_activity_minutes: dict[int, int] = {}
        total_walking_distance_m: dict[int, int] = {}
        unverified_walking_legs = 0
        tz_name = self._get_destination_timezone(itinerary.destination_id)

        if (
            trip_profile is not None
            and trip_profile.destination_id is not None
            and trip_profile.destination_id != itinerary.destination_id
        ):
            violations.append(
                Violation(
                    rule="destination_mismatch",
                    severity="error",
                    slot_ref=None,
                    message=(
                        f"Itinerary destination_id '{itinerary.destination_id}' does not match "
                        f"trip profile destination_id '{trip_profile.destination_id}'."
                    ),
                    suggestion=f"Align itinerary destination with '{trip_profile.destination_id}'.",
                )
            )

        for day in itinerary.days:
            day_activity_minutes = total_activity_minutes.get(day.day_number, 0)
            day_walking_distance_m = total_walking_distance_m.get(day.day_number, 0)

            raw_forecast = self._weather_forecasts.get(day.date)
            day_forecast: WeatherForecastOutput | None = raw_forecast
            if raw_forecast is not None and raw_forecast.destination_id != itinerary.destination_id:
                violations.append(
                    Violation(
                        rule="destination_mismatch",
                        severity="error",
                        slot_ref=f"day:{day.day_number}",
                        message=(
                            f"Weather forecast for day {day.day_number} ({day.date.isoformat()}) belongs to "
                            f"'{raw_forecast.destination_id}', not '{itinerary.destination_id}'."
                        ),
                        suggestion=f"Provide weather forecast data for '{itinerary.destination_id}'.",
                    )
                )
                day_forecast = None

            max_prev_end_time: time | None = None
            prev_slot: SlotDTO | None = None

            for index, slot in enumerate(day.slots):
                if slot.end_time <= slot.start_time:
                    violations.append(
                        Violation(
                            rule="invalid_time_window",
                            severity="error",
                            slot_ref=slot.slot_id,
                            message=(
                                f"Slot '{slot.slot_id}' ends at {slot.end_time.strftime('%H:%M')}, "
                                f"not after its start at {slot.start_time.strftime('%H:%M')}."
                            ),
                            suggestion="Choose an end time after the start time.",
                        )
                    )
                if index > 0 and prev_slot is not None and max_prev_end_time is not None:
                    if slot.start_time < max_prev_end_time:
                        violations.append(
                            Violation(
                                rule="slot_overlap",
                                severity="error",
                                slot_ref=slot.slot_id,
                                message=(
                                    f"Slot '{slot.slot_id}' starts at {slot.start_time.strftime('%H:%M')}, "
                                    f"overlapping previous activity ending at {max_prev_end_time.strftime('%H:%M')} "
                                    f"on day {day.day_number}."
                                ),
                                suggestion="Adjust slot start/end times so activities do not overlap.",
                            )
                        )
                    elif slot.travel_minutes_from_prev is None:
                        violations.append(
                            Violation(
                                rule="travel_time_unverified",
                                severity="warning",
                                slot_ref=slot.slot_id,
                                message=(
                                    f"Travel time into slot '{slot.slot_id}' on day {day.day_number} "
                                    "is unverified (routing unavailable); it is not assumed to be 0 min."
                                ),
                                suggestion="Fetch routing time before relying on this transition.",
                            )
                        )
                    else:
                        gap_seconds = _time_to_seconds(slot.start_time) - _time_to_seconds(
                            prev_slot.end_time
                        )
                        required_seconds = slot.travel_minutes_from_prev * 60
                        if gap_seconds < required_seconds:
                            violations.append(
                                Violation(
                                    rule="insufficient_travel_time",
                                    severity="error",
                                    slot_ref=slot.slot_id,
                                    message=(
                                        f"Only {gap_seconds // 60} min available before slot '{slot.slot_id}' "
                                        f"on day {day.day_number}, less than required travel time "
                                        f"({slot.travel_minutes_from_prev} min)."
                                    ),
                                    suggestion=(
                                        f"Leave at least {slot.travel_minutes_from_prev} minutes between "
                                        f"'{prev_slot.slot_id}' and '{slot.slot_id}'."
                                    ),
                                )
                            )

                if index > 0 and slot.travel_mode == "driving-car":
                    pass  # A driven leg adds no walking distance.
                elif index > 0:
                    if slot.walking_distance_m_from_prev is None:
                        unverified_walking_legs += 1
                        violations.append(
                            Violation(
                                rule="walking_distance_unverified",
                                severity="warning",
                                slot_ref=slot.slot_id,
                                message=(
                                    f"Walking distance into slot '{slot.slot_id}' on day {day.day_number} "
                                    "is unverified (missing routing distance); distance is not assumed to be 0 m."
                                ),
                                suggestion="Fetch routing distance before confirming walking pace compliance.",
                            )
                        )
                    else:
                        day_walking_distance_m += slot.walking_distance_m_from_prev
                elif slot.walking_distance_m_from_prev is not None:
                    day_walking_distance_m += slot.walking_distance_m_from_prev

                if slot.slot_role not in LODGING_ROLES:
                    day_activity_minutes += _slot_duration_minutes(slot)

                if slot.cost_vnd is not None:
                    total_cost_vnd += slot.cost_vnd
                if slot.cost_vnd is None or slot.price_status == "unverified":
                    incomplete_budget_slots.append(slot.slot_id)

                violations.extend(self._validate_slot_isolation(itinerary.destination_id, slot))
                violations.extend(self._validate_slot_opening_hours(day.date, slot))
                violations.extend(self._validate_slot_weather(day.date, day_forecast, slot))
                violations.extend(
                    self._validate_slot_restrictions(
                        itinerary.destination_id,
                        day.date,
                        slot,
                        tz_name,
                    )
                )

                prev_slot = slot
                if max_prev_end_time is None or slot.end_time > max_prev_end_time:
                    max_prev_end_time = slot.end_time

            total_activity_minutes[day.day_number] = day_activity_minutes
            total_walking_distance_m[day.day_number] = day_walking_distance_m

        if trip_profile is not None and trip_profile.pace is not None:
            pace = trip_profile.pace
            max_minutes = PACE_MAX_ACTIVITY_MINUTES[pace]
            max_meters = PACE_MAX_WALKING_METERS[pace]
            for day_number, minutes in total_activity_minutes.items():
                if minutes > max_minutes:
                    violations.append(
                        Violation(
                            rule="pace_time_exceeded",
                            severity="error",
                            slot_ref=f"day:{day_number}",
                            message=(
                                f"Day {day_number} schedules {minutes} activity minutes, exceeding "
                                f"the '{pace}' pace limit of {max_minutes} minutes."
                            ),
                            suggestion="Drop or shorten activities on this day to fit the selected pace.",
                        )
                    )
            for day_number, meters in total_walking_distance_m.items():
                if meters > max_meters:
                    violations.append(
                        Violation(
                            rule="pace_distance_exceeded",
                            severity="error",
                            slot_ref=f"day:{day_number}",
                            message=(
                                f"Day {day_number} requires {meters} m of walking, exceeding "
                                f"the '{pace}' pace limit of {max_meters} m."
                            ),
                            suggestion="Reorder closer stops or reduce walking legs to stay within pace.",
                        )
                    )

        has_incomplete_budget = bool(incomplete_budget_slots)
        if (
            trip_profile is not None
            and trip_profile.budget_vnd.total is not None
            and total_cost_vnd > trip_profile.budget_vnd.total
        ):
            violations.append(
                Violation(
                    rule="budget_exceeded",
                    severity="error",
                    slot_ref=None,
                    message=(
                        f"Known itinerary cost ({total_cost_vnd:,} VND) exceeds trip budget "
                        f"({trip_profile.budget_vnd.total:,} VND)."
                    ),
                    suggestion="Replace higher-cost activities or increase trip budget.",
                )
            )
        if has_incomplete_budget:
            slot_list = ", ".join(incomplete_budget_slots)
            violations.append(
                Violation(
                    rule="budget_incomplete",
                    severity="warning",
                    slot_ref=None,
                    message=(
                        f"Budget check is incomplete because price data is missing or unverified for "
                        f"slot(s): {slot_list}."
                    ),
                    suggestion="Verify missing ticket/meal prices before assuming total spend fits budget.",
                )
            )

        violations.extend(self._validate_lodging(itinerary, trip_profile))
        has_errors = any(v.severity == "error" for v in violations)
        has_warnings = any(v.severity == "warning" for v in violations)
        status: ValidationStatus = (
            "invalid" if has_errors else ("warning" if has_warnings else "valid")
        )

        return ValidationResult(
            is_valid=not has_errors,
            status=status,
            violations=tuple(violations),
            summary=ValidationSummary(
                total_cost_vnd=total_cost_vnd,
                has_incomplete_budget=has_incomplete_budget,
                total_activity_minutes=total_activity_minutes,
                total_walking_distance_m=total_walking_distance_m,
                unverified_walking_legs=unverified_walking_legs,
            ),
        )

    def _validate_lodging(
        self, itinerary: ItineraryDTO, profile: TripProfile | None
    ) -> list[Violation]:
        registry = self._get_registry()
        try:
            catalog = (
                {item["poi_id"]: item for item in registry.list_pois(itinerary.destination_id)}
                if registry
                else {}
            )
        except ValueError:
            catalog = {}
        violations: list[Violation] = []

        def emit(
            rule: str, message: str, slot: SlotDTO | None = None, *, warning: bool = False
        ) -> None:
            violations.append(
                Violation(
                    rule=rule,
                    severity="warning" if warning else "error",
                    slot_ref=slot.slot_id if slot else None,
                    message=message,
                    suggestion="Confirm lodging policies with the accommodation and adjust the itinerary.",
                )
            )

        hotels: set[str] = set()
        for day in itinerary.days:
            for slot in day.slots:
                metadata = catalog.get(slot.poi_id, {})
                if metadata.get("category") == "accommodation":
                    hotels.add(slot.poi_id)
                if slot.slot_role not in LODGING_ROLES:
                    continue
                if metadata.get("category") != "accommodation":
                    emit(
                        "lodging_poi_category_invalid",
                        "Lodging roles require a catalog accommodation POI.",
                        slot,
                    )
                    continue
                if slot.slot_role == "lodging_luggage_dropoff":
                    emit(
                        "lodging_luggage_dropoff_unverified",
                        "Luggage storage is unverified; confirm availability before arrival.",
                        slot,
                        warning=True,
                    )
                if slot.slot_role in {"lodging_checkin", "lodging_checkout"}:
                    field = (
                        "check_in_time" if slot.slot_role == "lodging_checkin" else "check_out_time"
                    )
                    raw_time = metadata.get(field)
                    try:
                        verified_time = time.fromisoformat(str(raw_time)) if raw_time else None
                    except ValueError:
                        verified_time = None
                    if verified_time is None:
                        emit(
                            "lodging_hours_unverified",
                            "Accommodation check-in or check-out hours are unverified.",
                            slot,
                            warning=True,
                        )
                    elif slot.slot_role == "lodging_checkin" and slot.start_time < verified_time:
                        emit(
                            "lodging_checkin_before_verified_time",
                            f"Check-in must start at or after {verified_time:%H:%M} local time.",
                            slot,
                        )
                    elif slot.slot_role == "lodging_checkout" and slot.end_time > verified_time:
                        emit(
                            "lodging_checkout_after_verified_time",
                            f"Check-out must end by {verified_time:%H:%M} local time.",
                            slot,
                        )

        preference = profile.lodging if profile else None
        duration = (
            (profile.end_date - profile.start_date).days + 1
            if profile and profile.start_date and profile.end_date
            else len(itinerary.days)
        )
        active = preference.mode != "none" if preference else profile is not None and duration >= 2
        if not active:
            return violations
        if not hotels:
            emit("lodging_missing_accommodation", "This trip requires a catalog accommodation.")
        if len(hotels) > 1:
            emit("lodging_inconsistent_accommodation", "All days must use the same accommodation.")
        selected = preference.accommodation_poi_id if preference else None
        if selected and hotels != {selected}:
            emit("lodging_selected_mismatch", "The itinerary must use the selected accommodation.")
        days = {day.day_number: day for day in itinerary.days}
        for day_number in range(1, duration + 1):
            planned_day = days.get(day_number)
            slots = (
                sorted(planned_day.slots, key=lambda slot: slot.start_time) if planned_day else []
            )
            if day_number == 1:
                arrivals = [
                    index
                    for index, slot in enumerate(slots)
                    if slot.poi_id in hotels
                    and slot.slot_role in {"lodging_checkin", "lodging_luggage_dropoff"}
                ]
                if not arrivals:
                    emit(
                        "lodging_missing_arrival", "Day one requires check-in or luggage drop-off."
                    )
                elif preference is None or preference.drop_off_or_checkin_before_sightseeing:
                    activities = [
                        index
                        for index, slot in enumerate(slots)
                        if slot.slot_role in {None, "activity"} and slot.poi_id not in hotels
                    ]
                    if activities and min(arrivals) > min(activities):
                        emit(
                            "lodging_arrival_order_invalid",
                            "Visit the accommodation before sightseeing on day one.",
                            slots[min(arrivals)],
                        )
            if day_number < duration and not (
                slots
                and slots[-1].poi_id in hotels
                and slots[-1].slot_role in {"lodging_return", "lodging_checkin"}
            ):
                emit(
                    "lodging_missing_return",
                    f"Day {day_number} must end with lodging_return or lodging_checkin "
                    "at the accommodation.",
                )
            if day_number > 1 and not (
                slots
                and slots[0].poi_id in hotels
                and slots[0].slot_role in {"lodging_departure", "lodging_checkout"}
            ):
                role = "lodging_checkout" if day_number == duration else "lodging_departure"
                emit(
                    "lodging_missing_departure",
                    f"Day {day_number} should start at the accommodation with {role}.",
                )
            if day_number == duration:
                checkouts = [
                    index
                    for index, slot in enumerate(slots)
                    if slot.poi_id in hotels and slot.slot_role == "lodging_checkout"
                ]
                if not checkouts:
                    emit(
                        "lodging_missing_checkout",
                        f"Day {day_number} requires lodging_checkout at the accommodation.",
                    )
                elif any(
                    slot.slot_role in {"lodging_return", "lodging_departure"}
                    for slot in slots[min(checkouts) + 1 :]
                ):
                    emit(
                        "lodging_return_after_checkout",
                        "Do not return to or depart from the accommodation after check-out.",
                    )
        return violations
