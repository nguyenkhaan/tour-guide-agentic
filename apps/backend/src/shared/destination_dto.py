from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.shared.weather_dto import DayWeatherDTO

DestinationId = Annotated[
    str,
    Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    ),
]


class DestinationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    name_vi: str = Field(min_length=1)
    name_en: str = Field(min_length=1)
    timezone: str
    data_version: str = Field(min_length=1)


class DestinationCatalogResponse(BaseModel):
    items: list[DestinationSummary]


class DestinationBounds(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    north: float = Field(ge=-90, le=90)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    west: float = Field(ge=-180, le=180)

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        if self.south >= self.north or self.west >= self.east:
            raise ValueError("Invalid destination bounds")
        return self


class DestinationManifest(DestinationSummary):
    enabled: bool = Field(strict=True)
    bounds: DestinationBounds
    schema_version: str = Field(pattern=r"^1\.0\.0$")
    poi_path: str = Field(min_length=1)
    hotel_poi_path: str | None = Field(default=None, min_length=1)
    restrictions_path: str = Field(min_length=1)
    sources_path: str = Field(min_length=1)
    corpus_path: str = Field(min_length=1)
    travel_matrix_path: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_timezone(self) -> Self:
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Invalid destination timezone") from None
        return self


class DestinationPoiImageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    poi_image_id: UUID | None = None
    image_url: str | None = None
    caption_vi: str | None = None
    caption_en: str | None = None
    source_url: str | None = None
    license: str | None = None
    attribution: str | None = None
    image_status: Literal["verified", "unverified", "unavailable"] = "unverified"
    verified_at: datetime | None = None


PoiSourceStatus = Literal["approved", "needs_review", "rejected"]
PoiFieldStatus = Literal["verified", "unverified"]


class DestinationPoiSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    license: str | None = None
    status: PoiSourceStatus = "needs_review"


class DestinationTicketPriceRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    label_vn: str = Field(min_length=1)
    price_vnd: int = Field(ge=0, strict=True)
    source_id: str = Field(min_length=1)
    price_status: PoiFieldStatus
    traveler_group: Literal["adult", "child", "all"] | None = None
    min_height_cm: int | None = Field(default=None, ge=1, le=300, strict=True)
    max_height_cm_exclusive: int | None = Field(default=None, ge=1, le=300, strict=True)

    @model_validator(mode="after")
    def validate_height_range(self) -> Self:
        if (
            self.min_height_cm is not None
            and self.max_height_cm_exclusive is not None
            and self.min_height_cm >= self.max_height_cm_exclusive
        ):
            raise ValueError("min_height_cm must be smaller than max_height_cm_exclusive")
        return self


class DestinationPoiImage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    is_primary: bool = False


class DestinationPriceRange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    min: int = Field(ge=0, strict=True)
    max: int = Field(ge=0, strict=True)
    unit: str | None = None
    source_id: str = Field(min_length=1)
    price_status: PoiFieldStatus

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min > self.max:
            raise ValueError("price range minimum cannot exceed maximum")
        return self


class DestinationDurationRange(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    min: int = Field(ge=1, strict=True)
    max: int = Field(ge=1, strict=True)
    source_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min > self.max:
            raise ValueError("duration range minimum cannot exceed maximum")
        return self


class DestinationMassSchedule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    weekday: list[str] = Field(default_factory=list)
    sunday: list[str] = Field(default_factory=list)
    source_id: str = Field(min_length=1)


class DestinationPoiSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    poi_id: str = Field(min_length=1)
    destination_id: DestinationId
    name_vi: str = Field(min_length=1)
    name_en: str = Field(min_length=1)
    category: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    opening_hours: str | None = None
    opening_hours_status: PoiFieldStatus = "unverified"
    ticket_price_vnd: int | None = None
    price_status: PoiFieldStatus = "unverified"
    source_urls: tuple[DestinationPoiSource, ...] = Field(min_length=1)
    ticket_prices: tuple[DestinationTicketPriceRule, ...] = ()
    price_range_vnd: DestinationPriceRange | None = None
    ticket_price_range_vnd: DestinationPriceRange | None = None
    images: tuple[DestinationPoiImage, ...] = ()
    visit_duration_range_minutes: DestinationDurationRange | None = None
    avg_visit_minutes: int | None = None
    tags: list[str] = Field(default_factory=list)
    source_url: str | None = None
    license: str | None = None
    verified_at: str = Field(min_length=1)
    opening_hours_scope: str | None = None
    ticket_price_scope: str | None = None
    ticket_price_note: str | None = None
    ticket_price_note_source_id: str | None = None
    access_status: str | None = None
    access_status_source_id: str | None = None
    operating_rule_note: str | None = None
    check_in_time: str | None = None
    check_out_time: str | None = None
    reception_hours: str | None = None
    star_rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    star_rating_source_id: str | None = None
    star_rating_status: PoiFieldStatus = "unverified"
    price_tier: Literal["budget", "midrange", "upscale", "luxury"] | None = None
    price_tier_source_id: str | None = None
    last_entry_time: str | None = None
    mass_schedule: DestinationMassSchedule | None = None
    primary_image: DestinationPoiImageSummary | None = None

    @field_validator("ticket_prices", "images", mode="before")
    @classmethod
    def null_collections_are_empty(cls, value: object) -> object:
        return () if value is None else value

    @field_validator("source_urls", mode="before")
    @classmethod
    def deduplicate_source_urls(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        sources: dict[str, object] = {}
        for source in value:
            if not isinstance(source, dict) or not isinstance(source.get("source_id"), str):
                return value
            existing = sources.get(source["source_id"])
            if existing is not None and existing != source:
                raise ValueError("Conflicting POI source identifier")
            sources[source["source_id"]] = source
        return list(sources.values())

    @model_validator(mode="after")
    def validate_source_links(self) -> Self:
        source_ids = {source.source_id for source in self.source_urls}
        linked_ids = [
            *(item.source_id for item in self.ticket_prices),
            *(item.source_id for item in self.images),
            *(
                item.source_id
                for item in (self.price_range_vnd, self.ticket_price_range_vnd)
                if item
            ),
            *(item.source_id for item in (self.visit_duration_range_minutes,) if item),
            *(item.source_id for item in (self.mass_schedule,) if item),
            *(
                item
                for item in (
                    self.ticket_price_note_source_id,
                    self.access_status_source_id,
                    self.star_rating_source_id,
                    self.price_tier_source_id,
                )
                if item is not None
            ),
        ]
        if any(source_id not in source_ids for source_id in linked_ids):
            raise ValueError("POI field references an unknown source")
        return self


class DestinationPoiCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    bounds: DestinationBounds
    items: list[DestinationPoiSummary]


class DestinationRouteLegRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    from_poi_id: str = Field(min_length=1)
    to_poi_id: str = Field(min_length=1)
    mode: Literal["walking", "driving"] = "walking"


class DestinationRoutePathsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    legs: list[DestinationRouteLegRequest] = Field(min_length=1, max_length=25)


class DestinationRoutePathItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    from_poi_id: str = Field(min_length=1)
    to_poi_id: str = Field(min_length=1)
    mode: Literal["walking", "driving"]
    path_status: Literal["verified", "unavailable"]
    route_coordinates: list[tuple[float, float]] | None = None
    distance_m: float | None = Field(default=None, ge=0)
    travel_minutes: int | None = Field(default=None, ge=1)
    source: str = Field(default="openrouteservice", min_length=1)
    source_url: str | None = None
    calculated_at: datetime | None = None


class DestinationRoutePathsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    items: list[DestinationRoutePathItem]


class DestinationWeatherResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    weather: DayWeatherDTO


class DestinationRestrictionPoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class DestinationRestrictionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    area_id: str = Field(min_length=1)
    destination_id: DestinationId
    name: str = Field(min_length=1)
    type: str | None = None
    status: Literal["active"]
    warning_level: str | None = None
    warning_description: str | None = None
    geometry_type: Literal["circle", "polygon"]
    center: DestinationRestrictionPoint | None = None
    radius_meters: float | None = Field(default=None, gt=0)
    polygon: list[DestinationRestrictionPoint] | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    source_url: str = Field(min_length=1)
    distance_meters: float | None = Field(default=None, ge=0)


class DestinationRestrictionCatalogResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    items: list[DestinationRestrictionSummary]
