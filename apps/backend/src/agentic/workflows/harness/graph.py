# Biên dịch graph cố định skill → facts → model và cung cấp factory request-scoped cho FastAPI.
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime, create_agent_runtime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.state.harness import HarnessState
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.harness.contract import HarnessResult
from src.agentic.workflows.harness.nodes.generate_result import create_generate_result_node
from src.agentic.workflows.harness.nodes.load_skill import create_load_skill_node
from src.agentic.workflows.harness.nodes.prepare_facts import create_prepare_facts_node
from src.services.destination_registry import DestinationRegistry


@dataclass(frozen=True, slots=True)
class HarnessResources:
    tools: AgentToolRegistry
    skills: SkillRegistry


class HarnessWorkflow:
    def __init__(self, graph: Any, context: AuthenticatedRunContext) -> None:
        self._graph = graph
        self._context = context

    async def run(
        self,
        forecast_date: date,
        skill_name: str = "itinerary-planning",
    ) -> HarnessResult:
        if self._context.destination_id is None:
            raise ToolError("invalid_data", "harness")
        state = await self._graph.ainvoke(
            {
                "skill_name": skill_name,
                "forecast_date": forecast_date.isoformat(),
            }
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
    graph.add_node("load_skill", create_load_skill_node(runner))
    graph.add_node("prepare_facts", create_prepare_facts_node(runtime, tools, runner))
    graph.add_node("generate_result", create_generate_result_node(runtime))
    graph.add_edge(START, "load_skill")
    graph.add_edge("load_skill", "prepare_facts")
    graph.add_edge("prepare_facts", "generate_result")
    graph.add_edge("generate_result", END)
    return HarnessWorkflow(graph.compile(), runtime.context)


@lru_cache(maxsize=1)
def get_harness_resources() -> HarnessResources:
    destinations = DestinationRegistry()
    http = ProviderHttpClient()
    skills = SkillRegistry()
    skills.check_all()
    return HarnessResources(
        tools=AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, http),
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
