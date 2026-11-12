from typing import Annotated, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
