# Contract cho tool get_travel_time; tọa độ chỉ dùng nội bộ server, không nằm trong output.
from datetime import datetime
from typing import Literal

from pydantic import Field

from src.agentic.tools.shared.contract import ToolPayload
from src.api.dtos.destination import DestinationId
from src.api.dtos.itinerary import TravelMode


class TravelTimeArguments(ToolPayload):
    from_poi_id: str = Field(min_length=1, max_length=100)
    to_poi_id: str = Field(min_length=1, max_length=100)
    mode: TravelMode


class TravelTimeRequest(TravelTimeArguments):
    destination_id: DestinationId


class TravelTimeOutput(ToolPayload):
    destination_id: DestinationId
    from_poi_id: str
    to_poi_id: str
    mode: TravelMode
    duration_minutes: int = Field(ge=0, strict=True)
    distance_m: int = Field(ge=0, strict=True)
    source: Literal["openrouteservice"] = "openrouteservice"
    fetched_at: datetime
    cache_at: datetime | None = None


## Kết quả: model chỉ thấy POI ID và mode; output chỉ có phút/mét đã kiểm miền.
