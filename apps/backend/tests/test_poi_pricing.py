import unittest
from datetime import date
from typing import Literal

from src.agentic.tools.search_poi.contract import PoiSummary
from src.agentic.workflows.planning.nodes.enrich_slots import _cost
from src.services.poi_pricing import quote_ticket_price
from src.shared.destination_dto import (
    DestinationPoiSource,
    DestinationPoiSummary,
    DestinationTicketPriceRule,
)
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile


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


def _rule(
    label: str,
    price: int,
    group: Literal["adult", "child", "all"] | None,
    min_height: int | None = None,
    max_height: int | None = None,
) -> DestinationTicketPriceRule:
    return DestinationTicketPriceRule(
        label_vn=label,
        price_vnd=price,
        source_id="src:nha-trang:poi:003:official-price-table",
        price_status="verified",
        traveler_group=group,
        min_height_cm=min_height,
        max_height_cm_exclusive=max_height,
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
                _rule("Người lớn", 1_050_000, "adult"),
                _rule("Trẻ từ 100 cm đến dưới 140 cm", 800_000, "child", 100, 140),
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

    def test_free_all_traveler_fare_is_verified_zero(self) -> None:
        quote = quote_ticket_price(_poi(_rule("Vé tham quan ga", 0, "all")), Travelers(adults=2))

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 0)

    def test_all_traveler_fare_applies_to_children(self) -> None:
        quote = quote_ticket_price(
            _poi(_rule("Vé tham quan", 25_000, "all")), Travelers(adults=2, children=[8, 5])
        )

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 100_000)

    def test_flat_child_fare_is_used_without_heights(self) -> None:
        quote = quote_ticket_price(
            _poi(_rule("Người lớn", 80_000, "adult"), _rule("Trẻ em", 50_000, "child")),
            Travelers(adults=2, children=[8]),
        )

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 210_000)

    def test_children_are_not_priced_from_adult_only_table(self) -> None:
        quote = quote_ticket_price(
            _poi(_rule("Người lớn", 40_000, "adult"), _rule("Trẻ em dưới 6 tuổi", 0, None)),
            Travelers(adults=1, children=[8]),
        )

        self.assertEqual(quote.status, "unverified")
        self.assertIsNone(quote.total_vnd)

    def test_rules_without_traveler_group_never_enter_quote(self) -> None:
        quote = quote_ticket_price(
            _poi(_rule("Người cao tuổi trên 65 tuổi", 190_000, None)), Travelers(adults=1)
        )

        self.assertEqual(quote.status, "unverified")

    def test_multiple_adult_packages_are_ambiguous(self) -> None:
        quote = quote_ticket_price(
            _poi(_rule("Gói A", 540_000, "adult", 140), _rule("Gói B", 430_000, "adult", 140)),
            Travelers(adults=1),
        )

        self.assertEqual(quote.status, "unverified")

    def test_tall_child_uses_height_banded_adult_fare(self) -> None:
        quote = quote_ticket_price(
            _poi(
                _rule("Người từ 140 cm", 1_050_000, "adult", 140),
                _rule("Trẻ từ 100 cm đến dưới 140 cm", 800_000, "child", 100, 140),
                _rule("Trẻ dưới 100 cm", 0, "child", None, 100),
            ),
            Travelers(adults=1, children=[12, 3], child_heights_cm=[150, 95]),
        )

        self.assertEqual(quote.status, "verified")
        self.assertEqual(quote.total_vnd, 2_100_000)

    def test_unapproved_source_is_not_quoted(self) -> None:
        poi = _poi(_rule("Vé tham quan", 25_000, "all"))
        poi = poi.model_copy(
            update={
                "source_urls": (poi.source_urls[0].model_copy(update={"status": "needs_review"}),)
            }
        )

        self.assertEqual(quote_ticket_price(poi, Travelers(adults=1)).status, "unverified")
