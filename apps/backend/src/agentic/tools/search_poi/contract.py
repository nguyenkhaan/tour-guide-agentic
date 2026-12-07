# contratc danh cho tool search poi
from datetime import date
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import (
    DestinationDurationRange,
    DestinationId,
    DestinationMassSchedule,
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
    opening_hours_status: Literal["verified", "unverified"]
    opening_hours_scope: str | None = None

    ticket_price_vnd: int | None = Field(
        ge=0,
        strict=True,
    )
    price_status: Literal["verified", "unverified"]
    ticket_price_scope: str | None = None
    ticket_price_note: str | None = None

    source_urls: tuple[DestinationPoiSource, ...]
    ticket_prices: tuple[DestinationTicketPriceRule, ...] = ()
    price_range_vnd: DestinationPriceRange | None = None
    ticket_price_range_vnd: DestinationPriceRange | None = None

    avg_visit_minutes: int | None = Field(
        ge=1,
        strict=True,
    )
    visit_duration_range_minutes: DestinationDurationRange | None = None

    access_status: str | None = None
    operating_rule_note: str | None = None
    check_in_time: str | None = None
    check_out_time: str | None = None
    reception_hours: str | None = None
    star_rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    star_rating_status: Literal["verified", "unverified"] = "unverified"
    price_tier: Literal["budget", "midrange", "upscale", "luxury"] | None = None
    last_entry_time: str | None = None
    mass_schedule: DestinationMassSchedule | None = None

    tags: tuple[str, ...]
    source_url: HttpUrl
    license: str | None = None
    verified_at: date | None


class SearchPoiOutput(ToolPayload):
    destination_id: DestinationId
    items: tuple[PoiSummary, ...]


## Kết quả: tách schema model nhìn thấy khỏi request nội bộ có destination_id.
