from collections.abc import Awaitable, Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.workflows.plan_chat.contract import (
    PendingProposalStatus,
    PlanChatExtraction,
    PlanChatInput,
    ResolvedChatPlan,
)
from src.agentic.workflows.plan_chat.nodes import extract_plans, resolve_plan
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
