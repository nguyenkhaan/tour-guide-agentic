from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.workflows.plan_chat.contract import (
    DRAFT_TTL,
    PendingProposalStatus,
    PlanChatExtraction,
    PlanChatInput,
    PlanChatOutcome,
    PlanIntakeState,
    PlanTurn,
    ResolvedChatPlan,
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
    extract_plans,
    pending_question_for,
    resolve_draft,
    resolve_plan,
    unsupported_question,
)
from src.modules.narration.narration_dto import Language
from src.services.destination_registry import DestinationRegistry


class _State(TypedDict):
    extraction: PlanChatExtraction
    resolved: tuple[ResolvedChatPlan, ...]


async def run_plan_chat(
    runtime: AgentRuntime,
    registry: DestinationRegistry,
    question: str,
    previous: PlanChatExtraction | None,
    language: Language,
    read_preferences: Callable[[str | None], Awaitable[UserPreferenceSnapshot]],
    pending_proposal_status: PendingProposalStatus = "none",
) -> tuple[PlanChatExtraction, tuple[ResolvedChatPlan, ...]]:
    async def extract(state: _State) -> _State:
        intake = await extract_plans(runtime, registry, question, previous, pending_proposal_status)
        return {**state, "extraction": intake}

    async def resolve(state: _State) -> _State:
        intake = state["extraction"]
        if (
            intake.proposal_action in {"approve", "cancel"}
            or intake.intent != "planning"
            or intake.plan_count > 3
            or intake.preferred_poi_limit_plan_index is not None
        ):
            return state
        plans = intake.plans or (PlanChatInput(),)
        if len(plans) == 1:
            plans *= intake.plan_count
        preferences: dict[str | None, UserPreferenceSnapshot] = {}
        results: list[ResolvedChatPlan] = []
        for index in range(intake.plan_count):
            plan = plans[index] if index < len(plans) else PlanChatInput()
            if plan.destination_id not in preferences:
                preferences[plan.destination_id] = await read_preferences(plan.destination_id)
            results.append(
                resolve_plan(
                    plan,
                    preferences[plan.destination_id],
                    registry,
                    language,
                    index + 1,
                    intake.plan_count,
                )
            )
        return {**state, "resolved": tuple(results)}

    workflow = StateGraph(_State)
    workflow.add_node("extract", extract)
    workflow.add_node("resolve", resolve)
    workflow.add_edge(START, "extract")
    workflow.add_edge("extract", "resolve")
    workflow.add_edge("resolve", END)
    state = await workflow.compile().ainvoke(
        {"extraction": PlanChatExtraction(intent="knowledge"), "resolved": ()}
    )
    return state["extraction"], state["resolved"]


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
