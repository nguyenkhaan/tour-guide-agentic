"""Refresh sourced POI-to-POI routes for every POI in a destination catalog."""

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.agentic.tools.get_travel_time.contract import (
    TravelTimeOutput,  # noqa: E402
    TravelTimeRequest,  # noqa: E402
)
from src.agentic.tools.get_travel_time.tool import TravelTimeTool  # noqa: E402
from src.agentic.tools.shared.contract import ToolError  # noqa: E402
from src.agentic.tools.shared.http_client import ProviderHttpClient  # noqa: E402
from src.agentic.tools.shared.poi_catalog import read_pois  # noqa: E402
from src.core.setting import ORS_API_KEY  # noqa: E402
from src.services.destination_registry import DestinationRegistry  # noqa: E402


def _matrix_poi_ids(destinations: DestinationRegistry, destination_id: str) -> tuple[str, ...]:
    """Return every current, validated POI for the requested destination."""

    return tuple(poi.poi_id for poi in read_pois(destinations, destination_id))


def _route_record(result: TravelTimeOutput) -> dict:
    record: dict = {
        "destination_id": result.destination_id,
        "from_poi_id": result.from_poi_id,
        "to_poi_id": result.to_poi_id,
        "mode": result.mode,
        "travel_minutes": result.minutes,
        "distance_m": result.distance_meters,
        "source": result.source,
        "source_url": str(result.source_url) if result.source_url else None,
        "calculated_at": result.calculated_at.isoformat(),
    }
    if result.route_coordinates is not None:
        record["route_coordinates"] = [[lat, lon] for lat, lon in result.route_coordinates]
    return record


async def build_matrix(destination_id: str) -> tuple[int, int]:
    if not ORS_API_KEY:
        raise RuntimeError("ORS_API_KEY is required")
    destinations = DestinationRegistry()
    manifest = destinations.get(destination_id)
    poi_ids = _matrix_poi_ids(destinations, destination_id)

    tool = TravelTimeTool(destinations, ProviderHttpClient())
    requests = [
        TravelTimeRequest(
            destination_id=destination_id,
            from_poi_id=from_poi_id,
            to_poi_id=to_poi_id,
            mode=mode,
        )
        for mode in ("walking", "driving")
        for from_poi_id, to_poi_id in permutations(poi_ids, 2)
    ]
    now = datetime.now(UTC)
    routes: dict[tuple[str, str, str], dict] = {}
    for request in requests:
        try:
            previous = tool._matrix_entry(request, now)
        except ToolError as error:
            raise RuntimeError("Existing travel matrix is invalid; refresh aborted") from error
        if previous is not None:
            routes[(request.from_poi_id, request.to_poi_id, request.mode)] = _route_record(previous)

    failed = 0
    refreshed = 0
    for request in requests:
        try:
            result = await tool(request, refresh=True)
        except ToolError:
            failed += 1
        else:
            routes[(request.from_poi_id, request.to_poi_id, request.mode)] = _route_record(result)
            refreshed += 1
        await asyncio.sleep(1.6)
    if not refreshed:
        raise RuntimeError("No new verified ORS routes; existing matrix was preserved")
    target = destinations.data_path(destination_id, "travel_matrix_path")
    temporary = target.with_suffix(".json.tmp")
    document = {
        "destination_id": destination_id,
        "data_version": manifest.data_version,
        "generated_at": datetime.now(UTC).isoformat(),
        "routes": list(routes.values()),
    }
    temporary.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, target)
    return len(routes), failed


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh a sourced travel matrix")
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    succeeded, failed = asyncio.run(build_matrix(args.destination))
    print(f"{args.destination}: verified routes={succeeded}, unavailable routes={failed}")


if __name__ == "__main__":
    main()
