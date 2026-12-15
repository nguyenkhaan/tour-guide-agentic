from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.shared.destination_dto import DestinationId


class GetPoiArguments(ToolPayload):
    poi_id: str = Field(
        min_length=1,
        description=(
            "Namespaced POI id returned by search_poi for the authenticated destination. "
            "Do not invent an id, reuse another destination id or guess a numeric suffix."
        ),
    )


class GetPoiRequest(GetPoiArguments):
    destination_id: DestinationId
