import tempfile
import unittest
from pathlib import Path
import yaml

from scripts.validate_sources import validate_inventory


class TestSourceValidator(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.file_path = Path(self.temp_dir.name) / "test_inventory.yaml"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_yaml(self, data: dict):
        with open(self.file_path, "w", encoding="utf-8") as f:
            yaml.dump(data, f)

    def test_valid_inventory_passes(self):
        data = {
            "version": "1.0.0",
            "sources": [
                {
                    "source_id": "src:da-lat:wiki:test",
                    "destination_id": "da-lat",
                    "url": "https://vi.wikipedia.org/wiki/Test",
                    "publisher": "Wikipedia",
                    "data_type": "culture_history",
                    "license": "CC BY-SA 4.0",
                    "retrieved_at": "2026-11-01",
                    "collector": "nhanhoaitran",
                    "reviewer": "nguyenkhaan",
                    "status": "approved",
                    "extracted_fields": ["name_vi", "history"],
                }
            ],
        }
        self._write_yaml(data)
        errors = validate_inventory(self.file_path)
        self.assertEqual(len(errors), 0)

    def test_duplicate_url_rejected(self):
        data = {
            "version": "1.0.0",
            "sources": [
                {
                    "source_id": "src:da-lat:wiki:test1",
                    "destination_id": "da-lat",
                    "url": "https://example.com/same-url",
                    "publisher": "P1",
                    "data_type": "poi_info",
                    "license": "CC BY 4.0",
                    "retrieved_at": "2026-11-01",
                    "collector": "nhanhoaitran",
                    "status": "candidate",
                    "extracted_fields": [],
                },
                {
                    "source_id": "src:da-lat:wiki:test2",
                    "destination_id": "da-lat",
                    "url": "https://example.com/same-url/?utm=source",
                    "publisher": "P2",
                    "data_type": "poi_info",
                    "license": "CC BY 4.0",
                    "retrieved_at": "2026-11-01",
                    "collector": "nhanhoaitran",
                    "status": "candidate",
                    "extracted_fields": [],
                },
            ],
        }
        self._write_yaml(data)
        errors = validate_inventory(self.file_path)
        self.assertTrue(any("Trùng lặp URL" in e for e in errors))

    def test_approved_without_reviewer_rejected(self):
        data = {
            "version": "1.0.0",
            "sources": [
                {
                    "source_id": "src:da-lat:wiki:test",
                    "destination_id": "da-lat",
                    "url": "https://example.com/no-reviewer",
                    "publisher": "Pub",
                    "data_type": "poi_info",
                    "license": "CC BY 4.0",
                    "retrieved_at": "2026-11-01",
                    "collector": "nhanhoaitran",
                    "status": "approved",
                    "extracted_fields": ["name_vi"],
                }
            ],
        }
        self._write_yaml(data)
        errors = validate_inventory(self.file_path)
        self.assertTrue(any("bắt buộc phải có 'reviewer'" in e for e in errors))

    def test_missing_license_rejected(self):
        data = {
            "version": "1.0.0",
            "sources": [
                {
                    "source_id": "src:da-lat:wiki:test",
                    "destination_id": "da-lat",
                    "url": "https://example.com/no-license",
                    "publisher": "Pub",
                    "data_type": "poi_info",
                    "license": "",
                    "retrieved_at": "2026-11-01",
                    "collector": "nhanhoaitran",
                    "status": "candidate",
                    "extracted_fields": [],
                }
            ],
        }
        self._write_yaml(data)
        errors = validate_inventory(self.file_path)
        self.assertTrue(any("Thiếu giấy phép 'license'" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
