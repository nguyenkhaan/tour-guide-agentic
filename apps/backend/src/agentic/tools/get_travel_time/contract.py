from datetime import datetime
from typing import Literal

from pydantic import Field, HttpUrl

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId


class TravelTimeArguments(ToolPayload):
    from_poi_id: str = Field(
        min_length=1,
        description=(
            "Namespaced origin POI id from the authenticated destination catalog. "
            "Never guess an id or use a POI from another destination."
        ),
    )
    to_poi_id: str = Field(
        min_length=1,
        description=(
            "Namespaced destination POI id for the same destination. "
            "Use the next consecutive stop only and never invent a route endpoint."
        ),
    )
    mode: Literal["walking", "driving"] = Field(
        description=(
            "Transport mode requested by the traveler or trip profile. "
            "Use walking or driving only; do not assume another mode or a straight-line estimate."
        )
    )


class TravelTimeRequest(TravelTimeArguments):
    destination_id: DestinationId


class TravelTimeOutput(ToolPayload):
    destination_id: DestinationId
    from_poi_id: str
    to_poi_id: str
    mode: Literal["walking", "driving"]
    minutes: int = Field(ge=1, strict=True)
    distance_meters: float = Field(ge=0, strict=True)
    source: Literal["openrouteservice", "google-routes"]
    source_url: HttpUrl | None
    calculated_at: datetime
    cache_at: datetime | None = None
    fallback_used: bool = False
    route_coordinates: tuple[tuple[float, float], ...] | None = None
