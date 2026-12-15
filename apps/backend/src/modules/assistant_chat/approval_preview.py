"""Map one validated planner response into the standardized approval card preview."""

from src.modules.assistant_chat.approval_dto import (
    AdjustmentApprovalPreviewDTO,
    AdjustmentDiffItemDTO,
    ApprovalCostsDTO,
    ApprovalItineraryDayDTO,
    ApprovalItinerarySlotDTO,
    ItineraryApprovalPreviewDTO,
)
from src.shared.itinerary_dto import ItineraryDTO, ItineraryResponse, SlotDTO
from src.shared.trip_state_dto import TripState


def _days(response: ItineraryResponse) -> tuple[ApprovalItineraryDayDTO, ...]:
    return tuple(
        ApprovalItineraryDayDTO(
            day_number=day.day_number,
            date=day.date,
            slots=tuple(
                ApprovalItinerarySlotDTO(
                    slot_id=slot.slot_id,
                    poi_id=slot.poi_id,
                    poi_name=slot.poi_name,
                    destination_id=slot.destination_id,
                    start_time=slot.start_time.isoformat(),
                    end_time=slot.end_time.isoformat(),
                    cost_vnd=slot.cost_vnd,
                    cost_source=slot.cost_source,
                    price_status=slot.price_status,
                    opening_hours_status=slot.opening_hours_status,
                )
                for slot in day.slots
            ),
        )
        for day in response.itinerary.days
    )


def _costs(response: ItineraryResponse) -> ApprovalCostsDTO:
    unverified = sum(
        slot.cost_vnd or 0
        for day in response.itinerary.days
        for slot in day.slots
        if slot.price_status == "unverified"
    )
    return ApprovalCostsDTO(
        total_cost_vnd=response.validation.summary.total_cost_vnd,
        unverified_cost_vnd=unverified,
        has_incomplete_budget=response.validation.summary.has_incomplete_budget,
        has_unverified_cost=any(
            slot.price_status == "unverified"
            for day in response.itinerary.days
            for slot in day.slots
        ),
    )


def _warnings(response: ItineraryResponse) -> tuple[str, ...]:
    warnings = tuple(
        dict.fromkeys(
            violation.rule
            for violation in response.validation.violations
            if violation.severity == "warning"
        )
    )
    if response.requires_user_attention:
        warnings = (*warnings, "review_requires_attention")
    return warnings


def _findings(response: ItineraryResponse) -> tuple[str, ...]:
    findings = tuple(
        f"{violation.message} ({violation.suggestion})"
        if violation.suggestion
        else violation.message
        for violation in response.validation.violations
    )
    if response.has_high_findings:
        findings = (*findings, "Chuyên gia rà soát đánh dấu rủi ro mức cao cần bạn xem lại.")
    return findings


def itinerary_approval_preview(response: ItineraryResponse) -> ItineraryApprovalPreviewDTO:
    return ItineraryApprovalPreviewDTO(
        days=_days(response),
        costs=_costs(response),
        warnings=_warnings(response),
        review_findings=_findings(response),
    )


def _old_itinerary(state: TripState | None) -> ItineraryDTO | None:
    if state is None or state.itinerary is None:
        return None
    try:
        return ItineraryDTO.model_validate(state.itinerary.get("itinerary", state.itinerary))
    except (KeyError, ValueError):
        return None


def _slot_identity(slot: SlotDTO) -> tuple[object, ...]:
    return (slot.poi_id, slot.slot_role, slot.start_time, slot.end_time)


def _diff(
    response: ItineraryResponse, previous_state: TripState | None
) -> tuple[AdjustmentDiffItemDTO, ...]:
    old = _old_itinerary(previous_state)
    if old is None:
        return ()
    before = {slot.slot_id: (day.day_number, slot) for day in old.days for slot in day.slots}
    after = {
        slot.slot_id: (day.day_number, slot)
        for day in response.itinerary.days
        for slot in day.slots
    }
    changes: list[AdjustmentDiffItemDTO] = []
    for slot_id, (day_number, slot) in after.items():
        prior = before.get(slot_id)
        if prior is None:
            changes.append(
                AdjustmentDiffItemDTO(
                    day_number=day_number,
                    change="added",
                    slot_ref=slot_id,
                    after=slot.poi_name or slot.poi_id,
                )
            )
            continue
        previous_day, previous_slot = prior
        if previous_day != day_number or _slot_identity(previous_slot) != _slot_identity(slot):
            changes.append(
                AdjustmentDiffItemDTO(
                    day_number=day_number,
                    change="changed",
                    slot_ref=slot_id,
                    before=previous_slot.poi_name or previous_slot.poi_id,
                    after=slot.poi_name or slot.poi_id,
                )
            )
    for slot_id, (day_number, slot) in before.items():
        if slot_id not in after:
            changes.append(
                AdjustmentDiffItemDTO(
                    day_number=day_number,
                    change="removed",
                    slot_ref=slot_id,
                    before=slot.poi_name or slot.poi_id,
                )
            )
    old_budget = (
        previous_state.profile.budget_vnd.total
        if previous_state is not None
        and previous_state.profile is not None
        and previous_state.profile.budget_vnd is not None
        else None
    )
    new_budget = (
        response.planning_profile.budget_vnd.total
        if response.planning_profile is not None
        and response.planning_profile.budget_vnd is not None
        else None
    )
    if new_budget is not None and new_budget != old_budget:
        changes.append(
            AdjustmentDiffItemDTO(
                change="budget",
                before=str(old_budget) if old_budget is not None else None,
                after=str(new_budget),
            )
        )
    return tuple(changes)


def adjustment_approval_preview(
    response: ItineraryResponse, previous_state: TripState | None
) -> AdjustmentApprovalPreviewDTO:
    return AdjustmentApprovalPreviewDTO(
        days=_days(response),
        diff=_diff(response, previous_state),
        costs=_costs(response),
        warnings=_warnings(response),
        review_findings=_findings(response),
    )


__all__ = ["adjustment_approval_preview", "itinerary_approval_preview"]
