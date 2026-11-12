from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.api.dtos.destination import DestinationId


class GetPoiArguments(ToolPayload):
    poi_id: str = Field(min_length=1)


class GetPoiRequest(GetPoiArguments):
    destination_id: DestinationId
