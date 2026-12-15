# Đọc dữ liệu POI theo destination, kiểm namespace và áp dụng các bộ lọc tìm kiếm.
import re
import unicodedata

from src.agentic.tools.search_poi.contract import (
    PoiSummary,
    SearchPoiOutput,
    SearchPoiRequest,
)
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_pois
from src.services.destination_registry import DestinationRegistry


def normalize(value: str) -> str:
    normalized = unicodedata.normalize(
        "NFD",
        value.casefold().replace("đ", "d"),
    )

    return "".join(character for character in normalized if not unicodedata.combining(character))


class PoiSearchTool:
    def __init__(
        self,
        destinations: DestinationRegistry,
    ) -> None:
        self._destinations = destinations

    async def __call__(
        self,
        request: SearchPoiRequest,
    ) -> SearchPoiOutput:
        try:
            items: list[PoiSummary] = []
            seen_ids: set[str] = set()

            for record in read_pois(self._destinations, request.destination_id):
                poi_id = record.poi_id

                if (
                    record.destination_id != request.destination_id
                    or not re.fullmatch(
                        re.escape(request.destination_id) + r":poi:[a-zA-Z0-9_-]+",
                        poi_id,
                    )
                    or poi_id in seen_ids
                ):
                    raise ValueError("Invalid POI namespace")

                seen_ids.add(poi_id)

                fields = record.model_dump(include=set(PoiSummary.model_fields))

                if fields["opening_hours_status"] != "verified" or fields["opening_hours"] is None:
                    fields.update(
                        opening_hours=None,
                        opening_hours_status="unverified",
                    )

                if fields["price_status"] != "verified" or fields["ticket_price_vnd"] is None:
                    fields.update(
                        ticket_price_vnd=None,
                        price_status="unverified",
                    )

                item = PoiSummary.model_validate(fields)

                if request.category and item.category != request.category:
                    continue

                if not set(request.tags).issubset(item.tags):
                    continue

                words = set(
                    re.findall(
                        r"\w+",
                        normalize(
                            " ".join(
                                (
                                    item.name_vi,
                                    item.name_en,
                                    *item.tags,
                                )
                            )
                        ),
                    )
                )

                query_text = f" {normalize(request.query)} "
                destination = self._destinations.get(request.destination_id)
                for name in (destination.name_vi, destination.name_en):
                    query_text = query_text.replace(f" {normalize(name)} ", " ")
                query_words = re.findall(r"\w+", query_text)

                if any(word not in words for word in query_words):
                    continue

                items.append(item)

            return SearchPoiOutput(
                destination_id=request.destination_id,
                items=tuple(items[: request.limit]),
            )
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ):
            raise ToolError(
                "invalid_data",
                "search_poi",
            ) from None


## Kết quả: trả SearchPoiOutput chỉ chứa POI hợp lệ thuộc đúng destination của request.
