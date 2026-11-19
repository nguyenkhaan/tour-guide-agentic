import re
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any, Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import Field, ValidationError, model_validator

from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import TravelMode

OUTDOOR_TAGS = frozenset(
    {"nature", "waterfall", "beach", "lake", "park", "garden", "hiking", "island"}
)
TOOL_MODE: dict[TravelMode, Literal["walking", "driving"]] = {
    "foot-walking": "walking",
    "driving-car": "driving",
}


def to_local_time(value: time, zone: ZoneInfo, on: date) -> time:
    """Model times may carry an offset (e.g. "08:30+07:00", "08:00:00Z"); slots use naive local time.

    When the model outputs UTC Z (e.g. "08:00:00Z") via RFC 3339 format: "time",
    it intends 08:00 local wall-clock time. Do not shift it by +7h.
    """
    if value.tzinfo is None or value.utcoffset() == timedelta(0):
        return value.replace(tzinfo=None)
    return datetime.combine(on, value).astimezone(zone).time().replace(tzinfo=None)


@lru_cache(maxsize=8)
def read_restrictions(
    registry: DestinationRegistry, destination_id: str
) -> tuple[dict[str, Any], ...]:
    try:
        path = registry.data_path(destination_id, "restrictions_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        records = document.get("restrictions") or []
    except (OSError, ValueError, AttributeError, yaml.YAMLError):
        raise ToolError("invalid_data", "restrictions") from None
    return tuple(record for record in records if isinstance(record, dict))


class PoiRecord(PoiSummary):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

    @model_validator(mode="before")
    @classmethod
    def hide_unverified_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        data = value.copy()
        if data.get("opening_hours_status") != "verified" or data.get("opening_hours") is None:
            data["opening_hours"] = None
            data["opening_hours_status"] = "unverified"
        if data.get("price_status") != "verified" or data.get("ticket_price_vnd") is None:
            data["ticket_price_vnd"] = None
            data["price_status"] = "unverified"
        return data


def read_pois(destinations: DestinationRegistry, destination_id: str) -> tuple[PoiRecord, ...]:
    try:
        items = tuple(
            PoiRecord.model_validate({field: record.get(field) for field in PoiRecord.model_fields})
            for record in destinations.list_pois(destination_id)
        )
        ids = [item.poi_id for item in items]
        if len(ids) != len(set(ids)) or any(
            item.destination_id != destination_id
            or re.fullmatch(re.escape(destination_id) + r":poi:[a-zA-Z0-9_-]+", item.poi_id) is None
            for item in items
        ):
            raise ValueError("Invalid POI namespace")
        return items
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, ValidationError):
        raise ToolError("invalid_data", "poi_catalog") from None


def require_poi(destinations: DestinationRegistry, destination_id: str, poi_id: str) -> PoiRecord:
    if not poi_id.startswith(destination_id + ":poi:"):
        raise ToolError("not_found", "get_poi")
    for item in read_pois(destinations, destination_id):
        if item.poi_id == poi_id:
            return item
    raise ToolError("not_found", "get_poi")
