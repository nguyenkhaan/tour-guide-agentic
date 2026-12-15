from datetime import date as Date
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId


class OpeningHoursArguments(ToolPayload):
    poi_id: str = Field(
        min_length=1,
        description=(
            "POI id from the authenticated destination catalog whose sourced hours "
            "should be checked; never guess or query a foreign POI."
        ),
    )
    date: Date = Field(
        description=(
            "Exact visit date in ISO format. Use the itinerary day being checked and "
            "never reuse a different date or assume hours are identical every day."
        )
    )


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
