from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from types import MappingProxyType

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError

from src.agentic.tools.check_restricted_area.contract import (
    RestrictedAreaMatch,
    RestrictedAreaOutput,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import require_poi
from src.services.destination_registry import DestinationRegistry
from src.shared.destination_dto import DestinationId


class _Restriction(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False, frozen=True)
    area_id: str
    destination_id: DestinationId
    name: str | None = None
    type: str | None = None
    status: str
    area_kind: str | None = None
    warning_level: str | None = None
    warning_description: str | None = None
    published_at: datetime | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    geometry_type: str
    geometry_scope: str
    center: "_Point | None" = None
    radius_meters: float | None = None
    polygon: tuple["_Point", ...] | None = None
    geometry_source: HttpUrl | None = None
    source_url: HttpUrl
    source_evidence_type: str | None = None
    source_review_status: str | None = None


class _Point(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class _SourceReview(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)
    destination_id: DestinationId
    url: HttpUrl
    status: str
    reviewer: str | None = None


def _file_stamp(path: Path) -> tuple[Path, int, int, int]:
    path = path.resolve()
    stamp = path.stat()
    return path, stamp.st_mtime_ns, stamp.st_ctime_ns, stamp.st_size


@lru_cache(maxsize=32)
def _load_restrictions(
    destination_id: str, path: Path, modified_ns: int, changed_ns: int, size: int
) -> tuple[_Restriction, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["restrictions"]
    if not isinstance(raw, list):
        raise ValueError("Invalid restrictions")
    areas = tuple(_Restriction.model_validate(record) for record in raw)
    ids = [area.area_id for area in areas]
    if len(ids) != len(set(ids)) or any(
        area.destination_id != destination_id
        or not area.area_id.startswith(destination_id + ":hazard:")
        for area in areas
    ):
        raise ValueError("Invalid restriction namespace")
    return areas


@lru_cache(maxsize=32)
def _load_source_reviews(
    destination_id: str, path: Path, modified_ns: int, changed_ns: int, size: int
) -> Mapping[str, _SourceReview]:
    inventory = yaml.safe_load(path.read_text(encoding="utf-8"))["sources"]
    if not isinstance(inventory, list):
        raise ValueError("Invalid source inventory")
    reviews = {}
    for record in inventory:
        review = _SourceReview.model_validate(record)
        if review.destination_id == destination_id:
            reviews[str(review.url)] = review
    return MappingProxyType(reviews)


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    delta_lat = radians(lat2 - lat1)
    delta_lon = radians(lon2 - lon1)
    arc = (
        sin(delta_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(delta_lon / 2) ** 2
    )
    return 12742000.0 * asin(sqrt(min(1.0, arc)))


def _contains(area: _Restriction, lat: float, lon: float) -> bool:
    if area.geometry_type == "circle":
        if area.center is None or area.radius_meters is None or area.radius_meters <= 0:
            return False
        return _haversine_meters(lat, lon, area.center.lat, area.center.lon) <= area.radius_meters
    if area.geometry_type == "polygon":
        vertices = area.polygon
        if vertices is None or len(vertices) < 3:
            return False
        inside = False
        previous = vertices[-1]
        for vertex in vertices:
            if (vertex.lat > lat) != (previous.lat > lat):
                crossing = (previous.lon - vertex.lon) * (lat - vertex.lat) / (
                    previous.lat - vertex.lat
                ) + vertex.lon
                if lon < crossing:
                    inside = not inside
            previous = vertex
        return inside
    return False


def _distance_to_segment_meters(lat: float, lon: float, a: _Point, b: _Point) -> float:
    cos_lat = cos(radians(lat))
    ax, ay = (a.lon - lon) * cos_lat, a.lat - lat
    bx, by = (b.lon - lon) * cos_lat, b.lat - lat
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 0:
        return _haversine_meters(lat, lon, a.lat, a.lon)
    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / denom))
    proj_lat = a.lat + t * (b.lat - a.lat)
    proj_lon = a.lon + t * (b.lon - a.lon)
    return _haversine_meters(lat, lon, proj_lat, proj_lon)


def _distance_to_area_meters(area: _Restriction, lat: float, lon: float) -> float | None:
    if _contains(area, lat, lon):
        return 0.0
    if area.geometry_type == "circle":
        if area.center is None or area.radius_meters is None or area.radius_meters <= 0:
            return None
        return max(
            0.0, _haversine_meters(lat, lon, area.center.lat, area.center.lon) - area.radius_meters
        )
    if area.geometry_type == "polygon" and area.polygon and len(area.polygon) >= 3:
        vertices = area.polygon
        return min(
            _distance_to_segment_meters(lat, lon, vertices[i - 1], vertices[i])
            for i in range(len(vertices))
        )
    return None


class CheckRestrictedAreaTool:
    def __init__(
        self, destinations: DestinationRegistry, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._destinations = destinations
        self._clock = clock or (lambda: datetime.now(UTC))

    def list_active_areas(self, destination_id: str) -> tuple[_Restriction, ...]:
        now = self._clock()
        try:
            path = self._destinations.data_path(destination_id, "restrictions_path")
            areas = _load_restrictions(destination_id, *_file_stamp(path))
        except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError, ValidationError):
            raise ToolError("invalid_data", "check_restricted_area") from None

        active_candidates = [
            area
            for area in areas
            if area.status == "active"
            and area.area_kind == "active_restriction"
            and area.geometry_scope == "hazard_boundary"
        ]
        if not active_candidates:
            return ()
        try:
            path = self._destinations.data_path(destination_id, "sources_path")
            reviews = _load_source_reviews(destination_id, *_file_stamp(path))
        except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError, ValidationError):
            raise ToolError("invalid_data", "check_restricted_area") from None

        effective: list[_Restriction] = []
        for area in active_candidates:
            published_at = area.published_at
            effective_from = area.effective_from
            effective_until = area.effective_until
            if (
                area.source_evidence_type != "official_warning"
                or area.source_review_status != "approved"
                or area.geometry_source is None
                or published_at is None
                or effective_from is None
                or effective_until is None
                or any(
                    value.tzinfo is None
                    for value in (published_at, effective_from, effective_until)
                )
            ):
                continue
            if not (published_at <= now and effective_from <= now < effective_until):
                continue
            if any(
                (reviews.get(str(url)) is None)
                or reviews[str(url)].status != "approved"
                or not reviews[str(url)].reviewer
                for url in (area.source_url, area.geometry_source)
            ):
                continue
            if area.geometry_type == "circle":
                if area.center is None or area.radius_meters is None or area.radius_meters <= 0:
                    continue
            elif area.geometry_type == "polygon":
                if area.polygon is None or len(area.polygon) < 3:
                    continue
            else:
                continue
            effective.append(area)
        return tuple(effective)

    def list_nearby_active_areas(
        self,
        destination_id: str,
        poi_id: str,
        radius_m: float = 50.0,
    ) -> tuple[tuple[_Restriction, float], ...]:
        poi = require_poi(self._destinations, destination_id, poi_id)
        nearby: list[tuple[_Restriction, float]] = []
        for area in self.list_active_areas(destination_id):
            distance = _distance_to_area_meters(area, poi.lat, poi.lon)
            if distance is not None and distance <= radius_m:
                nearby.append((area, round(distance, 1)))
        nearby.sort(key=lambda item: item[1])
        return tuple(nearby)

    async def __call__(self, destination_id: str, poi_id: str) -> RestrictedAreaOutput:
        poi = require_poi(self._destinations, destination_id, poi_id)
        now = self._clock()
        matches: list[RestrictedAreaMatch] = []
        for area in self.list_active_areas(destination_id):
            if not _contains(area, poi.lat, poi.lon):
                continue
            matches.append(
                RestrictedAreaMatch(
                    area_id=area.area_id,
                    status="active",
                    warning_level=area.warning_level,
                    source_url=area.source_url,
                    effective_until=area.effective_until,
                )
            )
        return RestrictedAreaOutput(
            destination_id=destination_id,
            poi_id=poi_id,
            status="active" if matches else "unknown",
            checked_at=now,
            matched_areas=tuple(matches),
        )
