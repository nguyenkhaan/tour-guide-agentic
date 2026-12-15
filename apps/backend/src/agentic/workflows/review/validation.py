"""Deterministic report checks against backend facts, independent of model instructions."""

from dataclasses import dataclass
from datetime import date, time
from typing import Any

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.shared.contract import ToolError
from src.services.itinerary_validator import ItineraryValidator, is_within_opening_hours
from src.shared.itinerary_dto import SlotDTO
from src.shared.review_dto import ReviewFindingResponse, ReviewReportResponse

TRAVEL_UNVERIFIED_RULE = "travel_time_unverified"
ACTIVE_RESTRICTION_RULE = "active_restriction"
FACT_RULE_OWNERS = {
    "outside_opening_hours": "local_expert",
    "cost_unverified": "budget_checker",
    "budget_exceeded": "budget_checker",
    ACTIVE_RESTRICTION_RULE: "safety_reviewer",
    "weather_hazard_rain": "safety_reviewer",
    "weather_hazard_thunderstorm": "safety_reviewer",
}
_YOUNG_CHILD_MAX_AGE = 6
_CHILD_UNSAFE_TAGS = frozenset({"adventure", "climbing", "trekking", "canyoning", "rafting"})
_ELDERLY_UNSAFE_TAGS = frozenset(
    {"adventure", "climbing", "trekking", "rocks", "waterfall", "canyoning", "rafting"}
)


class ReviewFactError(ToolError):
    def __init__(self, slot_ref: str) -> None:
        super().__init__("invalid_data", "review_fact_evidence")
        self.slot_ref = slot_ref


@dataclass(frozen=True)
class RequiredFinding:
    rule: str
    slot_ref: str
    high: bool = False


def within_verified_hours(
    day: dict[str, Any], slot: dict[str, Any], poi: dict[str, Any]
) -> bool | None:
    if poi.get("opening_hours_status") != "verified" or not poi.get("opening_hours"):
        return None
    if not slot.get("start_time") or not slot.get("end_time"):
        return None
    return is_within_opening_hours(
        poi["opening_hours"],
        date.fromisoformat(day["date"]),
        time.fromisoformat(slot["start_time"]),
        time.fromisoformat(slot["end_time"]),
    )


def required_fact_findings(
    reviewer: str, itinerary: dict[str, Any], facts: dict[str, Any]
) -> tuple[RequiredFinding, ...]:
    required: list[RequiredFinding] = []
    slots = {slot["slot_id"]: (day, slot) for day in itinerary["days"] for slot in day["slots"]}
    if reviewer == "local_expert":
        for item in facts["slots"]:
            within = item.get("within_verified_opening_hours")
            if within is False:
                required.append(RequiredFinding("outside_opening_hours", item["slot_id"]))
                continue
            if within is not None:
                continue
            ref = item["slot_id"]
            if ref in slots and within_verified_hours(*slots[ref], item.get("poi") or {}) is False:
                required.append(RequiredFinding("outside_opening_hours", ref))
    elif reviewer == "budget_checker":
        known = []
        for item in facts["slots"]:
            cost = item.get("cost_vnd")
            if type(cost) is not int or cost < 0 or item.get("price_status") != "verified":
                required.append(RequiredFinding("cost_unverified", item["slot_id"]))
            else:
                known.append((item["slot_id"], cost))
        budget = (facts.get("budget") or {}).get("total")
        if type(budget) is int and sum(cost for _, cost in known) > budget:
            required.append(
                RequiredFinding("budget_exceeded", next(ref for ref, cost in known if cost > 0))
            )
    elif reviewer == "safety_reviewer":
        validator = ItineraryValidator()
        travelers = facts.get("travelers") or {}
        children = travelers.get("children") or []
        has_young_child = any(type(age) is int and age <= _YOUNG_CHILD_MAX_AGE for age in children)
        has_elderly = (
            bool(travelers.get("elderly") or travelers.get("has_elderly"))
            or (type(travelers.get("seniors")) is int and travelers["seniors"] > 0)
            or (
                type(travelers.get("adults_aged_65_plus")) is int
                and travelers["adults_aged_65_plus"] > 0
            )
        )
        for item in facts["slots"]:
            ref = item["slot_id"]
            restriction = item.get("restriction") or {}
            if restriction.get("status") == "active" or any(
                area.get("status") == "active" for area in restriction.get("matched_areas", [])
            ):
                required.append(RequiredFinding(ACTIVE_RESTRICTION_RULE, ref, True))
            if travelers.get("mobility_requires_confirmation"):
                required.append(RequiredFinding("mobility_unverified", ref))
            poi = item.get("poi") or {}
            poi_tags = {tag.lower() for tag in (poi.get("tags") or ()) if isinstance(tag, str)}
            if has_young_child and (poi_tags & _CHILD_UNSAFE_TAGS):
                required.append(RequiredFinding("child_safety", ref))
            if has_elderly and (poi_tags & _ELDERLY_UNSAFE_TAGS):
                required.append(RequiredFinding("elderly_safety", ref))
            day, raw_slot = slots[ref]
            weather = (facts.get("weather") or {}).get(day["date"], {})
            if weather.get("status") == "unavailable" or not weather.get("hours"):
                continue
            forecast = WeatherForecastOutput.model_validate(weather)
            # Reuse the approved deterministic weather rules and thresholds (D-07).
            slot = SlotDTO.model_validate(raw_slot)
            for violation in validator._validate_slot_weather(forecast.date, forecast, slot):
                required.append(RequiredFinding(violation.rule, ref, True))
    return tuple(required)


def validate_fact_verdict(
    report: ReviewReportResponse, required: tuple[RequiredFinding, ...]
) -> None:
    verified = {(item.rule, item.slot_ref) for item in required}
    for finding in report.findings:
        if finding.rule == TRAVEL_UNVERIFIED_RULE and report.reviewer != "local_expert":
            raise ReviewFactError(finding.slot_ref)
        owner = FACT_RULE_OWNERS.get(finding.rule)
        if owner and (owner != report.reviewer or (finding.rule, finding.slot_ref) not in verified):
            raise ReviewFactError(finding.slot_ref)
    for expected in required:
        if report.verdict != "request_changes" or not any(
            finding.rule == expected.rule
            and finding.slot_ref == expected.slot_ref
            and (not expected.high or finding.severity == "high")
            for finding in report.findings
        ):
            raise ReviewFactError(expected.slot_ref)


def unverified_travel_slots(itinerary: dict[str, Any], facts: dict[str, Any]) -> tuple[str, ...]:
    """Only transitions inside a day require a travel leg; never flag its first stop."""
    evidence = {item["slot_id"]: item.get("travel") for item in facts.get("slots", [])}
    required = []
    for day in itinerary["days"]:
        for slot in day["slots"][1:]:
            travel = evidence.get(slot["slot_id"])
            # Original schedule must also have a verified duration. A fresh tool
            # result alone does not update the persisted itinerary's travel fields.
            if (
                slot.get("travel_status") != "verified"
                or slot.get("travel_minutes_from_prev") is None
                or not isinstance(travel, dict)
                or travel.get("status") == "unavailable"
                or type(travel.get("minutes")) is not int
                or travel["minutes"] <= 0
            ):
                required.append(slot["slot_id"])
    return tuple(required)


class ReviewTravelError(ToolError):
    def __init__(self, refs: set[str]) -> None:
        super().__init__("invalid_data", "review_travel_evidence")
        self.slot_refs = tuple(sorted(refs))


def validate_travel_verdict(report: ReviewReportResponse, required: tuple[str, ...]) -> None:
    if report.reviewer != "local_expert":
        return
    covered = {
        finding.slot_ref for finding in report.findings if finding.rule == TRAVEL_UNVERIFIED_RULE
    }
    mismatches = set(required) ^ covered
    if mismatches or (required and report.verdict != "request_changes"):
        raise ReviewTravelError(mismatches or set(required))


def merge_repeated_fact_findings(
    report: ReviewReportResponse, facts: tuple[RequiredFinding, ...], travel: tuple[str, ...]
) -> ReviewReportResponse:
    """One verified defect per rule and slot. Keep the strongest finding and its advice."""
    known = {(item.rule, item.slot_ref) for item in facts}
    known.update((TRAVEL_UNVERIFIED_RULE, ref) for ref in travel)
    severity = {"low": 0, "medium": 1, "high": 2}
    positions: dict[tuple[str, str], int] = {}
    findings: list[ReviewFindingResponse] = []
    for item in report.findings:
        key = (item.rule, item.slot_ref)
        if key in positions:
            index = positions[key]
            if severity[item.severity] > severity[findings[index].severity]:
                findings[index] = item
        else:
            if key in known:
                positions[key] = len(findings)
            findings.append(item)
    return report.model_copy(update={"findings": tuple(findings)})
