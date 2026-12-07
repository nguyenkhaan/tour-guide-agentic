"""Deterministic report checks against backend facts, independent of model instructions."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.shared.contract import ToolError
from src.services.itinerary_validator import ItineraryValidator, is_within_opening_hours
from src.shared.itinerary_dto import SlotDTO
from src.shared.review_dto import ReviewReportResponse

TRAVEL_UNVERIFIED_RULE = "travel_time_unverified"
_YOUNG_CHILD_MAX_AGE = 6
_CHILD_UNSAFE_TAGS = frozenset({"adventure", "climbing", "trekking", "canyoning", "rafting"})
_ELDERLY_UNSAFE_TAGS = frozenset(
    {"adventure", "climbing", "trekking", "rocks", "waterfall", "canyoning", "rafting"}
)


@dataclass(frozen=True)
class RequiredFinding:
    rule: str
    slot_ref: str
    high: bool = False


def required_fact_findings(
    reviewer: str, itinerary: dict[str, Any], facts: dict[str, Any]
) -> tuple[RequiredFinding, ...]:
    required: list[RequiredFinding] = []
    slots = {slot["slot_id"]: (day, slot) for day in itinerary["days"] for slot in day["slots"]}
    if reviewer == "budget_checker":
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
    elif reviewer == "local_expert":
        for item in facts["slots"]:
            ref = item["slot_id"]
            poi = item.get("poi") or {}
            opening_hours = poi.get("opening_hours")
            if poi.get("opening_hours_status") != "verified" or not isinstance(opening_hours, str):
                continue
            if ref not in slots:
                continue
            day, raw_slot = slots[ref]
            slot = SlotDTO.model_validate(raw_slot)
            if (
                is_within_opening_hours(
                    opening_hours,
                    date.fromisoformat(day["date"]),
                    slot.start_time,
                    slot.end_time,
                )
                is False
            ):
                required.append(RequiredFinding("outside_opening_hours", ref))
    elif reviewer == "safety_reviewer":
        validator = ItineraryValidator()
        travelers = facts.get("travelers") or {}
        children = travelers.get("children") or []
        has_young_child = any(type(age) is int and age <= _YOUNG_CHILD_MAX_AGE for age in children)
        has_elderly = bool(travelers.get("elderly") or travelers.get("has_elderly")) or (
            type(travelers.get("seniors")) is int and travelers["seniors"] > 0
        )
        for item in facts["slots"]:
            ref = item["slot_id"]
            restriction = item.get("restriction") or {}
            if restriction.get("status") == "active" or any(
                area.get("status") == "active" for area in restriction.get("matched_areas", [])
            ):
                required.append(RequiredFinding("active_restriction", ref, True))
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
    for expected in required:
        if report.verdict != "request_changes" or not any(
            finding.rule == expected.rule
            and finding.slot_ref == expected.slot_ref
            and (not expected.high or finding.severity == "high")
            for finding in report.findings
        ):
            raise ToolError("invalid_data", "review_fact_evidence")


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


def validate_travel_verdict(report: ReviewReportResponse, required: tuple[str, ...]) -> None:
    if report.reviewer != "local_expert" or not required:
        return
    covered = {
        finding.slot_ref for finding in report.findings if finding.rule == TRAVEL_UNVERIFIED_RULE
    }
    if report.verdict != "request_changes" or not set(required).issubset(covered):
        raise ToolError("invalid_data", "review_travel_evidence")
