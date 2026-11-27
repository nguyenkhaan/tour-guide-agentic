"""Refresh sourced POI-to-POI routes for every POI in a destination catalog."""

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from itertools import permutations
from math import ceil, isfinite
from pathlib import Path
from typing import Any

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

ORS_MATRIX_BASE = "https://api.heigit.org/openrouteservice/v2/matrix/"
MATRIX_CELL_LIMIT = 3000
MATRIX_REQUEST_DELAY_SECONDS = 1.6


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


def _matrix_source_batches(poi_count: int) -> tuple[tuple[int, ...], ...]:
    """Split source indexes so each ORS Matrix request stays below its cell limit."""

    if poi_count < 2:
        return ()
    source_batch_size = max(1, MATRIX_CELL_LIMIT // poi_count)
    return tuple(
        tuple(range(start, min(start + source_batch_size, poi_count)))
        for start in range(0, poi_count, source_batch_size)
    )


def _matrix_route_records(
    payload: dict[str, Any],
    *,
    destination_id: str,
    poi_ids: tuple[str, ...],
    source_indexes: tuple[int, ...],
    mode: str,
    source_url: str,
    calculated_at: datetime,
) -> tuple[list[dict], int]:
    durations = payload.get("durations")
    distances = payload.get("distances")
    if not isinstance(durations, list) or not isinstance(distances, list):
        raise ToolError("invalid_data", "openrouteservice")
    if len(durations) != len(source_indexes) or len(distances) != len(source_indexes):
        raise ToolError("invalid_data", "openrouteservice")

    routes: list[dict] = []
    unavailable = 0
    for row_index, source_index in enumerate(source_indexes):
        duration_row = durations[row_index]
        distance_row = distances[row_index]
        if (
            not isinstance(duration_row, list)
            or not isinstance(distance_row, list)
            or len(duration_row) != len(poi_ids)
            or len(distance_row) != len(poi_ids)
        ):
            raise ToolError("invalid_data", "openrouteservice")
        for target_index, (seconds, meters) in enumerate(zip(duration_row, distance_row)):
            if source_index == target_index:
                continue
            if seconds is None or meters is None:
                unavailable += 1
                continue
            if (
                isinstance(seconds, bool)
                or not isinstance(seconds, (int, float))
                or isinstance(meters, bool)
                or not isinstance(meters, (int, float))
                or not isfinite(float(seconds))
                or not isfinite(float(meters))
                or seconds <= 0
                or meters < 0
            ):
                raise ToolError("invalid_data", "openrouteservice")
            routes.append(
                {
                    "destination_id": destination_id,
                    "from_poi_id": poi_ids[source_index],
                    "to_poi_id": poi_ids[target_index],
                    "mode": mode,
                    "travel_minutes": ceil(float(seconds) / 60),
                    "distance_m": float(meters),
                    "source": "openrouteservice",
                    "source_url": source_url,
                    "calculated_at": calculated_at.isoformat(),
                }
            )
    return routes, unavailable


async def build_matrix(destination_id: str) -> tuple[int, int]:
    if not ORS_API_KEY:
        raise RuntimeError("ORS_API_KEY is required")
    destinations = DestinationRegistry()
    manifest = destinations.get(destination_id)
    poi_ids = _matrix_poi_ids(destinations, destination_id)
    records_by_id = {poi.poi_id: poi for poi in read_pois(destinations, destination_id)}
    pois = tuple(records_by_id[poi_id] for poi_id in poi_ids)
    coordinates = tuple([[poi.lon, poi.lat] for poi in pois])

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

    http = ProviderHttpClient()
    failed = 0
    refreshed = 0
    for mode, profile in (("walking", "foot-walking"), ("driving", "driving-car")):
        source_url = ORS_MATRIX_BASE + profile
        for source_indexes in _matrix_source_batches(len(poi_ids)):
            try:
                payload = await http.request(
                    "POST",
                    source_url,
                    source="openrouteservice",
                    headers={"Authorization": ORS_API_KEY, "Content-Type": "application/json"},
                    json={
                        "locations": coordinates,
                        "sources": list(source_indexes),
                        "destinations": list(range(len(poi_ids))),
                        "metrics": ["duration", "distance"],
                        "units": "m",
                    },
                )
                records, unavailable = _matrix_route_records(
                    payload,
                    destination_id=destination_id,
                    poi_ids=poi_ids,
                    source_indexes=source_indexes,
                    mode=mode,
                    source_url=source_url,
                    calculated_at=datetime.now(UTC),
                )
            except ToolError:
                failed += len(source_indexes) * (len(poi_ids) - 1)
                continue
            for record in records:
                routes[(record["from_poi_id"], record["to_poi_id"], mode)] = record
            refreshed += len(records)
            failed += unavailable
            await asyncio.sleep(MATRIX_REQUEST_DELAY_SECONDS)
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
