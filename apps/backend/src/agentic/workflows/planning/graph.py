# Biên dịch planner graph load_skill → gather_facts → draft → enrich → validate, sửa tối đa bốn vòng.
from dataclasses import dataclass
from functools import lru_cache
from time import perf_counter
from typing import Any
from uuid import UUID

from langgraph.graph import END, START, StateGraph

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
from src.agentic.workflows.planning.contract import MAX_PLANNER_ROUNDS, PlannerDraft, PlanningResult
from src.agentic.workflows.planning.nodes.draft_itinerary import create_draft_itinerary_node
from src.agentic.workflows.planning.nodes.enrich_slots import create_enrich_slots_node
from src.agentic.workflows.planning.nodes.gather_facts import SKILL_NAME, create_gather_facts_node
from src.agentic.workflows.planning.nodes.validate_draft import create_validate_draft_node
from src.api.dtos.trip_profile import TripProfile
from src.modules.mocks.mock_booking import mock_booking_gateway
from src.services.destination_registry import DestinationRegistry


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
        feedback: list[str] | None = None,
        previous_draft: PlannerDraft | None = None,
    ) -> PlanningResult:
        if (
            profile.route != "plan"
            or profile.destination_id != self._runtime.context.destination_id
        ):
            raise ToolError("conflict", "planner")
        state = await self._graph.ainvoke(
            {
                "profile": profile,
                "trip_id": trip_id,
                "round": 0,
                "feedback": feedback or [],
                "draft": previous_draft,
            }
        )
        best = state.get("best")
        if best is None:
            raise ToolError("invalid_data", "planner")
        itinerary, validation = best
        return PlanningResult(
            itinerary=itinerary,
            validation=validation,
            planner_rounds=state["round"],
            weather_status=state["weather_status"],
            skill_version=state["skill_version"],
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
            try:
                result = await operation(state)
            except ToolError as error:
                await runtime.trace.record(
                    node=name,
                    event_type="workflow_step",
                    started=started,
                    status="error",
                    metadata={"action": "node", "code": error.code},
                )
                raise
            await runtime.trace.record(
                node=name,
                event_type="workflow_step",
                started=started,
                status="success",
                metadata={"action": "node", "round": state["round"]},
            )
            return result

        return invoke

    load_skill = create_load_skill_node(runner)
    graph.add_node(
        "load_skill",
        traced("load_skill", lambda state: load_skill({"skill_name": SKILL_NAME})),
    )
    graph.add_node(
        "gather_facts", traced("gather_facts", create_gather_facts_node(runtime, tools, runner))
    )
    graph.add_node(
        "draft_itinerary", traced("draft_itinerary", create_draft_itinerary_node(runtime))
    )
    graph.add_node(
        "enrich_slots",
        traced("enrich_slots", create_enrich_slots_node(runtime, tools, destinations)),
    )
    graph.add_node(
        "validate_draft",
        traced("validate_draft", create_validate_draft_node(destinations, runtime)),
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
    from src.modules.booking.booking_service import BookingService

    destinations = DestinationRegistry()
    http = ProviderHttpClient()
    skills = SkillRegistry()
    skills.check_all()
    booking_service = BookingService(gateway=mock_booking_gateway)
    return PlannerResources(
        destinations=destinations,
        tools=AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
            travel=TravelTimeTool(destinations, http),
            booking=BookingToolSet(booking_service),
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
