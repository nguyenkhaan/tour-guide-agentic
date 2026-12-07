from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from src.shared.destination_dto import DestinationPoiSource, DestinationTicketPriceRule
from src.shared.trip_profile_dto import Travelers

PriceQuoteStatus = Literal["verified", "unverified", "needs_clarification"]


class PoiPriceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: PriceQuoteStatus
    total_vnd: int | None = Field(default=None, ge=0)
    missing_child_indexes: tuple[int, ...] = ()


class PricingPoi(Protocol):
    source_urls: tuple[DestinationPoiSource, ...]
    ticket_prices: tuple[DestinationTicketPriceRule, ...]


def _approved_rules(poi: PricingPoi) -> tuple[DestinationTicketPriceRule, ...]:
    """Verified rules from approved sources that name the traveler group they price.

    Rules without `traveler_group` (seniors, students, monks, conditional waivers) need
    eligibility the profile does not capture, so they never enter a default quote.
    """
    sources = {source.source_id: source for source in poi.source_urls}
    return tuple(
        rule
        for rule in poi.ticket_prices
        if rule.price_status == "verified"
        and rule.traveler_group is not None
        and sources[rule.source_id].status == "approved"
    )


def _has_height_band(rule: DestinationTicketPriceRule) -> bool:
    return rule.min_height_cm is not None or rule.max_height_cm_exclusive is not None


def _only(
    rules: tuple[DestinationTicketPriceRule, ...],
) -> DestinationTicketPriceRule | None:
    return rules[0] if len(rules) == 1 else None


def adult_ticket_rule(
    rules: tuple[DestinationTicketPriceRule, ...],
) -> DestinationTicketPriceRule | None:
    """The single adult fare, or the single all-traveler fare when no adult fare exists."""
    adult = tuple(rule for rule in rules if rule.traveler_group == "adult")
    if adult:
        return _only(adult)
    return _only(tuple(rule for rule in rules if rule.traveler_group == "all"))


def _child_rule_by_height(
    rules: tuple[DestinationTicketPriceRule, ...], height_cm: int
) -> DestinationTicketPriceRule | None:
    return _only(
        tuple(
            rule
            for rule in rules
            if _has_height_band(rule)
            and (rule.min_height_cm is None or height_cm >= rule.min_height_cm)
            and (rule.max_height_cm_exclusive is None or height_cm < rule.max_height_cm_exclusive)
        )
    )


def _flat_child_rule(
    rules: tuple[DestinationTicketPriceRule, ...],
) -> DestinationTicketPriceRule | None:
    child = tuple(rule for rule in rules if rule.traveler_group == "child")
    if child:
        return _only(child)
    return _only(tuple(rule for rule in rules if rule.traveler_group == "all"))


def quote_ticket_price(poi: PricingPoi, travelers: Travelers) -> PoiPriceQuote:
    """Quote only an unambiguous, approved ticket table; never infer a fare tier."""
    rules = _approved_rules(poi)
    if not rules:
        return PoiPriceQuote(status="unverified")

    adult_rule = adult_ticket_rule(rules)
    if adult_rule is None:
        return PoiPriceQuote(status="unverified")
    total_vnd = adult_rule.price_vnd * travelers.adults
    if not travelers.children:
        return PoiPriceQuote(status="verified", total_vnd=total_vnd)

    if not any(_has_height_band(rule) for rule in rules):
        child_rule = _flat_child_rule(rules)
        if child_rule is None:
            return PoiPriceQuote(status="unverified")
        return PoiPriceQuote(
            status="verified", total_vnd=total_vnd + child_rule.price_vnd * len(travelers.children)
        )

    heights = travelers.child_heights_cm or [None] * len(travelers.children)
    missing_indexes = tuple(index for index, height in enumerate(heights) if height is None)
    if missing_indexes:
        return PoiPriceQuote(status="needs_clarification", missing_child_indexes=missing_indexes)

    for height in heights:
        assert height is not None
        banded_rule = _child_rule_by_height(rules, height)
        if banded_rule is None:
            return PoiPriceQuote(status="unverified")
        total_vnd += banded_rule.price_vnd
    return PoiPriceQuote(status="verified", total_vnd=total_vnd)
