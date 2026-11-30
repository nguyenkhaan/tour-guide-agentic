# Kiểm tra destination manifests fail-closed và catalog chỉ lộ metadata công khai.
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from fastapi.testclient import TestClient

from src.app import app
from src.modules.guide.destination_router import get_destination_registry
from src.services.destination_registry import REPOSITORY_ROOT, DestinationRegistry


class DestinationRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "data"
        shutil.copytree(REPOSITORY_ROOT / "data", self.root)

    def _change_manifest(self, **updates: object) -> None:
        path = self.root / "destinations/da-lat/manifest.yaml"
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        document.update(updates)
        path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")

    def test_repeated_catalog_reads_reuse_validated_data_without_sharing_mutable_results(self):
        registry = DestinationRegistry(self.root)
        expected = registry.list_pois("da-lat")
        with patch.object(
            Path, "read_text", side_effect=AssertionError("Catalog reloaded during polling")
        ):
            changed = registry.list_pois("da-lat")
            changed[0]["source_urls"][0]["status"] = "rejected"
            self.assertEqual(registry.list_pois("da-lat"), expected)
        self.assertTrue(
            all(item["destination_id"] == "nha-trang" for item in registry.list_pois("nha-trang"))
        )

    def test_source_review_change_invalidates_validated_catalog(self):
        registry = DestinationRegistry(self.root)
        registry.list_pois("da-lat")
        path = registry.data_path("da-lat", "sources_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        for source in document["sources"]:
            source["status"] = "rejected"
        path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
        items = registry.list_pois("da-lat")
        self.assertTrue(all(item["price_status"] == "unverified" for item in items))
        self.assertTrue(all(item["opening_hours_status"] == "unverified" for item in items))

    def test_changed_dataset_is_revalidated_before_serving_cached_data(self):
        registry = DestinationRegistry(self.root)
        registry.list_pois("da-lat")
        path = registry.data_path("da-lat", "poi_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        document["pois"][0]["destination_id"] = "nha-trang"
        path.write_text(yaml.safe_dump(document, allow_unicode=True), encoding="utf-8")
        with self.assertRaises(ValueError):
            registry.list_pois("da-lat")

    def test_catalog_excludes_disabled_destination_and_internal_paths(self) -> None:
        self._change_manifest(enabled=False)
        registry = DestinationRegistry(self.root)
        self.assertEqual([item.destination_id for item in registry.catalog()], ["nha-trang"])
        app.dependency_overrides[get_destination_registry] = lambda: registry
        self.addCleanup(app.dependency_overrides.clear)
        response = TestClient(app).get("/api/destinations")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.json()["items"][0]),
            {"destination_id", "name_vi", "name_en", "timezone", "data_version"},
        )

    def test_invalid_manifest_identity_timezone_bounds_and_path_fail_closed(self) -> None:
        for update in (
            {"destination_id": "other"},
            {"timezone": "invalid/zone"},
            {"bounds": {"north": 0, "south": 1, "west": 0, "east": 1}},
            {"poi_path": "../../../outside.yaml"},
            {"hotel_poi_path": "../../../outside.yaml"},
            {"enabled": "true"},
        ):
            with self.subTest(update=update):
                path = self.root / "destinations/da-lat/manifest.yaml"
                original = path.read_text(encoding="utf-8")
                self._change_manifest(**update)
                with self.assertRaises(ValueError):
                    DestinationRegistry(self.root)
                path.write_text(original, encoding="utf-8")

    def test_hotel_poi_path_is_supported_and_optional_for_backward_compat(self) -> None:
        registry = DestinationRegistry(self.root)
        for destination_id in ("da-lat", "nha-trang"):
            with self.subTest(destination_id=destination_id):
                hotel_path = registry.data_path(destination_id, "hotel_poi_path")
                self.assertEqual(hotel_path.name, "hotel-pois.yaml")
                self.assertTrue(hotel_path.is_file())

        # Backward compatibility when a manifest omits hotel_poi_path
        manifest_path = self.root / "destinations/da-lat/manifest.yaml"
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("hotel_poi_path", None)
        manifest_path.write_text(yaml.safe_dump(manifest, allow_unicode=True), encoding="utf-8")

        pois_path = self.root / "destinations/da-lat/pois.yaml"
        pois_doc = yaml.safe_load(pois_path.read_text(encoding="utf-8"))
        pois_doc["pois"] = [
            p
            for p in pois_doc["pois"]
            if not p["poi_id"].endswith((":026", ":027", ":028", ":029", ":030"))
        ]
        pois_path.write_text(yaml.safe_dump(pois_doc, allow_unicode=True), encoding="utf-8")

        compat_registry = DestinationRegistry(self.root)
        self.assertCountEqual(
            [item["poi_id"] for item in compat_registry.list_pois("da-lat")],
            [item["poi_id"] for item in pois_doc["pois"]],
        )

    def test_missing_manifest_returns_safe_unavailable(self) -> None:
        with patch(
            "src.modules.guide.destination_router.DestinationRegistry",
            side_effect=yaml.YAMLError("private-value"),
        ):
            response = TestClient(app).get("/api/destinations")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private-value", response.text)
        with self.assertRaises(ValueError):
            DestinationRegistry(self.root / "absent")


## Kết quả: catalog hỗ trợ đúng hai destination ban đầu và không lộ đường dẫn nội bộ.
