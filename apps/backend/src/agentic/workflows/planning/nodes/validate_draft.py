# Chạy ItineraryValidator deterministic, giữ bản tốt nhất và tạo feedback cho vòng sửa kế tiếp.
from datetime import datetime, timedelta
from time import perf_counter

from src.agentic.memory.planning import planning_memory_policy
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningState
from src.agentic.tools.shared.poi_catalog import read_restrictions as _restrictions
from src.agentic.workflows.planning.contract import DAY_END
from src.agentic.workflows.planning.nodes.gather_facts import trip_dates
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import DayPlanDTO, ItineraryDTO, SlotDTO, ValidationResult, Violation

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


def _repair_travel_gaps(
    itinerary: ItineraryDTO, result: ValidationResult, state: PlanningState
) -> ItineraryDTO | None:
    errors = [violation for violation in result.violations if violation.severity == "error"]
    if (
        not errors
        or state["profile"].planning_lodging().mode == "none"
        or any(error.rule != "insufficient_travel_time" for error in errors)
    ):
        return None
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
        aligned: list[SlotDTO] = []
        for slot in day.slots:
            if not aligned:
                aligned.append(slot)
                continue
            start = datetime.combine(day.date, slot.start_time)
            end = datetime.combine(day.date, slot.end_time)
            previous_end = datetime.combine(day.date, aligned[-1].end_time)
            verified_minutes = slot.travel_minutes_from_prev
            if slot.travel_status != "verified" or verified_minutes is None:
                if start < previous_end:
                    return None
                aligned.append(slot)
                continue
            new_start = max(start, previous_end + timedelta(minutes=verified_minutes))
            new_end = new_start + (end - start)
            if new_end > datetime.combine(day.date, DAY_END):
                return None
            aligned.append(
                slot.model_copy(update={"start_time": new_start.time(), "end_time": new_end.time()})
            )
        days.append(day.model_copy(update={"slots": tuple(aligned)}))
    return itinerary.model_copy(update={"days": tuple(days)})


def create_validate_draft_node(
    destinations: DestinationRegistry, runtime: AgentRuntime | None = None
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
        repaired = _repair_travel_gaps(itinerary, result, state)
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
                " ".join(
                    (
                        f"{violation.rule} {violation.slot_ref or '-'}: {violation.message}",
                        violation.suggestion or "",
                    )
                ).rstrip()
                for violation in result.violations
                if violation.severity == "error"
            ),
        ]
        return {"itinerary": itinerary, "validation": result, "best": best, "feedback": feedback}

    return validate_draft


## Kết quả: chỉ violation mức error quay lại model; bản ít lỗi nhất (hòa → mới hơn) được giữ.
