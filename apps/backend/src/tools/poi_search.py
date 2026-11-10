import re
import unicodedata

import yaml
from pydantic import ValidationError

from src.services.destination_registry import DestinationRegistry
from src.tools.contracts import PoiSummary, SearchPoiInput, SearchPoiOutput, ToolError


def normalize(value: str) -> str:
    text = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return "".join(character for character in text if not unicodedata.combining(character))


class PoiSearch:
    def __init__(self, destinations: DestinationRegistry) -> None:
        self._destinations = destinations

    async def __call__(self, request: SearchPoiInput) -> SearchPoiOutput:
        try:
            path = self._destinations.data_path(request.destination_id, "poi_path")
            records = yaml.safe_load(path.read_text(encoding="utf-8"))["pois"]
            if not isinstance(records, list):
                raise ValueError("Invalid POI dataset")
            items = []
            seen = set()
            for record in records:
                poi_id = record["poi_id"]
                if (
                    record["destination_id"] != request.destination_id
                    or not re.fullmatch(
                        re.escape(request.destination_id) + r":poi:[a-zA-Z0-9_-]+", poi_id
                    )
                    or poi_id in seen
                ):
                    raise ValueError("Invalid POI namespace")
                seen.add(poi_id)
                fields = {key: record.get(key) for key in PoiSummary.model_fields}
                if fields["opening_hours_status"] != "verified" or fields["opening_hours"] is None:
                    fields.update(opening_hours=None, opening_hours_status="unverified")
                if fields["price_status"] != "verified" or fields["ticket_price_vnd"] is None:
                    fields.update(ticket_price_vnd=None, price_status="unverified")
                item = PoiSummary.model_validate(fields)
                if request.category and item.category != request.category:
                    continue
                if not set(request.tags).issubset(item.tags):
                    continue
                words = set(
                    re.findall(
                        r"\w+", normalize(" ".join((item.name_vi, item.name_en, *item.tags)))
                    )
                )
                if any(word not in words for word in re.findall(r"\w+", normalize(request.query))):
                    continue
                items.append(item)
            return SearchPoiOutput(
                destination_id=request.destination_id, items=tuple(items[: request.limit])
            )
        except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, ValidationError):
            raise ToolError("invalid_data", "search_poi") from None
