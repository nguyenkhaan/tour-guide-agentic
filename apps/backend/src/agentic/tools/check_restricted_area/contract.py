from datetime import datetime
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId


class RestrictedAreaArguments(ToolPayload):
    poi_id: str = Field(min_length=1)


class RestrictedAreaRequest(RestrictedAreaArguments):
    destination_id: DestinationId


class RestrictedAreaMatch(ToolPayload):
    area_id: str
    status: Literal["active", "inactive", "unknown"]
    warning_level: str | None
    source_url: HttpUrl
    effective_until: datetime | None


class RestrictedAreaOutput(ToolPayload):
    destination_id: DestinationId
    poi_id: str
    status: Literal["active", "inactive", "unknown"]
    checked_at: datetime
    matched_areas: tuple[RestrictedAreaMatch, ...]
