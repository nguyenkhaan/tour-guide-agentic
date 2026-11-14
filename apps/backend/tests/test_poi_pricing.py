import unittest
from datetime import date

from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.workflows.planning.nodes.enrich_slots import _cost
from src.api.dtos.destination import (
    DestinationPoiSource,
    DestinationPoiSummary,
    DestinationTicketPriceRule,
)
from src.api.dtos.trip_profile import BudgetVnd, Travelers, TripProfile
from src.services.poi_pricing import quote_ticket_price


def _poi(*prices: DestinationTicketPriceRule) -> DestinationPoiSummary:
    return DestinationPoiSummary(
        poi_id="nha-trang:poi:003",
        destination_id="nha-trang",
        name_vi="VinWonders Nha Trang",
        name_en="VinWonders Nha Trang",
        category="sightseeing",
        lat=12.2189,
        lon=109.2436,
        source_urls=(
            DestinationPoiSource(
                source_id="src:nha-trang:poi:003:official-price-table",
                url="https://example.com/prices",
                license=None,
                status="approved",
            ),
        ),
        ticket_prices=prices,
        verified_at="2026-11-14",
    )


class PoiPricingTests(unittest.TestCase):
    def test_planner_prices_search_poi_without_converting_dto(self) -> None:
        source_id = "src:nha-trang:poi:003:official-price-table"
        poi = PoiSummary(
            destination_id="nha-trang",
            poi_id="nha-trang:poi:003",
            name_vi="VinWonders Nha Trang",
            name_en="VinWonders Nha Trang",
            category="sightseeing",
            opening_hours=None,
            opening_hours_status="unverified",
            ticket_price_vnd=None,
            price_status="unverified",
            source_urls=(
                DestinationPoiSource(
                    source_id=source_id,
                    url="https://example.com/prices",
                    license=None,
                    status="approved",
                ),
            ),
            ticket_prices=(
                DestinationTicketPriceRule(
                    label_vn="Người lớn",
                    price_vnd=800_000,
                    source_id=source_id,
                    price_status="verified",
                    traveler_group="adult",
                ),
            ),
            avg_visit_minutes=120,
            tags=(),
            source_url="https://example.com/prices",
            verified_at=date(2026, 11, 14),
        )
        profile = TripProfile(
            destination_id="nha-trang",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
            travelers=Travelers(adults=1),
            budget_vnd=BudgetVnd(total=2_000_000),
            route="plan",
        )

        self.assertEqual(_cost(poi, profile), (800_000, True))

    def test_height_tier_quote_requests_missing_child_height(self) -> None:
        quote = quote_ticket_price(
            _poi(
                DestinationTicketPriceRule(
                    label_vn="Trẻ từ 100 cm đến dưới 140 cm",
                    price_vnd=800_000,
                    source_id="src:nha-trang:poi:003:official-price-table",
                    price_status="verified",
                    min_height_cm=100,
                    max_height_cm_exclusive=140,
                )
            ),
            Travelers(adults=1, children=[7]),
        )

        self.assertEqual(quote.status, "needs_clarification")
        self.assertEqual(quote.missing_child_indexes, (0,))
        self.assertIsNone(quote.total_vnd)

    def test_height_tier_quote_uses_matching_rule(self) -> None:
        quote = quote_ticket_price(
            _poi(
                DestinationTicketPriceRule(
                    label_vn="Người lớn",
                    price_vnd=1_050_000,
                    source_id="src:nha-trang:poi:003:official-price-table",
                    price_status="verified",
                    traveler_group="adult",
                ),
                DestinationTicketPriceRule(
                    label_vn="Trẻ từ 100 cm đến dưới 140 cm",
                    price_vnd=800_000,
                    source_id="src:nha-trang:poi:003:official-price-table",
                    price_status="verified",
                    traveler_group="child",
                    min_height_cm=100,
                    max_height_cm_exclusive=140,
                ),
            ),
            Travelers(adults=1, children=[7], child_heights_cm=[120]),
        )

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 1_850_000)
        self.assertEqual(quote.missing_child_indexes, ())

    def test_verified_flat_adult_price_is_multiplied_without_fabricating_child_price(self) -> None:
        quote = quote_ticket_price(
            _poi(
                DestinationTicketPriceRule(
                    label_vn="Người lớn",
                    price_vnd=80_000,
                    source_id="src:nha-trang:poi:003:official-price-table",
                    price_status="verified",
                    traveler_group="adult",
                )
            ),
            Travelers(adults=2),
        )

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 160_000)
