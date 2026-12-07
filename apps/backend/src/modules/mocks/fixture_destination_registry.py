"""Fixture-backed destination registry used only by mock fault injection and eval scripts."""

import json
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[5]
DEFAULT_FIXTURE_PATH = REPOSITORY_ROOT / "evals" / "legacy" / "fixtures" / "destinations.json"


class FixtureDestinationRegistry:
    """Reads the public destination fixture without hard-coding city names in tools."""

    def __init__(self, records: list[dict[str, Any]]) -> None:
        self._records = tuple(records)
        self._by_id = {record["destination_id"]: record for record in self._records}
        if len(self._by_id) != len(self._records):
            raise ValueError("Destination fixture contains duplicate destination_id values")

    @classmethod
    def default(cls) -> "FixtureDestinationRegistry":
        document = json.loads(DEFAULT_FIXTURE_PATH.read_text(encoding="utf-8"))
        records = document.get("records")
        if not isinstance(records, list):
            raise ValueError("Destination fixture must contain a records array")

        required = {"destination_id", "name_vi", "version", "synthetic"}
        for record in records:
            if not isinstance(record, dict) or not required.issubset(record):
                raise ValueError("Destination fixture record is missing required fields")
            if not record.get("synthetic") and not record.get("source"):
                raise ValueError("Each destination record needs source or synthetic labeling")
        return cls(records)

    @property
    def records(self) -> tuple[dict[str, Any], ...]:
        return self._records

    @property
    def destination_ids(self) -> tuple[str, ...]:
        return tuple(record["destination_id"] for record in self._records)

    def get(self, destination_id: str) -> dict[str, Any]:
        try:
            return self._by_id[destination_id]
        except KeyError as exc:
            raise ValueError(f"Unsupported destination_id: {destination_id}") from exc
