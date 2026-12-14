# Biên dịch planner graph load_skill → gather_facts → draft → enrich → validate, sửa tối đa bốn vòng.
import asyncio
import inspect
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from time import perf_counter
from typing import Any
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.memory.planning import (
    PlannerMemoryPolicy,
    planning_memory_policy,
    public_preferences,
)
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.planning import PlanningState
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.harness.nodes.load_skill import create_load_skill_node
from src.agentic.workflows.planning.contract import (
    MAX_PLANNER_ROUNDS,
    PlannerCompaction,
    PlannerDraft,
    PlanningFacts,
    PlanningResult,
    ProgressCallback,
)
from src.agentic.workflows.planning.nodes.draft_itinerary import (
    create_draft_itinerary_node,
    planner_compaction_var,
)
from src.agentic.workflows.planning.nodes.enrich_slots import create_enrich_slots_node
from src.agentic.workflows.planning.nodes.gather_facts import SKILL_NAME, create_gather_facts_node
from src.agentic.workflows.planning.nodes.validate_draft import create_validate_draft_node
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    ItineraryProgressEvent,
    ProgressStage,
    ProgressStatus,
    SlotDTO,
)
from src.shared.trip_profile_dto import TripProfile

_progress_callback_var: ContextVar[ProgressCallback | None] = ContextVar(
    "planner_progress_callback", default=None
)
_PROGRESS_STAGE_MAP: dict[str, ProgressStage] = {
    "gather_facts": "gather_facts",
    "draft_itinerary": "draft_itinerary",
    "enrich_slots": "enrich_slots",
    "validate_draft": "validate_draft",
}


async def _emit_progress(
    stage: ProgressStage,
    round_num: int,
    status: ProgressStatus,
    destination_id: str,
) -> None:
    callback = _progress_callback_var.get()
    if callback is None:
        return
    event = ItineraryProgressEvent(
        stage=stage,
        round=max(0, min(round_num, MAX_PLANNER_ROUNDS)),
        status=status,
        destination_id=destination_id,
    )
    maybe = callback(event)
    if inspect.isawaitable(maybe):
        await maybe


@dataclass(frozen=True, slots=True)
class PlannerResources:
    destinations: DestinationRegistry
    tools: AgentToolRegistry
    skills: SkillRegistry


def _after_validate(state: PlanningState) -> str:
    validation = state.get("validation")
    finished = validation is not None and validation.status != "invalid"
    if finished or state["round"] >= MAX_PLANNER_ROUNDS:
        return END
    return "draft_itinerary"


class PlannerAgent:
    def __init__(self, graph: Any, runtime: AgentRuntime) -> None:
        self._graph = graph
        self._runtime = runtime

    async def plan(
        self,
        profile: TripProfile,
        *,
        trip_id: UUID,
        progress_callback: ProgressCallback | None = None,
        feedback: list[str] | None = None,
        previous_draft: PlannerDraft | None = None,
        previous_itinerary: ItineraryDTO | None = None,
        facts: PlanningFacts | None = None,
        user_preferences: UserPreferenceSnapshot | None = None,
        target_days: tuple[int, ...] = (),
        must_include_poi_ids: tuple[str, ...] = (),
        must_exclude_poi_ids: tuple[str, ...] = (),
        preserved_days: dict[int, DayPlanDTO] | None = None,
        locked_slots: dict[int, tuple[SlotDTO, ...]] | None = None,
        compaction: PlannerCompaction | None = None,
        skill_name: str | None = None,
    ) -> PlanningResult:
        if (
            profile.route != "plan"
            or profile.destination_id != self._runtime.context.destination_id
        ):
            raise ToolError("conflict", "planner")
        token = _progress_callback_var.set(progress_callback)
        memory_policy = PlannerMemoryPolicy(profile, user_preferences)
        memory_token = planning_memory_policy.set(memory_policy)
        compaction_token = planner_compaction_var.set(compaction)
        try:
            initial_state: dict[str, object] = {
                "profile": memory_policy.effective_profile,
                "trip_id": trip_id,
                "round": 0,
                "feedback": feedback or [],
                "draft": previous_draft,
                "skill_name": skill_name
                if skill_name is not None
                else (
                    "itinerary-adjustment"
                    if previous_draft is not None or target_days or preserved_days or locked_slots
                    else SKILL_NAME
                ),
            }
            if previous_itinerary is not None:
                initial_state["itinerary"] = previous_itinerary
            if user_preferences is not None:
                initial_state["user_preferences"] = public_preferences(user_preferences)
            if target_days:
                initial_state["target_days"] = tuple(target_days)
            if must_include_poi_ids:
                initial_state["must_include_poi_ids"] = tuple(must_include_poi_ids)
            if must_exclude_poi_ids:
                initial_state["must_exclude_poi_ids"] = tuple(must_exclude_poi_ids)
            if preserved_days:
                initial_state["preserved_days"] = dict(preserved_days)
            if locked_slots:
                initial_state["locked_slots"] = dict(locked_slots)
            if facts is not None:
                initial_state.update(
                    {
                        "facts_reused": True,
                        "candidates": facts.candidates,
                        "opening_hours_by_poi": facts.opening_hours_by_poi,
                        "weather": facts.weather,
                        "weather_status": facts.weather_status,
                        "daily_weather": facts.daily_weather,
                        "skill_version": facts.skill_version,
                    }
                )
            deadline = user_preferences.session_expires_at if user_preferences else None
            remaining = (deadline - datetime.now(UTC)).total_seconds() if deadline else None
            try:
                async with asyncio.timeout(remaining):
                    state = await self._graph.ainvoke(initial_state)
            except TimeoutError:
                if deadline is None:
                    raise
                raise ToolError("conflict", "session_constraints") from None
        finally:
            planner_compaction_var.reset(compaction_token)
            planning_memory_policy.reset(memory_token)
            _progress_callback_var.reset(token)
        best = state.get("best")
        if best is None:
            raise ToolError("invalid_data", "planner")
        itinerary, validation = best
        return PlanningResult(
            itinerary=itinerary,
            validation=validation,
            planner_rounds=state["round"],
            weather_status=state["weather_status"],
            daily_weather=state.get("daily_weather") or {},
            skill_version=state["skill_version"],
            memory_context=memory_policy.summary,
            compaction_summary=state.get("compaction_summary"),
            facts=PlanningFacts(
                candidates=memory_policy.candidate_facts
                if memory_policy.candidate_facts is not None
                else state.get("candidates") or (),
                opening_hours_by_poi=state.get("opening_hours_by_poi") or {},
                weather=state.get("weather") or {},
                weather_status=state.get("weather_status") or {},
                daily_weather=state.get("daily_weather") or {},
                skill_version=state["skill_version"],
            ),
        )


def build_planner_agent(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    skills: SkillRegistry,
    destinations: DestinationRegistry,
) -> PlannerAgent:
    runner = SkillRunner(runtime.context, skills, runtime.trace)
    graph = StateGraph(PlanningState)

    def traced(name: str, operation: Any) -> Any:
        async def invoke(state: PlanningState) -> dict[str, object]:
            started = perf_counter()
            dest_id = state["profile"].destination_id or runtime.context.destination_id or ""
            running_round = (
                min(state["round"] + 1, MAX_PLANNER_ROUNDS)
                if name == "draft_itinerary"
                else state["round"]
            )
            stage = _PROGRESS_STAGE_MAP.get(name)
            if stage is not None:
                await _emit_progress(stage, running_round, "running", dest_id)
            try:
                policy = planning_memory_policy.get()
                if policy is not None:
                    policy.ensure_session_active()
                result = await operation(state)
                if policy is not None:
                    policy.ensure_session_active()
            except ToolError as error:
                if stage is not None:
                    await _emit_progress(stage, running_round, "failed", dest_id)
                await runtime.trace.record(
                    node=name,
                    event_type="workflow_step",
                    started=started,
                    status="error",
                    metadata={"action": "node", "code": error.code, "round": running_round},
                )
                raise
            completed_round = (
                result["round"]
                if isinstance(result, dict) and isinstance(result.get("round"), int)
                else running_round
            )
            if stage is not None:
                await _emit_progress(stage, completed_round, "completed", dest_id)
            await runtime.trace.record(
                node=name,
                event_type="workflow_step",
                started=started,
                status="success",
                metadata={"action": "node", "round": completed_round},
            )
            return result

        return invoke

    load_skill = create_load_skill_node(runner)
    graph.add_node(
        "load_skill",
        traced(
            "load_skill",
            lambda state: load_skill({"skill_name": state.get("skill_name", SKILL_NAME)}),
        ),
    )
    graph.add_node(
        "gather_facts",
        traced("gather_facts", create_gather_facts_node(runtime, tools, runner, destinations)),
    )
    graph.add_node(
        "draft_itinerary", traced("draft_itinerary", create_draft_itinerary_node(runtime))
    )
    enrich_slots = create_enrich_slots_node(runtime, tools, destinations)
    graph.add_node("enrich_slots", traced("enrich_slots", enrich_slots))
    graph.add_node(
        "validate_draft",
        traced("validate_draft", create_validate_draft_node(destinations, runtime, enrich_slots)),
    )
    graph.add_edge(START, "load_skill")
    graph.add_edge("load_skill", "gather_facts")
    graph.add_edge("gather_facts", "draft_itinerary")
    graph.add_edge("draft_itinerary", "enrich_slots")
    graph.add_edge("enrich_slots", "validate_draft")
    graph.add_conditional_edges("validate_draft", _after_validate)
    return PlannerAgent(graph.compile(), runtime)


@lru_cache(maxsize=1)
def get_planner_resources() -> PlannerResources:
    destinations = DestinationRegistry()
    http = ProviderHttpClient()
    skills = SkillRegistry()
    skills.check_all()
    return PlannerResources(
        destinations=destinations,
        tools=AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
            travel=TravelTimeTool(destinations, http),
        ),
        skills=skills,
    )


def create_planner_agent(runtime: AgentRuntime, booking_service: Any | None = None) -> PlannerAgent:
    """Ghép planner graph với runtime request-scoped và tool/skill dùng chung an toàn."""
    resources = get_planner_resources()
    tools = resources.tools
    if booking_service is not None:
        tools = tools.with_booking(BookingToolSet(booking_service, runtime.context))
    return build_planner_agent(runtime, tools, resources.skills, resources.destinations)


## Kết quả: trả PlanningResult bản tốt nhất; không draft nào parse được → ToolError invalid_data.
