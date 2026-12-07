from datetime import date

from src.agentic.tools.get_opening_hours.contract import OpeningHoursOutput
from src.agentic.tools.shared.poi_catalog import require_poi
from src.services.destination_registry import DestinationRegistry


class GetOpeningHoursTool:
    def __init__(self, destinations: DestinationRegistry) -> None:
        self._destinations = destinations

    async def __call__(self, destination_id: str, poi_id: str, day: date) -> OpeningHoursOutput:
        poi = require_poi(self._destinations, destination_id, poi_id)
        return OpeningHoursOutput(
            destination_id=destination_id,
            poi_id=poi_id,
            date=day,
            opening_hours=poi.opening_hours if poi.opening_hours_status == "verified" else None,
            status="verified" if poi.opening_hours_status == "verified" else "unverified",
            source_url=poi.source_url,
            verified_at=poi.verified_at,
        )
