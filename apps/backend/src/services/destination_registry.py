from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml
from pydantic import ValidationError

from src.services.poi_pricing import adult_ticket_rule
from src.shared.destination_dto import (
    DestinationManifest,
    DestinationPoiSummary,
    DestinationSummary,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


@lru_cache(maxsize=32)
def _parsed_catalog_yaml(path: Path, modified_ns: int, changed_ns: int, size: int) -> Any:
    # Cache only public repository data, never users, identities or provider results.
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _read_catalog_yaml(path: Path) -> Any:
    stamp = path.stat()
    return deepcopy(
        _parsed_catalog_yaml(path.resolve(), stamp.st_mtime_ns, stamp.st_ctime_ns, stamp.st_size)
    )


class DestinationRegistry:
    def __init__(self, data_root: Path = REPOSITORY_ROOT / "data") -> None:
        self._root = data_root.resolve()
        manifests = {}
        directories = {}
        for path in sorted((self._root / "destinations").glob("*/manifest.yaml")):
            if not path.resolve().is_relative_to(self._root):
                raise ValueError("Manifest path escapes data root")
            manifest = DestinationManifest.model_validate(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
            if manifest.destination_id != path.parent.name:
                raise ValueError("Manifest directory does not match destination_id")
            if manifest.destination_id in manifests:
                raise ValueError("Duplicate destination_id")
            for field in (
                "poi_path",
                "hotel_poi_path",
                "restrictions_path",
                "sources_path",
                "corpus_path",
                "travel_matrix_path",
            ):
                value = getattr(manifest, field)
                if value is None:
                    continue
                resource = self._resolve(path.parent, value)
                if not manifest.enabled:
                    continue
                if (
                    field in {"poi_path", "hotel_poi_path", "restrictions_path", "sources_path"}
                    and not resource.is_file()
                ):
                    raise ValueError(f"{field} must point to an existing file")
                if field == "corpus_path" and not resource.is_dir():
                    raise ValueError(f"{field} must point to an existing directory")
            manifests[manifest.destination_id] = manifest
            directories[manifest.destination_id] = path.parent
        if not manifests:
            raise ValueError("Destination manifests are unavailable")
        self._manifests = MappingProxyType(manifests)
        self._directories = MappingProxyType(directories)
        self._poi_cache: dict[str, tuple[object, list[dict[str, Any]]]] = {}

    def _resolve(self, directory: Path, value: str) -> Path:
        path = (directory / value).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError("Destination data path escapes data root")
        return path

    def get(self, destination_id: str) -> DestinationManifest:
        manifest = self._manifests.get(destination_id)
        if manifest is None or not manifest.enabled:
            raise ValueError("Unsupported or disabled destination")
        return manifest

    def is_known_disabled(self, destination_id: str) -> bool:
        manifest = self._manifests.get(destination_id)
        return manifest is not None and not manifest.enabled

    def data_path(self, destination_id: str, field: str) -> Path:
        if field not in {
            "poi_path",
            "hotel_poi_path",
            "restrictions_path",
            "sources_path",
            "corpus_path",
            "travel_matrix_path",
        }:
            raise ValueError("Unknown destination data path")
        manifest = self.get(destination_id)
        value = getattr(manifest, field)
        if value is None:
            raise ValueError("Destination data path is not configured")
        return self._resolve(self._directories[destination_id], value)

    def poi_paths(self, destination_id: str) -> tuple[Path, ...]:
        manifest = self.get(destination_id)
        paths: tuple[Path, ...] = (self.data_path(destination_id, "poi_path"),)
        if manifest.hotel_poi_path is not None:
            paths += (self.data_path(destination_id, "hotel_poi_path"),)
        return paths

    def catalog(self) -> list[DestinationSummary]:
        fields = DestinationSummary.model_fields
        return [
            DestinationSummary.model_validate(manifest.model_dump(include=set(fields)))
            for manifest in self._manifests.values()
            if manifest.enabled
        ]

    def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
        paths = (*self.poi_paths(destination_id), self.data_path(destination_id, "sources_path"))
        signature = (
            self.get(destination_id).data_version,
            tuple((path, path.stat().st_mtime_ns, path.stat().st_size) for path in paths),
        )
        cached = self._poi_cache.get(destination_id)
        if cached is None or cached[0] != signature:
            self._poi_cache[destination_id] = (signature, self._load_pois(destination_id))
        return deepcopy(self._poi_cache[destination_id][1])

    def get_source_inventory(self, destination_id: str) -> dict[str, dict[str, Any]]:
        """Load source inventory entries scoped strictly to ``destination_id`` or ``general``."""
        source_document = _read_catalog_yaml(self.data_path(destination_id, "sources_path"))
        source_rows = source_document.get("sources") if isinstance(source_document, dict) else None
        if not isinstance(source_rows, list):
            raise ValueError("Invalid source inventory")
        return {
            row["source_id"]: row
            for row in source_rows
            if isinstance(row, dict)
            and isinstance(row.get("source_id"), str)
            and row.get("destination_id") in {destination_id, "general"}
        }

    def _load_pois(self, destination_id: str) -> list[dict[str, Any]]:
        """Load and validate POI entries strictly belonging to ``destination_id``."""
        records: list[object] = []
        for path in self.poi_paths(destination_id):
            document = _read_catalog_yaml(path)
            if not isinstance(document, dict) or not isinstance(document.get("pois"), list):
                raise ValueError("Invalid POI dataset")
            records.extend(document["pois"])
        source_document = _read_catalog_yaml(self.data_path(destination_id, "sources_path"))
        source_rows = source_document.get("sources") if isinstance(source_document, dict) else None
        if not isinstance(source_rows, list):
            raise ValueError("Invalid source inventory")
        sources = {
            row.get("source_id"): row
            for row in source_rows
            if isinstance(row, dict) and isinstance(row.get("source_id"), str)
        }

        seen_ids: set[str] = set()
        items: list[dict[str, Any]] = []
        for raw in records:
            try:
                summary = DestinationPoiSummary.model_validate(raw)
            except ValidationError:
                raise ValueError("Invalid POI record") from None
            if summary.destination_id != destination_id:
                raise ValueError("POI destination_id mismatch")
            if not summary.poi_id.startswith(f"{destination_id}:poi:"):
                raise ValueError("Invalid POI namespace")
            if summary.poi_id in seen_ids:
                raise ValueError("Duplicate POI identifier")
            seen_ids.add(summary.poi_id)
            resolved_sources = []
            for source in summary.source_urls:
                inventory_source = sources.get(source.source_id)
                if (
                    inventory_source is None
                    or inventory_source.get("destination_id") not in {destination_id, "general"}
                    or str(inventory_source.get("url", "")).rstrip("/") != source.url.rstrip("/")
                    or inventory_source.get("status")
                    not in {"approved", "needs_review", "rejected"}
                ):
                    raise ValueError("POI source is missing or mismatched")
                resolved_sources.append(
                    source.model_copy(update={"status": inventory_source["status"]})
                )
            resolved_by_id = {source.source_id: source for source in resolved_sources}
            normalized_ticket_prices = tuple(
                price.model_copy(
                    update={
                        "price_status": (
                            "verified"
                            if price.price_status == "verified"
                            and resolved_by_id[price.source_id].status == "approved"
                            else "unverified"
                        )
                    }
                )
                for price in summary.ticket_prices
            )
            adult_rule = adult_ticket_rule(
                tuple(
                    price
                    for price in normalized_ticket_prices
                    if price.price_status == "verified" and price.traveler_group is not None
                )
            )
            ticket_price_vnd = adult_rule.price_vnd if adult_rule is not None else None
            price_status = (
                "verified"
                if any(price.price_status == "verified" for price in normalized_ticket_prices)
                else "unverified"
            )
            hours_status = (
                "verified"
                if summary.opening_hours_status == "verified"
                and resolved_sources[0].status == "approved"
                else "unverified"
            )
            star_rating_source = resolved_by_id.get(summary.star_rating_source_id or "")
            star_rating_status = (
                "verified"
                if summary.star_rating is not None
                and summary.star_rating_status == "verified"
                and star_rating_source is not None
                and star_rating_source.status == "approved"
                else "unverified"
            )
            display_source = next(
                (source for source in resolved_sources if source.status == "approved"),
                resolved_sources[0],
            )
            display_inventory_source = sources[display_source.source_id]
            display_source = display_source.model_copy(
                update={"license": display_inventory_source.get("license")}
            )
            normalized = summary.model_copy(
                update={
                    "source_urls": tuple(resolved_sources),
                    "source_url": display_source.url,
                    "license": display_source.license,
                    "ticket_prices": normalized_ticket_prices,
                    "ticket_price_vnd": ticket_price_vnd,
                    "price_status": price_status,
                    "opening_hours_status": hours_status,
                    "star_rating_status": star_rating_status,
                }
            )
            items.append(normalized.model_dump(mode="json", exclude={"primary_image"}))
        return items
