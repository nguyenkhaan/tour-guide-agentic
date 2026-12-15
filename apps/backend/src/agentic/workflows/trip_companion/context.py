"""Deterministic trip context for the companion agent (D-27).

The server computes "now", the current slot and the next unvisited slot; the model only
reads them as data. Free text that may hold private or health details never leaves here.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.agentic.tools.get_trip_context.contract import TripContextOutput
from src.shared.trip_profile_dto import TripProfile

_SLOT_PRIVATE_KEYS = ("note", "cost_source")


@dataclass(frozen=True)
class CompanionContext:
    destination_id: str
    now_local: datetime
    trip_day_number: int | None
    current_slot_id: str | None
    next_slot_id: str | None
    slot_ids: frozenset[str]
    day_numbers: frozenset[int]
    poi_names: Mapping[str, str]
    payload: dict[str, Any] = field(default_factory=dict)
    itinerary_poi_ids: frozenset[str] = frozenset()


def _public_profile(profile: TripProfile) -> dict[str, Any]:
    travelers = profile.travelers
    return {
        "start_date": profile.start_date.isoformat() if profile.start_date else None,
        "end_date": profile.end_date.isoformat() if profile.end_date else None,
        "travelers": (
            {"adults": travelers.adults, "children": len(travelers.children)}
            if travelers is not None
            else None
        ),
        "budget_vnd_total": profile.budget_vnd.total,
        "interests": list(profile.interests),
        "pace": profile.pace,
        "transport": profile.transport,
        "language": profile.language,
        "lodging": profile.lodging.model_dump(mode="json") if profile.lodging else None,
    }


def build_companion_context(
    trip: TripContextOutput,
    *,
    now_local: datetime,
    alerts: tuple[dict[str, Any], ...],
    poi_names: Mapping[str, str],
) -> CompanionContext:
    today = now_local.date()
    clock = now_local.time().replace(tzinfo=None)
    completed = set(trip.completed_slot_ids)
    days = sorted(trip.itinerary.days, key=lambda day: day.date) if trip.itinerary else []

    trip_day_number: int | None = None
    current_slot_id: str | None = None
    next_slot_id: str | None = None
    for day in days:
        if day.date == today:
            trip_day_number = day.day_number
        for slot in sorted(day.slots, key=lambda item: item.start_time):
            if day.date == today and slot.start_time <= clock < slot.end_time:
                current_slot_id = current_slot_id or slot.slot_id
            upcoming = day.date > today or (day.date == today and slot.start_time >= clock)
            if next_slot_id is None and upcoming and slot.slot_id not in completed:
                next_slot_id = slot.slot_id

    itinerary: dict[str, Any] | None = None
    if trip.itinerary is not None:
        itinerary = trip.itinerary.model_dump(mode="json", exclude={"trip_id"})
        for day in itinerary["days"]:
            for slot in day["slots"]:
                for key in _SLOT_PRIVATE_KEYS:
                    slot.pop(key, None)

    payload: dict[str, Any] = {
        "now_local": now_local.isoformat(),
        "trip_day_number": trip_day_number,
        "current_slot_id": current_slot_id,
        "next_slot_id": next_slot_id,
        "profile": _public_profile(trip.profile),
        "itinerary": itinerary,
        "completed_slot_ids": list(trip.completed_slot_ids),
        "itinerary_confirmation": trip.itinerary_confirmation,
        "open_alerts": list(alerts),
    }
    return CompanionContext(
        destination_id=trip.destination_id,
        now_local=now_local,
        trip_day_number=trip_day_number,
        current_slot_id=current_slot_id,
        next_slot_id=next_slot_id,
        slot_ids=frozenset(slot.slot_id for day in days for slot in day.slots),
        day_numbers=frozenset(day.day_number for day in days),
        itinerary_poi_ids=frozenset(slot.poi_id for day in days for slot in day.slots),
        poi_names=dict(poi_names),
        payload=payload,
    )
