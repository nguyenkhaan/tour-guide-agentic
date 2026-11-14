from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from src.api.dtos.destination import DestinationPoiSource, DestinationTicketPriceRule
from src.api.dtos.trip_profile import Travelers

PriceQuoteStatus = Literal["verified", "source_listed", "unverified", "needs_clarification"]


class PoiPriceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: PriceQuoteStatus
    total_vnd: int | None = Field(default=None, ge=0)
    missing_child_indexes: tuple[int, ...] = ()


class PricingPoi(Protocol):
    source_urls: tuple[DestinationPoiSource, ...]
    ticket_prices: tuple[DestinationTicketPriceRule, ...]


def _approved_rules(poi: PricingPoi) -> tuple[DestinationTicketPriceRule, ...]:
    sources = {source.source_id: source for source in poi.source_urls}
    return tuple(
        rule
        for rule in poi.ticket_prices
        if rule.price_status == "verified" and sources[rule.source_id].status == "approved"
    )


def _single_adult_rule(
    rules: tuple[DestinationTicketPriceRule, ...],
) -> DestinationTicketPriceRule | None:
    matches = tuple(
        rule
        for rule in rules
        if rule.traveler_group == "adult"
        and rule.min_height_cm is None
        and rule.max_height_cm_exclusive is None
    )
    return matches[0] if len(matches) == 1 else None


def _matching_child_rule(
    rules: tuple[DestinationTicketPriceRule, ...], height_cm: int
) -> DestinationTicketPriceRule | None:
    matches = tuple(
        rule
        for rule in rules
        if rule.traveler_group == "child"
        and (rule.min_height_cm is None or height_cm >= rule.min_height_cm)
        and (rule.max_height_cm_exclusive is None or height_cm < rule.max_height_cm_exclusive)
    )
    return matches[0] if len(matches) == 1 else None


def quote_ticket_price(poi: PricingPoi, travelers: Travelers) -> PoiPriceQuote:
    """Quote only an unambiguous, approved ticket table; never infer a fare tier."""
    rules = _approved_rules(poi)
    if not rules:
        status: PriceQuoteStatus = "source_listed" if poi.ticket_prices else "unverified"
        return PoiPriceQuote(status=status)

    has_height_tier = any(
        rule.min_height_cm is not None or rule.max_height_cm_exclusive is not None for rule in rules
    )
    if travelers.children and has_height_tier and not travelers.child_heights_cm:
        return PoiPriceQuote(
            status="needs_clarification",
            missing_child_indexes=tuple(range(len(travelers.children))),
        )

    adult_rule = _single_adult_rule(rules)
    if adult_rule is None:
        return PoiPriceQuote(status="unverified")

    total_vnd = adult_rule.price_vnd * travelers.adults
    if not travelers.children:
        return PoiPriceQuote(status="verified", total_vnd=total_vnd)

    heights = travelers.child_heights_cm
    if not heights:
        return PoiPriceQuote(status="unverified")
    missing_indexes = tuple(index for index, height in enumerate(heights) if height is None)
    if missing_indexes:
        return PoiPriceQuote(status="needs_clarification", missing_child_indexes=missing_indexes)

    for height in heights:
        assert height is not None
        child_rule = _matching_child_rule(rules, height)
        if child_rule is None:
            return PoiPriceQuote(status="unverified")
        total_vnd += child_rule.price_vnd
    return PoiPriceQuote(status="verified", total_vnd=total_vnd)
