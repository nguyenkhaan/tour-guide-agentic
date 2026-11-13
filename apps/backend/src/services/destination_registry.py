from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml
from pydantic import ValidationError

from src.api.dtos.destination import (
    DestinationManifest,
    DestinationPoiSummary,
    DestinationSummary,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[4]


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
                "restrictions_path",
                "sources_path",
                "corpus_path",
                "travel_matrix_path",
            ):
                resource = self._resolve(path.parent, getattr(manifest, field))
                if not manifest.enabled:
                    continue
                if (
                    field in {"poi_path", "restrictions_path", "sources_path"}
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
            "restrictions_path",
            "sources_path",
            "corpus_path",
            "travel_matrix_path",
        }:
            raise ValueError("Unknown destination data path")
        manifest = self.get(destination_id)
        return self._resolve(self._directories[destination_id], getattr(manifest, field))

    def catalog(self) -> list[DestinationSummary]:
        fields = DestinationSummary.model_fields
        return [
            DestinationSummary.model_validate(manifest.model_dump(include=set(fields)))
            for manifest in self._manifests.values()
            if manifest.enabled
        ]

    def list_pois(self, destination_id: str) -> list[dict[str, Any]]:
        """Load and validate POI entries strictly belonging to ``destination_id``."""
        path = self.data_path(destination_id, "poi_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict) or not isinstance(document.get("pois"), list):
            raise ValueError("Invalid POI dataset")

        seen_ids: set[str] = set()
        items: list[dict[str, Any]] = []
        for raw in document["pois"]:
            try:
                summary = DestinationPoiSummary.model_validate(raw)
            except ValidationError:
                raise ValueError("Invalid POI record") from None
            if summary.destination_id != destination_id:
                raise ValueError("POI destination_id mismatch")
            if not summary.poi_id.startswith(f"{destination_id}:"):
                raise ValueError("Invalid POI namespace")
            if summary.poi_id in seen_ids:
                raise ValueError("Duplicate POI identifier")
            seen_ids.add(summary.poi_id)
            items.append(summary.model_dump(exclude={"primary_image"}))
        return items
