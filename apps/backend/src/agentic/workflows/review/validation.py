"""Deterministic report checks against backend facts, independent of model instructions."""

from dataclasses import dataclass
from typing import Any

from src.agentic.tools.get_weather_forecast.contract import WeatherForecastOutput
from src.agentic.tools.shared.contract import ToolError
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import SlotDTO
from src.shared.review_dto import ReviewReportResponse

TRAVEL_UNVERIFIED_RULE = "travel_time_unverified"
ACTIVE_RESTRICTION_RULE = "active_restriction"


class ReviewFactError(ToolError):
    def __init__(self, slot_ref: str) -> None:
        super().__init__("invalid_data", "review_fact_evidence")
        self.slot_ref = slot_ref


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
    elif reviewer == "safety_reviewer":
        validator = ItineraryValidator()
        travelers = facts.get("travelers") or {}
        for item in facts["slots"]:
            ref = item["slot_id"]
            restriction = item.get("restriction") or {}
            if restriction.get("status") == "active" or any(
                area.get("status") == "active" for area in restriction.get("matched_areas", [])
            ):
                required.append(RequiredFinding(ACTIVE_RESTRICTION_RULE, ref, True))
            if travelers.get("mobility_requires_confirmation"):
                required.append(RequiredFinding("mobility_unverified", ref))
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
    if report.reviewer == "safety_reviewer":
        restricted_slots = {
            item.slot_ref for item in required if item.rule == ACTIVE_RESTRICTION_RULE
        }
        for finding in report.findings:
            if finding.rule == ACTIVE_RESTRICTION_RULE and finding.slot_ref not in restricted_slots:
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


def validate_travel_verdict(report: ReviewReportResponse, required: tuple[str, ...]) -> None:
    if report.reviewer != "local_expert" or not required:
        return
    covered = {
        finding.slot_ref for finding in report.findings if finding.rule == TRAVEL_UNVERIFIED_RULE
    }
    if report.verdict != "request_changes" or not set(required).issubset(covered):
        raise ToolError("invalid_data", "review_travel_evidence")
