# Chỉ cho metadata trong allowlist đi vào trace, loại bỏ payload nhạy cảm.
import re
from collections.abc import Mapping
from hashlib import sha256

from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.poi_catalog import read_pois
from src.agentic.trace.events import TraceEventType, TracePayload, TraceStatus
from src.services.destination_registry import DestinationRegistry

_RESERVED_FIELDS = frozenset({"status", "duration_ms"})
_ALLOWED_METADATA_FIELDS = frozenset(TracePayload.model_fields) - _RESERVED_FIELDS

TOOL_PERMISSIONS = {
    "search_poi": "read",
    "get_poi": "read",
    "get_opening_hours": "read",
    "check_restricted_area": "read",
    "get_weather_forecast": "read",
    "get_travel_time": "read",
    "retrieve_knowledge": "read",
    "get_user_preferences": "read",
    "get_trip_context": "read",
    "validate_itinerary_candidate": "read",
    "memory_read": "read",
    "memory_write": "write",
    "search_availability": "read",
    "hold_booking": "write",
    "confirm_booking": "write",
    "cancel_booking": "write",
}
_POI_TOOLS = frozenset({"get_poi", "get_opening_hours", "check_restricted_area"})
DESTINATION_SCOPED_TOOLS = frozenset(
    {
        "search_poi",
        "get_poi",
        "get_opening_hours",
        "check_restricted_area",
        "get_weather_forecast",
        "get_travel_time",
        "retrieve_knowledge",
        "get_trip_context",
        "validate_itinerary_candidate",
        "search_availability",
        "hold_booking",
        "confirm_booking",
        "cancel_booking",
    }
)

# Model-authored rule names are untrusted text, even when they look like identifiers.
TRACE_RULES = frozenset(
    """
    tool_allowlist tool_destination_scope non_travel_output skill_actor_permission skill_allowlist skill_contract
    memory_write_authorization routing_no_provider_no_fresh_cache mock_booking
    trip_profile_schema narration_citations untrusted_document_injection
    review_fact_evidence review_travel_evidence
    review_output_invalid structured_output_invalid invalid_json schema_validation
    structured_parse_error structured_schema_error structured_shape_error structured_output_truncated
    destination_mismatch poi_namespace_invalid opening_hours_unverified outside_opening_hours
    weather_hazard_rain weather_hazard_thunderstorm restricted_area_active restricted_area_unknown
    invalid_time_window slot_overlap travel_time_unverified insufficient_travel_time
    walking_distance_unverified pace_time_exceeded pace_distance_exceeded budget_exceeded
    budget_incomplete cost_unverified active_restriction mobility_unverified age_suitability
    memory_preference_confirmation_required memory_constraint_conflict
    memory_walking_limit_exceeded memory_constraint_unverified day_out_of_range duplicate_day
    invalid_slot_time poi_not_found completed_slot_modified day_without_stops
    must_include_missing must_exclude_present lodging_hours_unverified
    lodging_checkin_before_verified_time lodging_checkout_after_verified_time
    lodging_missing_accommodation lodging_inconsistent_accommodation lodging_selected_mismatch
    lodging_missing_arrival lodging_arrival_order_invalid lodging_missing_return
    lodging_missing_departure lodging_missing_checkout lodging_return_after_checkout
""".split()
)


def require_trace_scope(
    *,
    event_type: TraceEventType,
    destination_id: str | None,
    tool_name: object,
) -> None:
    """Enforce that data-query tool_call traces carry a verified destination_id (D-29)."""
    if (
        event_type == "tool_call"
        and destination_id is None
        and isinstance(tool_name, str)
        and tool_name in DESTINATION_SCOPED_TOOLS
    ):
        raise ToolError("permission_denied", "trace")


def safe_trace_rule(value: object) -> str | None:
    return value if isinstance(value, str) and value in TRACE_RULES else None


def _safe_reference(value: str) -> str:
    if value in TRACE_RULES or re.fullmatch(r"slot-[0-9]{1,6}", value):
        return value
    return "ref:" + sha256(value.encode("utf-8")).hexdigest()[:24]


def _public_poi_id(
    value: object, registry: DestinationRegistry, cache: dict[str, set[str]]
) -> bool:
    if not isinstance(value, str) or len(value) > 128 or ":poi:" not in value:
        return False
    try:
        destination = value.split(":", 1)[0]
        if destination not in cache:
            cache[destination] = {item.poi_id for item in read_pois(registry, destination)}
        return value in cache[destination]
    except (ToolError, ValueError, OSError):
        return False


def _tool_summary(
    name: object,
    value: object,
    *,
    result: bool,
    registry: DestinationRegistry,
    cache: dict[str, set[str]],
) -> dict[str, object]:
    safe: dict[str, object] = {}
    if not isinstance(value, Mapping):
        return safe
    if result and value.get("status") in ("success", "error", "denied"):
        safe["status"] = value["status"]
    keys: tuple[str, ...] = (
        ("poi_id",) if name in _POI_TOOLS or name == "retrieve_knowledge" else ()
    )
    if name == "get_travel_time":
        keys = ("from_poi_id", "to_poi_id")
        if value.get("mode") in ("walking", "driving"):
            safe["mode"] = value["mode"]
    for key in keys:
        if _public_poi_id(value.get(key), registry, cache):
            safe[key] = value[key]
    if name == "search_poi":
        if not result and type(value.get("limit")) is int and 1 <= value["limit"] <= 30:
            safe["limit"] = value["limit"]
        ids = value.get("poi_ids")
        if result and isinstance(ids, (tuple, list)) and len(ids) <= 30:
            public_ids = [poi_id for poi_id in ids if _public_poi_id(poi_id, registry, cache)]
            if len(public_ids) == len(ids):
                safe["poi_ids"] = public_ids
                safe["item_count"] = len(public_ids)
    if name == "get_weather_forecast" and result and value.get("hour_count") == 24:
        safe["hour_count"] = 24
    if name == "retrieve_knowledge" and result and type(value.get("item_count")) is int:
        if 0 <= value["item_count"] <= 5:
            safe["item_count"] = value["item_count"]
    return safe


def build_trace_payload(
    *,
    status: TraceStatus,
    duration_ms: float,
    metadata: Mapping[str, object],
) -> TracePayload:
    safe_metadata = {
        key: value for key, value in metadata.items() if key in _ALLOWED_METADATA_FIELDS
    }
    if "rule" in safe_metadata:
        safe_metadata["rule"] = safe_trace_rule(safe_metadata["rule"])
    for key in ("violation_refs", "citation_refs"):
        references = safe_metadata.get(key)
        if isinstance(references, (tuple, list)):
            safe_metadata[key] = tuple(
                _safe_reference(value) for value in references if isinstance(value, str)
            )
    poi_cache: dict[str, set[str]] = {}
    registry: DestinationRegistry | None = None
    for key in ("arguments_redacted", "result_summary"):
        if key in safe_metadata:
            if registry is None:
                registry = DestinationRegistry()
            safe_metadata[key] = _tool_summary(
                safe_metadata.get("tool_name"),
                safe_metadata[key],
                result=key == "result_summary",
                registry=registry,
                cache=poi_cache,
            )

    return TracePayload.model_validate(
        {
            "status": status,
            "duration_ms": max(duration_ms, 0.0),
            **safe_metadata,
        }
    )
