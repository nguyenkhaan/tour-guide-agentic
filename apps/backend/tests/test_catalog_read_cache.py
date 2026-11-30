import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from src.services.destination_registry import (
    DestinationRegistry,
    _parsed_catalog_yaml,
    _read_catalog_yaml,
)


class CatalogReadCacheTests(unittest.TestCase):
    def tearDown(self):
        _parsed_catalog_yaml.cache_clear()

    def test_unchanged_file_parses_once_and_callers_cannot_mutate_cached_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "public.yaml"
            path.write_text("pois:\n- name: original\n", encoding="utf-8")
            with patch(
                "src.services.destination_registry.yaml.safe_load", wraps=yaml.safe_load
            ) as parse:
                first = _read_catalog_yaml(path)
                first["pois"][0]["name"] = "changed by caller"
                self.assertEqual(_read_catalog_yaml(path)["pois"][0]["name"], "original")
                self.assertEqual(parse.call_count, 1)

    def test_file_update_invalidates_cache_and_invalid_yaml_still_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "public.yaml"
            path.write_text("sources: []\n", encoding="utf-8")
            self.assertEqual(_read_catalog_yaml(path), {"sources": []})
            path.write_text("sources: [updated]\n", encoding="utf-8")
            self.assertEqual(_read_catalog_yaml(path), {"sources": ["updated"]})
            path.write_text("sources: [\n", encoding="utf-8")
            with self.assertRaises(yaml.YAMLError):
                _read_catalog_yaml(path)

    def test_real_catalog_results_remain_equal_and_isolated_between_calls(self):
        registry = DestinationRegistry()
        first = registry.list_pois("da-lat")
        second = registry.list_pois("da-lat")
        self.assertEqual(first, second)
        first[0]["name_vi"] = "caller mutation"
        self.assertNotEqual(first, registry.list_pois("da-lat"))
