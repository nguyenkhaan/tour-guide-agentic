"""Structured scope decision and field-level POI provenance contracts for Place Q&A (D-29)."""

from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, ValidationError, field_validator

from src.agentic.workflows.narration.graph import INJECTED_DIRECTIVE, CatalogEvidenceHit
from src.modules.narration.narration_dto import Language
from src.services.destination_registry import DestinationRegistry
from src.shared.destination_dto import DestinationId

# Place Q&A is strictly a place knowledge tool — never add greeting or thanks routes here.
PlaceQaRoute = Literal["knowledge", "clarification", "out_of_scope"]
PlaceQaOutOfScopeReason = Literal["general_out_of_scope", "trip_or_booking"]
PlaceQaFactField = Literal[
    "ticket_price",
    "opening_hours",
    "visit_duration",
    "access_status",
    "star_rating",
]
PlaceQaFactStatus = Literal["verified", "unverified", "conflicting"]

# Fixed scope notice mandated by Task 5 / D-29 Acceptance Criteria.
PLACE_QA_OUT_OF_SCOPE_NOTICE = (
    "Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm."
)
PLACE_QA_TRIP_GUIDANCE_VI = (
    "Cẩm nang chỉ hỗ trợ hỏi đáp về địa điểm. Để xem, chỉnh sửa lịch trình hoặc đặt chỗ, "
    "vui lòng mở Trợ lý chuyến đi."
)
PLACE_QA_TRIP_GUIDANCE_EN = (
    "Place Guide only answers questions about places. Please open Trip Assistant "
    "for itineraries, schedules, or bookings."
)
PLACE_QA_CLARIFICATION_DEFAULT_VI = (
    "Bạn muốn hỏi thông tin gì và về địa điểm nào? Vui lòng nêu rõ hơn."
)
PLACE_QA_CLARIFICATION_DEFAULT_EN = (
    "Which place and what information are you asking about? Please clarify."
)

_PLACEHOLDER_PUBLISHERS = frozenset(
    {
        "unreviewed source listed by poi data",
        "backend",
        "unknown",
        "internal",
    }
)
_FIELD_SECTION_LABELS: dict[PlaceQaFactField, str] = {
    "ticket_price": "Giá vé",
    "opening_hours": "Giờ mở cửa",
    "visit_duration": "Thời lượng tham quan",
    "access_status": "Trạng thái tiếp cận",
    "star_rating": "Hạng sao",
}


class PlaceQaDecision(BaseModel):
    """Structured output of the Place Q&A scope gate (runs before resolver and RAG)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    route: PlaceQaRoute
    out_of_scope_reason: PlaceQaOutOfScopeReason | None = None
    extracted_question: str | None = Field(default=None, max_length=500)
    clarification_message: str | None = Field(default=None, max_length=500)

    @field_validator("extracted_question", "clarification_message")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


def place_qa_notice_for(decision: PlaceQaDecision, *, language: Language = "vi") -> str:
    """Return the exact deterministic scope notice for an out_of_scope decision."""
    if decision.out_of_scope_reason == "trip_or_booking":
        return PLACE_QA_TRIP_GUIDANCE_EN if language == "en" else PLACE_QA_TRIP_GUIDANCE_VI
    return PLACE_QA_OUT_OF_SCOPE_NOTICE


class PoiFactEvidence(BaseModel):
    """Server-owned evidence projection for one POI catalog field with explicit field provenance."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1)
    destination_id: DestinationId
    poi_id: str = Field(min_length=1)
    poi_name: str = Field(min_length=1)
    source_type: Literal["poi_catalog"] = "poi_catalog"
    field: PlaceQaFactField
    status: PlaceQaFactStatus
    value: str | None = None
    quote: str = Field(min_length=1)
    source_id: str | None = None
    source_url: HttpUrl | None = None
    source_label: str | None = None
    verified_at: str | None = None

    def to_evidence_hit(self) -> CatalogEvidenceHit:
        """Convert a verified field fact into a citable CatalogEvidenceHit for NarrationGraph."""
        if (
            self.status != "verified"
            or self.source_url is None
            or self.source_id is None
            or not self.source_label
        ):
            raise ValueError("Only verified POI facts with explicit source provenance are citable")
        return CatalogEvidenceHit(
            chunk_id=self.evidence_id,
            evidence_id=self.evidence_id,
            destination_id=self.destination_id,
            poi_id=self.poi_id,
            doc_id=f"{self.poi_id}:{self.field}",
            section=f"{self.poi_name} · {_FIELD_SECTION_LABELS[self.field]}",
            title=self.poi_name,
            text=self.quote,
            field=self.field,
            source_id=self.source_id,
            source_url=self.source_url,
            source_label=self.source_label,
            verified_at=self.verified_at,
        )


def _safe_source_label(inv: dict[str, Any], url: str) -> str:
    publisher = str(inv.get("publisher") or "").strip()
    if publisher and publisher.casefold() not in _PLACEHOLDER_PUBLISHERS:
        return publisher
    host = (urlsplit(url).hostname or "").strip()
    return host or str(inv.get("source_id") or "verified-source")


def _validated_http_url(raw_url: str) -> HttpUrl | None:
    try:
        parsed = urlsplit(raw_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username or parsed.password:
            return None
        return HttpUrl(raw_url)
    except ValidationError:
        return None


def _source_supports_field(
    inv: dict[str, Any],
    *,
    allowed_fields: set[str],
    allowed_data_types: set[str],
) -> bool:
    if inv.get("status") != "approved":
        return False
    extracted = {str(item) for item in (inv.get("extracted_fields") or ()) if isinstance(item, str)}
    if extracted & allowed_fields:
        return True
    return str(inv.get("data_type") or "") in allowed_data_types


def _verified_inventory_match(
    poi_sources: dict[str, str],
    inventory: dict[str, dict[str, Any]],
    source_id: str,
    *,
    allowed_fields: set[str],
    allowed_data_types: set[str],
) -> tuple[dict[str, Any], HttpUrl] | None:
    poi_url = poi_sources.get(source_id)
    inv = inventory.get(source_id)
    if poi_url is None or inv is None:
        return None
    inv_url = str(inv.get("url") or "").strip()
    if inv_url.rstrip("/") != poi_url.rstrip("/"):
        return None
    if not _source_supports_field(
        inv, allowed_fields=allowed_fields, allowed_data_types=allowed_data_types
    ):
        return None
    validated_url = _validated_http_url(inv_url)
    if validated_url is None:
        return None
    return inv, validated_url


def _format_vnd(amount: int) -> str:
    if amount == 0:
        return "0 VND (miễn phí theo nguồn xác minh)"
    return f"{amount:,} VND".replace(",", ".")


def project_poi_fact_evidence(
    destinations: DestinationRegistry,
    destination_id: str,
    poi_id: str,
) -> tuple[PoiFactEvidence, ...]:
    """Deterministically project POI catalog fields with strict field-level provenance.

    General ``source_urls`` never automatically prove ``opening_hours`` or ``ticket_price``.
    Null values stay ``unverified`` (never interpreted as free or closed).
    """
    if not poi_id.startswith(f"{destination_id}:poi:"):
        return ()
    try:
        pois = destinations.list_pois(destination_id)
        inventory = destinations.get_source_inventory(destination_id)
    except ValueError:
        return ()
    poi = next(
        (
            item
            for item in pois
            if item.get("poi_id") == poi_id and item.get("destination_id") == destination_id
        ),
        None,
    )
    if poi is None:
        return ()

    poi_name = str(poi.get("name_vi") or poi.get("name_en") or poi_id)
    verified_at = str(poi.get("verified_at") or "").strip() or None
    poi_sources = {
        str(entry["source_id"]): str(entry["url"])
        for entry in (poi.get("source_urls") or ())
        if isinstance(entry, dict) and entry.get("source_id") and entry.get("url")
    }
    facts: list[PoiFactEvidence] = []

    # 1. Opening hours — requires an approved source explicitly supporting opening_hours.
    raw_hours = str(poi.get("opening_hours") or "").strip() or None
    hours_status = poi.get("opening_hours_status")
    hours_matches: list[tuple[str, dict[str, Any], HttpUrl]] = []
    if raw_hours and hours_status == "verified" and not INJECTED_DIRECTIVE.search(raw_hours):
        for source_id in poi_sources:
            match = _verified_inventory_match(
                poi_sources,
                inventory,
                source_id,
                allowed_fields={"opening_hours"},
                allowed_data_types={"opening_hours"},
            )
            if match is not None:
                hours_matches.append((source_id, match[0], match[1]))

    if len(hours_matches) == 1 and raw_hours is not None:
        h_source_id, h_inv, h_url = hours_matches[0]
        facts.append(
            PoiFactEvidence(
                evidence_id=f"{destination_id}:fact:{poi_id}:opening_hours:{h_source_id}",
                destination_id=destination_id,
                poi_id=poi_id,
                poi_name=poi_name,
                field="opening_hours",
                status="verified",
                value=raw_hours,
                quote=f"{poi_name}: Giờ mở cửa {raw_hours}.",
                source_id=h_source_id,
                source_url=h_url,
                source_label=_safe_source_label(h_inv, str(h_url)),
                verified_at=str(h_inv.get("retrieved_at") or verified_at or "") or None,
            )
        )
    elif len(hours_matches) > 1:
        facts.append(
            PoiFactEvidence(
                evidence_id=f"{destination_id}:fact:{poi_id}:opening_hours:conflicting",
                destination_id=destination_id,
                poi_id=poi_id,
                poi_name=poi_name,
                field="opening_hours",
                status="conflicting",
                value=None,
                quote=f"{poi_name}: Có nhiều nguồn giờ mở cửa cần đối chiếu thêm.",
                source_id=None,
                source_url=None,
                source_label=None,
                verified_at=None,
            )
        )
    else:
        facts.append(
            PoiFactEvidence(
                evidence_id=f"{destination_id}:fact:{poi_id}:opening_hours:unverified",
                destination_id=destination_id,
                poi_id=poi_id,
                poi_name=poi_name,
                field="opening_hours",
                status="unverified",
                value=None,
                quote=f"{poi_name}: Giờ mở cửa chưa có nguồn xác minh theo trường.",
                source_id=None,
                source_url=None,
                source_label=None,
                verified_at=None,
            )
        )

    # 2. Ticket price — requires verified rule(s) with explicit approved price provenance.
    price_rules = [
        rule
        for rule in (poi.get("ticket_prices") or ())
        if isinstance(rule, dict)
        and rule.get("price_status") == "verified"
        and isinstance(rule.get("price_vnd"), int)
        and rule.get("source_id")
    ]
    verified_rules_by_source: dict[str, tuple[dict[str, Any], HttpUrl, list[dict[str, Any]]]] = {}
    group_prices: dict[tuple[str | None, int | None, int | None], set[int]] = {}
    for rule in price_rules:
        source_id = str(rule["source_id"])
        match = _verified_inventory_match(
            poi_sources,
            inventory,
            source_id,
            allowed_fields={
                "ticket_price_vnd",
                "ticket_prices",
                "price_range_vnd",
                "ticket_price_range_vnd",
            },
            allowed_data_types={"ticket_price"},
        )
        if match is None:
            continue
        label = str(rule.get("label_vn") or "")
        if INJECTED_DIRECTIVE.search(label):
            continue
        group_key = (
            rule.get("traveler_group"),
            rule.get("min_height_cm"),
            rule.get("max_height_cm_exclusive"),
        )
        group_prices.setdefault(group_key, set()).add(int(rule["price_vnd"]))
        if source_id not in verified_rules_by_source:
            verified_rules_by_source[source_id] = (match[0], match[1], [])
        verified_rules_by_source[source_id][2].append(rule)

    has_price_conflict = any(len(values) > 1 for values in group_prices.values())
    if has_price_conflict:
        facts.append(
            PoiFactEvidence(
                evidence_id=f"{destination_id}:fact:{poi_id}:ticket_price:conflicting",
                destination_id=destination_id,
                poi_id=poi_id,
                poi_name=poi_name,
                field="ticket_price",
                status="conflicting",
                value=None,
                quote=f"{poi_name}: Có sự mâu thuẫn giá vé giữa các nguồn xác minh.",
                source_id=None,
                source_url=None,
                source_label=None,
                verified_at=None,
            )
        )
    elif verified_rules_by_source:
        for p_source_id, (p_inv, p_url, rules) in verified_rules_by_source.items():
            parts = [
                f"{str(rule['label_vn']).strip()}: {_format_vnd(int(rule['price_vnd']))}"
                for rule in rules
            ]
            summary_val = "; ".join(parts)
            facts.append(
                PoiFactEvidence(
                    evidence_id=f"{destination_id}:fact:{poi_id}:ticket_price:{p_source_id}",
                    destination_id=destination_id,
                    poi_id=poi_id,
                    poi_name=poi_name,
                    field="ticket_price",
                    status="verified",
                    value=summary_val,
                    quote=f"{poi_name}: Giá vé tham khảo xác minh — {summary_val}.",
                    source_id=p_source_id,
                    source_url=p_url,
                    source_label=_safe_source_label(p_inv, str(p_url)),
                    verified_at=str(p_inv.get("retrieved_at") or verified_at or "") or None,
                )
            )
    else:
        facts.append(
            PoiFactEvidence(
                evidence_id=f"{destination_id}:fact:{poi_id}:ticket_price:unverified",
                destination_id=destination_id,
                poi_id=poi_id,
                poi_name=poi_name,
                field="ticket_price",
                status="unverified",
                value=None,
                quote=f"{poi_name}: Giá vé chưa có nguồn xác minh.",
                source_id=None,
                source_url=None,
                source_label=None,
                verified_at=None,
            )
        )

    return tuple(facts)
