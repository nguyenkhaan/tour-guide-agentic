"""Estimate text-token costs only from reviewed, versioned public price cards."""

import math
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)

PRICE_CARDS_PATH = Path(__file__).resolve().parents[5] / "data" / "model-price-cards.json"
PriceText = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=64)]


class ModelPriceCard(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: Literal["openrouter"]
    model: str = Field(min_length=1, max_length=255, pattern=r"^[\w./:@-]+$")
    version: str = Field(min_length=1, max_length=64, pattern=r"^[\w.:-]+$")
    source_url: Literal["https://openrouter.ai/api/v1/models"]
    verified_at: AwareDatetime
    input_usd_per_token: PriceText
    output_usd_per_token: PriceText
    cached_input_usd_per_token: PriceText | None = None

    @field_validator("input_usd_per_token", "output_usd_per_token", "cached_input_usd_per_token")
    @classmethod
    def valid_price(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                price = Decimal(value)
            except DecimalException:
                raise ValueError("Invalid public price") from None
            if value != value.strip() or not price.is_finite() or price < 0:
                raise ValueError("Invalid public price")
        return value

    @field_validator("verified_at")
    @classmethod
    def verified_in_past(cls, value: datetime) -> datetime:
        if value > datetime.now(UTC):
            raise ValueError("Price verification cannot be in the future")
        return value


class ModelPriceCards(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    cards: list[ModelPriceCard] = Field(max_length=100)


def estimate_cost(
    provider: str, model: str | None, usage: Mapping[str, object]
) -> dict[str, object]:
    """Use the response's concrete model and complete provider usage; never infer cache hits."""
    unavailable: dict[str, object] = {"cost_status": "unavailable"}
    if provider != "openrouter" or not model or model in {"openrouter/free", "openrouter/auto"}:
        return unavailable
    counts = [usage.get(key) for key in ("input_tokens", "cached_input_tokens", "output_tokens")]
    if usage.get("token_source") != "provider" or any(
        type(count) is not int or count < 0 for count in counts
    ):
        return unavailable
    input_tokens, cached_tokens, output_tokens = counts
    assert isinstance(input_tokens, int)
    assert isinstance(cached_tokens, int)
    assert isinstance(output_tokens, int)
    if cached_tokens > input_tokens:
        return unavailable
    try:
        cards = ModelPriceCards.model_validate_json(PRICE_CARDS_PATH.read_text(encoding="utf-8"))
        matching = [
            card for card in cards.cards if card.provider == provider and card.model == model
        ]
        if len(matching) != 1:
            return unavailable
        card = matching[0]
        if cached_tokens and card.cached_input_usd_per_token is None:
            return unavailable
        cost = Decimal(card.input_usd_per_token) * (input_tokens - cached_tokens)
        cost += Decimal(card.output_usd_per_token) * output_tokens
        if cached_tokens:
            assert card.cached_input_usd_per_token is not None
            cost += Decimal(card.cached_input_usd_per_token) * cached_tokens
        amount = float(cost)
        if not math.isfinite(amount) or (cost != 0 and amount == 0):
            return unavailable
    except (OSError, UnicodeError, ValidationError, DecimalException, OverflowError):
        return unavailable
    return {
        "api_cost_usd": amount,
        "cost_status": "estimated",
        "billing_tier": "free"
        if all(
            Decimal(rate) == 0
            for rate in (
                card.input_usd_per_token,
                card.output_usd_per_token,
                card.cached_input_usd_per_token or card.input_usd_per_token,
            )
        )
        else "paid",
        "price_card_version": card.version,
        "source": card.source_url,
        "fetched_at": card.verified_at,
    }
