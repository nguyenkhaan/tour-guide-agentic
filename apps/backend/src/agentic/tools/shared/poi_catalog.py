import re

import yaml
from pydantic import Field, ValidationError, model_validator

from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.contract import ToolError
from src.services.destination_registry import DestinationRegistry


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
        path = destinations.data_path(destination_id, "poi_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        records = document["pois"]
        if not isinstance(records, list):
            raise ValueError("Invalid POI dataset")
        items = tuple(PoiRecord.model_validate(record) for record in records)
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
