# Chạy ItineraryValidator deterministic, giữ bản tốt nhất và tạo feedback cho vòng sửa kế tiếp.
from time import perf_counter

from src.agentic.memory.planning import planning_memory_policy
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningState
from src.agentic.tools.shared.poi_catalog import read_restrictions as _restrictions
from src.agentic.workflows.planning.nodes.gather_facts import trip_dates
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import ItineraryDTO, ValidationResult, Violation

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
        result = _with_missing_days(
            itinerary, validator.validate(itinerary, profile), len(trip_dates(state))
        )
        result = _with_scoped_constraints(itinerary, result, state)
        memory_policy = planning_memory_policy.get()
        if memory_policy is not None:
            result = memory_policy.validate(itinerary, result)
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
            *state["feedback"],
            *(
                f"{violation.rule} {violation.slot_ref or '-'}: {violation.message}"
                for violation in result.violations
                if violation.severity == "error"
            ),
        ]
        return {"validation": result, "best": best, "feedback": feedback}

    return validate_draft


## Kết quả: chỉ violation mức error quay lại model; bản ít lỗi nhất (hòa → mới hơn) được giữ.
