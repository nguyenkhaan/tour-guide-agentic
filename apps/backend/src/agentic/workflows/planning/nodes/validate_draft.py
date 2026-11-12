# Chạy ItineraryValidator deterministic, giữ bản tốt nhất và tạo feedback cho vòng sửa kế tiếp.
from functools import lru_cache
from time import perf_counter
from typing import Any

import yaml

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.state.planning import PlanningState
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.planning.nodes.gather_facts import trip_dates
from src.api.dtos.itinerary import ItineraryDTO, ValidationResult, Violation
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator

NODE_NAME = "validate_draft"


@lru_cache(maxsize=8)
def _restrictions(registry: DestinationRegistry, destination_id: str) -> tuple[dict[str, Any], ...]:
    try:
        path = registry.data_path(destination_id, "restrictions_path")
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        records = document.get("restrictions") or []
    except (OSError, ValueError, AttributeError, yaml.YAMLError):
        raise ToolError("invalid_data", "restrictions") from None
    return tuple(record for record in records if isinstance(record, dict))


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
