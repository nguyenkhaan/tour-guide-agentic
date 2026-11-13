"""Serializable UC-06 review-state helpers."""

from collections.abc import Mapping
from typing import Any

from src.api.dtos.review import ReviewReportResponse


def itinerary_slot_refs(itinerary: Mapping[str, Any]) -> frozenset[str]:
    days = itinerary.get("days")
    if not isinstance(days, list):
        return frozenset()
    return frozenset(
        slot["slot_id"]
        for day in days
        if isinstance(day, Mapping) and isinstance(day.get("slots"), list)
        for slot in day["slots"]
        if isinstance(slot, Mapping)
        and isinstance(slot.get("slot_id"), str)
        and bool(slot["slot_id"])
    )


def validate_finding_slot_refs(
    reports: tuple[ReviewReportResponse, ...], itinerary: Mapping[str, Any]
) -> None:
    valid_refs = itinerary_slot_refs(itinerary)
    for report in reports:
        for finding in report.findings:
            if finding.slot_ref not in valid_refs:
                raise ValueError(f"Unknown review slot_ref: {finding.slot_ref}")
