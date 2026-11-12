from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.tools.shared.poi_catalog import require_poi
from src.services.destination_registry import DestinationRegistry


class GetPoiTool:
    def __init__(self, destinations: DestinationRegistry) -> None:
        self._destinations = destinations

    async def __call__(self, destination_id: str, poi_id: str) -> PoiSummary:
        record = require_poi(self._destinations, destination_id, poi_id)
        return PoiSummary.model_validate(record.model_dump(include=set(PoiSummary.model_fields)))
