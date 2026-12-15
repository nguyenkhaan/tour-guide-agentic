"""Deterministic turn coercion and draft merging for single-draft chat planning."""

from datetime import datetime

from src.agentic.tools.shared.privacy import sanitize_replan_instruction
from src.agentic.workflows.intake.nodes.validate_profile import destination_id_for_name
from src.agentic.workflows.plan_chat.contract import (
    PREFERRED_POI_LIMIT,
    PlanDraft,
    PlanIntakeState,
    PlanTurn,
    TurnKind,
)
from src.services.destination_registry import DestinationRegistry

APPROVED_NOTES_PREFIX = "Apply only these server-approved preferences:"


def new_draft() -> PlanDraft:
    return PlanDraft()


def draft_is_active(state: PlanIntakeState | None, now: datetime) -> bool:
    return state is not None and state.draft_expires_at > now


def proposal_is_open(state: PlanIntakeState | None, now: datetime) -> bool:
    return (
        draft_is_active(state, now)
        and state is not None
        and state.proposal is not None
        and state.proposal.status == "awaiting_approval"
        and state.proposal_expires_at is not None
        and state.proposal_expires_at > now
    )


def coerce_kind(turn: PlanTurn, state: PlanIntakeState | None, now: datetime) -> TurnKind:
    kind = turn.kind
    if kind == "saved_trip":
        return kind
    if not draft_is_active(state, now):
        if kind == "approve":
            return "knowledge"
        return "knowledge" if kind == "knowledge" else "plan"
    assert state is not None
    if kind == "plan":
        return "plan" if turn.start_new_plan else "answer"
    if kind == "knowledge":
        return "answer" if answers_awaiting_field(turn, state) else "knowledge"
    if kind == "approve":
        if proposal_is_open(state, now):
            return "approve"
        if state.proposal is not None and state.proposal.status != "awaiting_approval":
            return "knowledge"
        return "answer"
    return kind


def answers_awaiting_field(turn: PlanTurn, state: PlanIntakeState) -> bool:
    patch = turn.patch
    field = state.awaiting_field
    if field == "destination":
        return patch.requested_destination is not None
    if field == "dates":
        return any(
            value is not None
            for value in (patch.start_date, patch.end_date, patch.stated_duration_days)
        )
    if field == "travelers":
        return patch.travelers is not None
    if field == "child_height_cm":
        return patch.travelers is not None and bool(patch.travelers.child_heights_cm)
    if field == "budget":
        return patch.budget_vnd.total is not None
    if field == "lodging":
        return patch.lodging is not None
    if field == "preferences":
        return bool(
            patch.interests
            or patch.pace is not None
            or patch.transport is not None
            or turn.preferences_declined
        )
    return False


def apply_patch(draft: PlanDraft, turn: PlanTurn, registry: DestinationRegistry) -> PlanDraft:
    patch = turn.patch
    update = patch.model_dump(
        exclude_none=True,
        exclude_defaults=True,
        exclude={"destination_id", "notes", "travelers", "hard_constraints"},
    )
    preferred = list(draft.preferred_poi_ids)
    lodging = draft.lodging
    destination_id = draft.destination_id
    if patch.requested_destination is not None:
        destination_id = destination_id_for_name(patch.requested_destination)
        if destination_id != draft.destination_id:
            preferred = []
            if lodging is not None and lodging.mode == "selected":
                lodging = None
    update["destination_id"] = destination_id
    if "lodging" not in update:
        update["lodging"] = lodging

    if patch.travelers is not None:
        travelers = patch.travelers
        if travelers.adults is None and draft.travelers is not None:
            travelers = draft.travelers.model_copy(
                update=travelers.model_dump(exclude_none=True, exclude_defaults=True)
            )
        update["travelers"] = travelers.model_copy(update={"mobility_notes": None})

    changes_range = patch.start_date is not None or patch.end_date is not None
    if (
        changes_range
        and patch.stated_duration_days is None
        and draft.stated_duration_days is not None
    ):
        start = patch.start_date or draft.start_date
        end = patch.end_date or draft.end_date
        if start is not None and end is not None:
            if draft.stated_duration_days != (end - start).days + 1:
                update["stated_duration_days"] = None

    if patch.notes:
        notes = sanitize_replan_instruction(patch.notes)
        if notes.startswith(APPROVED_NOTES_PREFIX):
            update["notes"] = notes

    allowed = _allowed_pois(destination_id, registry)
    removed = set(turn.remove_poi_ids)
    update["preferred_poi_ids"] = [
        poi_id
        for poi_id in dict.fromkeys([*preferred, *turn.add_poi_ids])
        if poi_id in allowed and poi_id not in removed
    ][:PREFERRED_POI_LIMIT]
    update["hard_constraints"] = []
    if patch.interests or patch.pace or patch.transport or turn.preferences_declined:
        update["preferences_asked"] = True
    return PlanDraft.model_validate({**draft.model_dump(), **update})


def _allowed_pois(destination_id: str | None, registry: DestinationRegistry) -> set[str]:
    destinations = (
        [destination_id]
        if destination_id is not None
        else [item.destination_id for item in registry.catalog()]
    )
    return {poi["poi_id"] for item in destinations for poi in registry.list_pois(item)}
