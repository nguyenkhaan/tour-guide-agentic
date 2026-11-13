from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.api.dtos.weather import DayWeatherDTO

DestinationId = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]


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
    opening_hours_status: Literal["verified", "unverified"] = "unverified"
    ticket_price_vnd: int | None = None
    price_status: Literal["verified", "unverified"] = "unverified"
    avg_visit_minutes: int | None = None
    tags: list[str] = Field(default_factory=list)
    source_url: str = Field(min_length=1)
    license: str = Field(min_length=1)
    verified_at: str = Field(min_length=1)
    primary_image: DestinationPoiImageSummary | None = None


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
