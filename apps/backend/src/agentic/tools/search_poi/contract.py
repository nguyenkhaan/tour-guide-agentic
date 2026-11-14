# contratc danh cho tool search poi
from datetime import date
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.api.dtos.destination import (
    DestinationId,
    DestinationPoiSource,
    DestinationPriceRange,
    DestinationTicketPriceRule,
)


class SearchPoiArguments(ToolPayload):
    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, max_length=50)
    tags: tuple[str, ...] = Field(default=(), max_length=20)
    limit: int = Field(default=10, ge=1, le=30, strict=True)


class SearchPoiRequest(SearchPoiArguments):
    destination_id: DestinationId


class PoiSummary(ToolPayload):
    destination_id: DestinationId
    poi_id: str
    name_vi: str
    name_en: str
    category: str

    opening_hours: str | None
    opening_hours_status: Literal["verified", "source_listed", "unverified"]

    ticket_price_vnd: int | None = Field(
        ge=0,
        strict=True,
    )
    price_status: Literal["verified", "source_listed", "unverified"]

    source_urls: tuple[DestinationPoiSource, ...]
    ticket_prices: tuple[DestinationTicketPriceRule, ...] = ()
    price_range_vnd: DestinationPriceRange | None = None
    ticket_price_range_vnd: DestinationPriceRange | None = None

    avg_visit_minutes: int | None = Field(
        ge=1,
        strict=True,
    )

    tags: tuple[str, ...]
    source_url: HttpUrl
    license: str | None = None
    verified_at: date | None


class SearchPoiOutput(ToolPayload):
    destination_id: DestinationId
    items: tuple[PoiSummary, ...]


## Kết quả: tách schema model nhìn thấy khỏi request nội bộ có destination_id.
