from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.workflows.plan_chat.contract import (
    DRAFT_TTL,
    PlanChatOutcome,
    PlanIntakeState,
    PlanTurn,
    TurnKind,
)
from src.agentic.workflows.plan_chat.merge import (
    apply_patch,
    coerce_kind,
    draft_is_active,
    new_draft,
)
from src.agentic.workflows.plan_chat.nodes import (
    classify_turn,
    pending_question_for,
    resolve_draft,
    unsupported_question,
)
from src.modules.narration.narration_dto import Language
from src.services.destination_registry import DestinationRegistry


class _IntakeState(TypedDict):
    turn: PlanTurn | None
    kind: TurnKind
    outcome: PlanChatOutcome | None


async def run_plan_intake(
    runtime: AgentRuntime,
    registry: DestinationRegistry,
    message: str,
    state: PlanIntakeState | None,
    recent_turns: Sequence[tuple[Literal["user", "assistant"], str]],
    language: Language,
    read_preferences: Callable[[str | None], Awaitable[UserPreferenceSnapshot]],
    now: datetime,
) -> PlanChatOutcome:
    """Single-draft intake: classify -> merge_validate -> next_step (design 2026-12-07)."""
    active = state if draft_is_active(state, now) else None

    async def classify(state: _IntakeState) -> _IntakeState:
        turn = await classify_turn(
            runtime,
            registry,
            message,
            active,
            recent_turns,
            pending_question_for(active, registry, language),
        )
        return {**state, "turn": turn, "kind": coerce_kind(turn, active, now)}

    async def merge_validate(state: _IntakeState) -> _IntakeState:
        turn, kind = state["turn"], state["kind"]
        assert turn is not None
        if kind not in {"plan", "answer"}:
            return {**state, "outcome": PlanChatOutcome(kind=kind, state=active)}
        base = active.draft if kind == "answer" and active is not None else new_draft()
        draft = apply_patch(base, turn, registry)
        defaults = await read_preferences(draft.destination_id)
        profile, field, question, spec = resolve_draft(draft, defaults, registry, language)
        unsupported = profile.route == "unsupported"
        if unsupported:
            draft = draft.model_copy(update={"requested_destination": None, "destination_id": None})
            question = unsupported_question(draft, registry, language)
        if field == "preferences":
            draft = draft.model_copy(update={"preferences_asked": True})
        next_state = PlanIntakeState(
            draft=draft,
            awaiting_field=field,
            preference_message_ids=active.preference_message_ids
            if kind == "answer" and active is not None
            else (),
            draft_expires_at=now + DRAFT_TTL,
        )
        outcome = PlanChatOutcome(
            kind=kind, state=next_state, question=question, spec=spec, unsupported=unsupported
        )
        return {**state, "outcome": outcome}

    async def next_step(state: _IntakeState) -> _IntakeState:
        return state

    intake_graph = StateGraph(_IntakeState)
    intake_graph.add_node("classify", classify)
    intake_graph.add_node("merge_validate", merge_validate)
    intake_graph.add_node("next_step", next_step)
    intake_graph.add_edge(START, "classify")
    intake_graph.add_edge("classify", "merge_validate")
    intake_graph.add_edge("merge_validate", "next_step")
    intake_graph.add_edge("next_step", END)
    result = await intake_graph.compile().ainvoke(
        {"turn": None, "kind": "knowledge", "outcome": None}
    )
    outcome = result["outcome"]
    assert outcome is not None
    return outcome
