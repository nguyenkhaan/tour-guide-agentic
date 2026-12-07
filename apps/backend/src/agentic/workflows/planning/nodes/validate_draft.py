# Chạy ItineraryValidator deterministic, giữ bản tốt nhất và tạo feedback cho vòng sửa kế tiếp.
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta
from time import perf_counter

from src.agentic.memory.planning import planning_memory_policy
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningState
from src.agentic.tools.shared.poi_catalog import read_restrictions as _restrictions
from src.agentic.workflows.planning.contract import (
    DAY_END,
    DAY_START,
    MAX_PLANNER_ROUNDS,
    PlannerDraft,
    PlannerDraftDay,
    PlannerDraftStop,
)
from src.agentic.workflows.planning.nodes.gather_facts import trip_dates
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator, parse_opening_hours
from src.shared.itinerary_dto import (
    LODGING_ROLES,
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    Violation,
)

NODE_NAME = "validate_draft"


def _error_count(result: ValidationResult) -> int:
    return sum(1 for violation in result.violations if violation.severity == "error")


def _with_missing_days(
    itinerary: ItineraryDTO, result: ValidationResult, day_count: int
) -> ValidationResult:
    planned = {day.day_number for day in itinerary.days if day.slots}
    missing = [
        Violation(
            rule="day_without_stops",
            severity="error",
            slot_ref=None,
            message=f"Day {number} has no valid stops.",
            suggestion=f"Plan at least one stop from the candidates for day {number}.",
        )
        for number in range(1, day_count + 1)
        if number not in planned
    ]
    if not missing:
        return result
    return result.model_copy(
        update={
            "violations": (*result.violations, *missing),
            "is_valid": False,
            "status": "invalid",
        }
    )


def _with_scoped_constraints(
    itinerary: ItineraryDTO,
    result: ValidationResult,
    state: PlanningState,
) -> ValidationResult:
    extra: list[Violation] = []
    must_include = state.get("must_include_poi_ids") or ()
    must_exclude = set(state.get("must_exclude_poi_ids") or ())
    preserved_day_numbers = set(state.get("preserved_days") or {})
    locked_ids = {
        slot.slot_id for slots in (state.get("locked_slots") or {}).values() for slot in slots
    }
    planned_pois = {slot.poi_id for day in itinerary.days for slot in day.slots}
    for poi_id in must_include:
        if poi_id not in planned_pois:
            extra.append(
                Violation(
                    rule="must_include_missing",
                    severity="error",
                    slot_ref=None,
                    message=f"Required POI '{poi_id}' must be included in the itinerary.",
                    suggestion=f"Schedule '{poi_id}' within a valid window on a target day.",
                )
            )
    if must_exclude:
        for day in itinerary.days:
            if day.day_number in preserved_day_numbers:
                continue
            for slot in day.slots:
                if slot.poi_id in must_exclude and slot.slot_id not in locked_ids:
                    extra.append(
                        Violation(
                            rule="must_exclude_present",
                            severity="error",
                            slot_ref=slot.slot_id,
                            message=f"Excluded POI '{slot.poi_id}' appears in slot '{slot.slot_id}'.",
                            suggestion=f"Remove or replace '{slot.poi_id}'.",
                        )
                    )
    if not extra:
        return result
    return result.model_copy(
        update={
            "violations": (*result.violations, *extra),
            "is_valid": False,
            "status": "invalid",
        }
    )


EnrichSlots = Callable[[PlanningState], Awaitable[dict[str, object]]]
_REPAIRABLE_RULES = frozenset(
    {
        "insufficient_travel_time",
        "outside_opening_hours",
        "lodging_checkin_before_verified_time",
        "lodging_checkout_after_verified_time",
    }
)
_MIN_VISIT = timedelta(minutes=30)


def _opening_windows(day: DayPlanDTO, slot: SlotDTO) -> list[tuple[int, int]] | None:
    if slot.opening_hours_status != "verified" or slot.opening_hours is None:
        return None
    hours = parse_opening_hours(slot.opening_hours)
    return sorted(hours[day.date.weekday()]) if hours is not None else None


def _align_day(
    day: DayPlanDTO,
    lodging_hours: dict[tuple[str, str], time],
    *,
    compact: bool,
) -> tuple[DayPlanDTO | None, SlotDTO | None]:
    midnight = datetime.combine(day.date, time.min)
    day_start = datetime.combine(day.date, DAY_START)
    day_end = datetime.combine(day.date, DAY_END)
    aligned: list[SlotDTO] = []
    for slot in day.slots:
        start = datetime.combine(day.date, slot.start_time)
        duration = datetime.combine(day.date, slot.end_time) - start
        earliest, latest = day_start, day_end
        if aligned:
            earliest = datetime.combine(day.date, aligned[-1].end_time)
            if slot.travel_status == "verified" and slot.travel_minutes_from_prev is not None:
                earliest += timedelta(minutes=slot.travel_minutes_from_prev)
            else:
                previous_end = datetime.combine(day.date, day.slots[len(aligned) - 1].end_time)
                earliest += max(timedelta(), start - previous_end)
        lodging_time = lodging_hours.get((slot.poi_id, slot.slot_role or ""))
        if lodging_time is not None:
            bound = datetime.combine(day.date, lodging_time)
            if slot.slot_role == "lodging_checkin":
                earliest = max(earliest, bound)
            else:
                latest = min(latest, bound)
        windows = _opening_windows(day, slot)
        intervals = (
            [
                (midnight + timedelta(minutes=opens), midnight + timedelta(minutes=closes))
                for opens, closes in windows
            ]
            if windows is not None
            else [(day_start, day_end)]
        )
        minimum = duration if slot.slot_role in LODGING_ROLES else min(duration, _MIN_VISIT)
        for opens, closes in intervals:
            lower = max(earliest, opens)
            upper = min(latest, closes)
            anchored = max(start, lower)
            if not compact and windows is None and slot.slot_role != "lodging_checkout":
                lower = anchored
            new_start = lower if compact or upper - anchored < duration else anchored
            new_end = min(new_start + duration, upper)
            if new_end - new_start >= minimum:
                aligned.append(
                    slot.model_copy(
                        update={"start_time": new_start.time(), "end_time": new_end.time()}
                    )
                )
                break
        else:
            return None, slot
    return day.model_copy(update={"slots": tuple(aligned)}), None


async def _re_enrich_day(
    day: DayPlanDTO, removed: SlotDTO, state: PlanningState, enrich: EnrichSlots
) -> DayPlanDTO | None:
    retained = [slot for slot in day.slots if slot.slot_id != removed.slot_id]
    draft = PlannerDraft(
        days=[
            PlannerDraftDay(
                day_number=day.day_number,
                stops=[
                    PlannerDraftStop(
                        poi_id=slot.poi_id,
                        role=slot.slot_role,
                        start_time=slot.start_time,
                        end_time=slot.end_time,
                        note=slot.note,
                    )
                    for slot in retained
                ],
            )
        ]
    )
    enriched = (await enrich({**state, "draft": draft, "preserved_days": {}})).get("itinerary")
    if isinstance(enriched, ItineraryDTO) and len(enriched.days) == 1:
        enriched_day = enriched.days[0]
        if len(enriched_day.slots) == len(retained):
            return enriched_day
    return None


async def _repair_schedule(
    itinerary: ItineraryDTO,
    result: ValidationResult,
    state: PlanningState,
    destinations: DestinationRegistry,
    enrich: EnrichSlots | None,
) -> ItineraryDTO | None:
    errors = [violation for violation in result.violations if violation.severity == "error"]
    if not errors or any(error.rule not in _REPAIRABLE_RULES for error in errors):
        return None
    catalog = {item["poi_id"]: item for item in destinations.list_pois(itinerary.destination_id)}
    lodging_hours: dict[tuple[str, str], time] = {}
    for poi_id, metadata in catalog.items():
        if metadata.get("category") != "accommodation":
            continue
        for role, field in (
            ("lodging_checkin", "check_in_time"),
            ("lodging_checkout", "check_out_time"),
        ):
            raw = metadata.get(field)
            if isinstance(raw, str):
                try:
                    verified = time.fromisoformat(raw)
                except ValueError:
                    continue
                if verified.tzinfo is None:
                    lodging_hours[poi_id, role] = verified

    required = set(state.get("must_include_poi_ids") or ())

    def optional_visit(slot: SlotDTO) -> bool:
        return (
            slot.slot_role not in LODGING_ROLES
            and catalog.get(slot.poi_id, {}).get("category") != "accommodation"
        )

    affected_slots = {error.slot_ref for error in errors}
    days: list[DayPlanDTO] = []
    for day in itinerary.days:
        if not any(slot.slot_id in affected_slots for slot in day.slots):
            days.append(day)
            continue
        if day.day_number in (state.get("locked_slots") or {}) or day.day_number in (
            state.get("preserved_days") or {}
        ):
            return None
        while True:
            aligned, failed = _align_day(day, lodging_hours, compact=False)
            if aligned is None:
                aligned, failed = _align_day(day, lodging_hours, compact=True)
            if aligned is not None:
                days.append(aligned)
                break
            if (
                enrich is None
                or state["round"] < MAX_PLANNER_ROUNDS
                or failed is None
                or not optional_visit(failed)
                or failed.poi_id in required
                or _opening_windows(day, failed) is None
                or not any(
                    slot.slot_id != failed.slot_id and optional_visit(slot) for slot in day.slots
                )
            ):
                return None
            enriched_day = await _re_enrich_day(day, failed, state, enrich)
            if enriched_day is None:
                return None
            day = enriched_day
    return itinerary.model_copy(update={"days": tuple(days)})


def _violation_feedback(itinerary: ItineraryDTO, violation: Violation) -> str:
    message = f"{violation.rule} {violation.slot_ref or '-'}: {violation.message}"
    if violation.suggestion:
        message += f" {violation.suggestion}"
    if violation.rule == "outside_opening_hours":
        for day in itinerary.days:
            for slot in day.slots:
                if slot.slot_id != violation.slot_ref:
                    continue
                windows = _opening_windows(day, slot)
                if windows is not None:
                    formatted = ", ".join(
                        f"{opens // 60:02d}:{opens % 60:02d}-{closes // 60:02d}:{closes % 60:02d}"
                        for opens, closes in windows
                    )
                    return f"{message} Verified windows for {day.date.isoformat()}: {formatted or 'closed all day'}."
    return message


def create_validate_draft_node(
    destinations: DestinationRegistry,
    runtime: AgentRuntime | None = None,
    enrich: EnrichSlots | None = None,
):
    async def validate_draft(state: PlanningState) -> dict[str, object]:
        itinerary = state.get("itinerary")
        if itinerary is None:
            return {"validation": None}
        started = perf_counter()
        profile = state["profile"]
        validator = ItineraryValidator(
            restrictions=list(_restrictions(destinations, itinerary.destination_id)),
            weather_forecasts=dict(state.get("weather") or {}),
            destination_registry=destinations,
        )
        day_count = len(trip_dates(state))
        memory_policy = planning_memory_policy.get()

        def evaluate(candidate: ItineraryDTO) -> ValidationResult:
            result = _with_missing_days(
                candidate, validator.validate(candidate, profile), day_count
            )
            result = _with_scoped_constraints(candidate, result, state)
            return (
                memory_policy.validate(candidate, result) if memory_policy is not None else result
            )

        result = evaluate(itinerary)
        repaired = await _repair_schedule(itinerary, result, state, destinations, enrich)
        if repaired is not None and (repaired_result := evaluate(repaired)).is_valid:
            itinerary, result = repaired, repaired_result
        if runtime is not None:
            await runtime.trace.record(
                node=NODE_NAME,
                event_type="validator_run",
                started=started,
                status="success" if result.status != "invalid" else "error",
                metadata={
                    "operation": "itinerary_validator",
                    "rule": "itinerary_validator",
                    "decision": result.status,
                    "round": state["round"],
                    "code": "invalid_data" if result.status == "invalid" else None,
                    "violation_refs": tuple(v.rule for v in result.violations[:16]),
                },
            )
        best = state.get("best")
        if best is None or _error_count(result) <= _error_count(best[1]):
            best = (itinerary, result)
        feedback = [
            *(state.get("enrichment_feedback") or ()),
            *(
                _violation_feedback(itinerary, violation)
                for violation in result.violations
                if violation.severity == "error"
            ),
        ]
        return {"itinerary": itinerary, "validation": result, "best": best, "feedback": feedback}

    return validate_draft


## Kết quả: chỉ violation mức error quay lại model; bản ít lỗi nhất (hòa → mới hơn) được giữ.
