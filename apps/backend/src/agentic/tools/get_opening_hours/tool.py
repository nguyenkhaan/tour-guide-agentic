from datetime import date

from src.agentic.tools.get_opening_hours.contract import OpeningHoursOutput
from src.agentic.tools.shared.poi_catalog import require_poi
from src.services.destination_registry import DestinationRegistry


class GetOpeningHoursTool:
    def __init__(self, destinations: DestinationRegistry) -> None:
        self._destinations = destinations

    async def __call__(self, destination_id: str, poi_id: str, day: date) -> OpeningHoursOutput:
        poi = require_poi(self._destinations, destination_id, poi_id)
        inventory = self._destinations.get_source_inventory(destination_id)
        hours_source_id: str | None = None
        for source in poi.source_urls:
            inv = inventory.get(source.source_id)
            if (
                inv is not None
                and inv.get("status") == "approved"
                and str(inv.get("url", "")).rstrip("/") == source.url.rstrip("/")
                and (
                    inv.get("data_type") == "opening_hours"
                    or "opening_hours" in (inv.get("extracted_fields") or ())
                )
            ):
                hours_source_id = source.source_id
                break
        return OpeningHoursOutput(
            destination_id=destination_id,
            poi_id=poi_id,
            date=day,
            opening_hours=poi.opening_hours if poi.opening_hours_status == "verified" else None,
            status="verified" if poi.opening_hours_status == "verified" else "unverified",
            source_url=poi.source_url,
            verified_at=poi.verified_at,
            source_id=hours_source_id,
            field_provenance_verified=bool(
                poi.opening_hours_status == "verified"
                and poi.opening_hours
                and hours_source_id is not None
            ),
        )
