from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.shared.destination_dto import (
    DestinationId,
    DestinationPoiImageSummary,
    DestinationPoiSummary,
)

GuideLanguage = Literal["vi", "en"]
GuideKind = Literal["poi", "topic"]


class GuideSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    license: str | None = None
    license_url: str | None = None
    retrieved_at: date


class GuideSection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    heading: str = Field(min_length=1)
    content: str = Field(min_length=1)


class GuideEntrySummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(min_length=1, max_length=255)
    destination_id: DestinationId
    kind: GuideKind
    poi_id: str | None = None
    title: str = Field(min_length=1)
    excerpt: str = Field(min_length=1, max_length=500)
    language: GuideLanguage
    available_languages: list[GuideLanguage] = Field(min_length=1)
    category: str | None = None
    tags: list[str] = Field(default_factory=list)
    primary_image: DestinationPoiImageSummary | None = None
    source: GuideSource


class GuideListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    destination_id: DestinationId
    items: list[GuideEntrySummary]
    next_cursor: Annotated[str | None, Field(max_length=64)] = None


class GuideEntryDetail(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    doc_id: str = Field(min_length=1, max_length=255)
    destination_id: DestinationId
    kind: GuideKind
    poi_id: str | None = None
    title: str = Field(min_length=1)
    language: GuideLanguage
    available_languages: list[GuideLanguage] = Field(min_length=1)
    sections: list[GuideSection] = Field(min_length=1)
    sources: list[GuideSource] = Field(min_length=1)
    poi: DestinationPoiSummary | None = None
    images: list[DestinationPoiImageSummary] = Field(default_factory=list)
