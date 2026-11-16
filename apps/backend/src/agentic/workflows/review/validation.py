"""Deterministic report checks against backend facts, independent of model instructions."""

from typing import Any

from src.agentic.tools.shared.contract import ToolError
from src.api.dtos.review import ReviewReportResponse

TRAVEL_UNVERIFIED_RULE = "travel_time_unverified"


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
