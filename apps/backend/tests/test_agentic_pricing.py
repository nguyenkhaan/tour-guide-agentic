import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import AIMessage

from src.agentic.model.pricing import estimate_cost
from src.agentic.model.structured_output import provider_metadata


# Synthetic rates exercise arithmetic; they are not a real model's price card.
def _card(**overrides):
    return {
        "provider": "openrouter",
        "model": "synthetic/model-v1",
        "version": "synthetic-2026-11-30",
        "source_url": "https://openrouter.ai/api/v1/models",
        "verified_at": "2026-11-01T00:00:00Z",
        "input_usd_per_token": "0.000002",
        "cached_input_usd_per_token": "0.000001",
        "output_usd_per_token": "0.000004",
    } | overrides


class ModelPricingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "cards.json"
        self.patch = patch("src.agentic.model.pricing.PRICE_CARDS_PATH", self.path)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.usage = {
            "token_source": "provider",
            "input_tokens": 100,
            "cached_input_tokens": 40,
            "output_tokens": 20,
        }

    def write_cards(self, *cards):
        self.path.write_text(json.dumps({"schema_version": 1, "cards": cards}), encoding="utf-8")

    def estimate(self, **overrides):
        return estimate_cost("openrouter", "synthetic/model-v1", self.usage | overrides)

    def test_cached_input_is_subtracted_before_charging_uncached_rate(self):
        self.write_cards(_card())
        fields = self.estimate()
        self.assertAlmostEqual(fields["api_cost_usd"], 0.00024)
        self.assertEqual(fields["cost_status"], "estimated")
        self.assertEqual(fields["price_card_version"], "synthetic-2026-11-30")
        self.assertEqual(fields["source"], "https://openrouter.ai/api/v1/models")

    def test_verified_zero_rates_are_the_only_free_estimate(self):
        self.write_cards(
            _card(input_usd_per_token="0", output_usd_per_token="0", cached_input_usd_per_token="0")
        )
        self.assertEqual(self.estimate()["api_cost_usd"], 0)
        self.assertEqual(self.estimate()["cost_status"], "estimated")
        self.assertEqual(self.estimate()["billing_tier"], "free")

    def test_paid_card_with_zero_usage_does_not_claim_free_tier(self):
        self.write_cards(_card())
        fields = self.estimate(input_tokens=0, cached_input_tokens=0, output_tokens=0)
        self.assertEqual(fields["api_cost_usd"], 0)
        self.assertEqual(fields["billing_tier"], "paid")

    def test_missing_file_invalid_json_and_unknown_model_are_unavailable(self):
        self.assertEqual(self.estimate(), {"cost_status": "unavailable"})
        self.path.write_text("invalid json", encoding="utf-8")
        self.assertEqual(self.estimate(), {"cost_status": "unavailable"})
        self.write_cards(_card(model="other/model"))
        self.assertEqual(self.estimate(), {"cost_status": "unavailable"})

    def test_card_validation_rejects_unverified_or_invalid_rates(self):
        for changes in (
            {"source_url": "https://example.com/unverified"},
            {"verified_at": "2999-01-01T00:00:00Z"},
            {"verified_at": "2026-11-01"},
            {"version": ""},
            {"input_usd_per_token": "-1"},
            {"input_usd_per_token": "NaN"},
            {"input_usd_per_token": "Infinity"},
            {"input_usd_per_token": 0.001},
            {"provider": "openai"},
        ):
            with self.subTest(changes=changes):
                self.write_cards(_card(**changes))
                self.assertEqual(self.estimate(), {"cost_status": "unavailable"})

    def test_incomplete_or_invalid_usage_is_not_estimated(self):
        self.write_cards(_card())
        for changes in (
            {"input_tokens": None},
            {"output_tokens": None},
            {"cached_input_tokens": None},
            {"cached_input_tokens": 101},
            {"input_tokens": True},
            {"output_tokens": -1},
            {"token_source": "estimated"},
        ):
            with self.subTest(changes=changes):
                self.assertEqual(self.estimate(**changes), {"cost_status": "unavailable"})

    def test_cache_price_required_only_when_cache_is_used(self):
        self.write_cards(_card(cached_input_usd_per_token=None))
        self.assertEqual(self.estimate(), {"cost_status": "unavailable"})
        self.assertEqual(self.estimate(cached_input_tokens=0)["cost_status"], "estimated")

    def test_duplicate_cards_are_ambiguous_and_unavailable(self):
        self.write_cards(_card(), _card(version="other-version"))
        self.assertEqual(self.estimate(), {"cost_status": "unavailable"})

    def test_router_alias_and_other_providers_are_unavailable(self):
        self.write_cards(_card(model="openrouter/free"), _card())
        self.assertEqual(
            estimate_cost("openrouter", "openrouter/free", self.usage),
            {"cost_status": "unavailable"},
        )
        self.assertEqual(
            estimate_cost("openai", "synthetic/model-v1", self.usage),
            {"cost_status": "unavailable"},
        )

    def test_parse_failure_can_be_estimated_but_actual_provider_cost_wins(self):
        self.write_cards(_card())
        result = {
            "raw": AIMessage(
                content="private output",
                usage_metadata={
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "total_tokens": 120,
                    "input_token_details": {"cache_read": 40},
                },
                response_metadata={"model": "synthetic/model-v1"},
            ),
            "parsed": None,
            "parsing_error": ValueError("private error"),
        }
        fields = provider_metadata(result, "openrouter")
        self.assertEqual(fields["cost_status"], "estimated")
        self.assertAlmostEqual(fields["api_cost_usd"], 0.00024)
        result["raw"].response_metadata["cost"] = 0.123
        fields = provider_metadata(result, "openrouter")
        self.assertEqual(fields["cost_status"], "provider")
        self.assertEqual(fields["api_cost_usd"], 0.123)
        self.assertNotIn("price_card_version", fields)
        result["raw"].response_metadata["cost"] = -1
        self.assertEqual(provider_metadata(result, "openrouter")["cost_status"], "unavailable")
