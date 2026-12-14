from datetime import date as Date
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId


class OpeningHoursArguments(ToolPayload):
    poi_id: str = Field(min_length=1)
    date: Date


class OpeningHoursRequest(OpeningHoursArguments):
    destination_id: DestinationId


class OpeningHoursOutput(ToolPayload):
    destination_id: DestinationId
    poi_id: str
    date: Date
    opening_hours: str | None
    status: Literal["verified", "unverified"]
    source_url: HttpUrl
    verified_at: Date | None
    source_id: str | None = None
    field_provenance_verified: bool = False
