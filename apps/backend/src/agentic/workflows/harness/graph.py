# Biên dịch graph cố định skill → facts → model và cung cấp factory request-scoped cho FastAPI.
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from time import perf_counter
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.harness import HarnessState
from src.agentic.tools.booking.tools import BookingToolSet
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.harness.contract import HarnessResult
from src.agentic.workflows.harness.nodes.generate_result import create_generate_result_node
from src.agentic.workflows.harness.nodes.load_skill import create_load_skill_node
from src.agentic.workflows.harness.nodes.prepare_facts import create_prepare_facts_node
from src.modules.mocks.mock_booking import mock_booking_gateway
from src.services.destination_registry import DestinationRegistry


@dataclass(frozen=True, slots=True)
class HarnessResources:
    tools: AgentToolRegistry
    skills: SkillRegistry


class HarnessWorkflow:
    def __init__(self, graph: Any, context: AuthenticatedRunContext, trace: TraceRecorder) -> None:
        self._graph = graph
        self._context = context
        self._trace = trace

    async def run(
        self,
        forecast_date: date,
        skill_name: str = "itinerary-planning",
    ) -> HarnessResult:
        if self._context.destination_id is None:
            raise ToolError("invalid_data", "harness")
        started = perf_counter()
        try:
            state = await self._graph.ainvoke(
                {
                    "skill_name": skill_name,
                    "forecast_date": forecast_date.isoformat(),
                }
            )
        except ToolError as error:
            await self._trace.record(
                node="harness_result",
                event_type="workflow_step",
                started=started,
                status="error",
                metadata={
                    "action": "preliminary_result",
                    "code": error.code,
                    "retryable": error.retryable,
                },
            )
            raise
        await self._trace.record(
            node="harness_result",
            event_type="workflow_step",
            started=started,
            status="success",
            metadata={
                "action": "preliminary_result",
                "data_status": "requires_planner_validation",
            },
        )
        return HarnessResult(
            destination_id=self._context.destination_id,
            poi_ids=state["poi_ids"],
            weather_status=state["weather_status"],
            ready_for_validation=state["ready_for_validation"],
        )


def build_harness_workflow(
    runtime: AgentRuntime,
    tools: AgentToolRegistry,
    skills: SkillRegistry,
) -> HarnessWorkflow:
    runner = SkillRunner(runtime.context, skills, runtime.trace)
    graph = StateGraph(HarnessState)

    def traced_node(name: str, predecessor: str, operation: Any) -> Any:
        async def invoke(state: HarnessState) -> dict[str, object]:
            started = perf_counter()
            await runtime.trace.record(
                node=name,
                event_type="workflow_step",
                started=started,
                status="success",
                metadata={"action": "edge", "source": predecessor},
            )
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
                metadata={"action": "node"},
            )
            return result

        return invoke

    graph.add_node("load_skill", traced_node("load_skill", "START", create_load_skill_node(runner)))
    graph.add_node(
        "prepare_facts",
        traced_node(
            "prepare_facts", "load_skill", create_prepare_facts_node(runtime, tools, runner)
        ),
    )
    graph.add_node(
        "generate_result",
        traced_node("generate_result", "prepare_facts", create_generate_result_node(runtime)),
    )
    graph.add_edge(START, "load_skill")
    graph.add_edge("load_skill", "prepare_facts")
    graph.add_edge("prepare_facts", "generate_result")
    graph.add_edge("generate_result", END)
    return HarnessWorkflow(graph.compile(), runtime.context, runtime.trace)


@lru_cache(maxsize=1)
def get_harness_resources() -> HarnessResources:
    from src.modules.booking.booking_service import BookingService

    destinations = DestinationRegistry()
    http = ProviderHttpClient()
    skills = SkillRegistry()
    skills.check_all()
    booking_service = BookingService(gateway=mock_booking_gateway)
    return HarnessResources(
        tools=AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
            travel=TravelTimeTool(destinations, http),
            booking=BookingToolSet(booking_service),
        ),
        skills=skills,
    )


def create_harness_workflow(
    *,
    context: AuthenticatedRunContext,
    session: AsyncSession,
) -> HarnessWorkflow:
    resources = get_harness_resources()
    runtime = create_agent_runtime(context=context, session=session)
    return build_harness_workflow(runtime, resources.tools, resources.skills)


## Kết quả: trả HarnessWorkflow LangGraph request-scoped với dependency dùng chung an toàn.
