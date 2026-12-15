from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from langchain_core.tools import StructuredTool
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.contract import SkillContract
from src.agentic.skills.registry import (
    CHATBOT_SKILL_NAMES,
    SkillRegistry,
    render_skill_prompt_catalog,
)
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.adjust_itinerary.tool import (
    AdjustItineraryRunner,
    AdjustItineraryStager,
    AdjustItineraryTool,
)
from src.agentic.tools.create_itinerary.tool import (
    CreateItineraryRunner,
    CreateItineraryStager,
    CreateItineraryTool,
)
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.list_user_trips.tool import TripSelectionPublisher
from src.agentic.tools.query_location_knowledge.tool import (
    LocationKnowledgeRunner,
    QueryLocationKnowledgeTool,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.narration.graph import NarrationGraph
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import TripLanguage


@dataclass(frozen=True, slots=True)
class ChatbotWorkflowTools:
    create_itinerary: CreateItineraryTool | None = None
    adjust_itinerary: AdjustItineraryTool | None = None
    query_location_knowledge: QueryLocationKnowledgeTool | None = None


@dataclass(frozen=True, slots=True)
class ChatbotCapabilities:
    context: AuthenticatedRunContext
    skills: tuple[SkillContract, ...]
    skill_prompt_catalog: str
    tool_registry: AgentToolRegistry
    tools: tuple[StructuredTool, ...]
    skill_runner: SkillRunner


def build_chatbot_capabilities(
    runtime: AgentRuntime,
    *,
    destinations: DestinationRegistry,
    poi: PoiSearchTool,
    weather: WeatherForecastTool,
    knowledge: RetrieveKnowledgeTool | None = None,
    travel: TravelTimeTool | None = None,
    session: AsyncSession | None = None,
    skill_registry: SkillRegistry | None = None,
    create_itinerary_runner: CreateItineraryRunner | None = None,
    adjust_itinerary_runner: AdjustItineraryRunner | None = None,
    location_knowledge_runner: LocationKnowledgeRunner | None = None,
    narration_graph_instance: NarrationGraph | None = None,
    version_resolver: Callable[[AuthenticatedRunContext], Awaitable[int]] | None = None,
    skill_names: Sequence[str] | None = None,
    trip_selection_publisher: TripSelectionPublisher | None = None,
    create_itinerary_stager: CreateItineraryStager | None = None,
    adjust_itinerary_stager: AdjustItineraryStager | None = None,
) -> ChatbotCapabilities:
    context = runtime.context
    if context.actor != "chatbot":
        raise ToolError("permission_denied", "tool_registry")
    destination = context.destination_id
    registry = skill_registry or SkillRegistry()
    selected = sorted(CHATBOT_SKILL_NAMES) if skill_names is None else skill_names
    skills = tuple(registry.load(name) for name in selected)
    runner = SkillRunner(context, registry, runtime.trace)
    graph = narration_graph_instance
    if (
        graph is None
        and location_knowledge_runner is None
        and knowledge is not None
        and destination is not None
    ):
        graph = NarrationGraph(runtime, knowledge.bind(destination), destinations)
    if location_knowledge_runner is None and knowledge is not None:

        async def dynamic_location(
            call_context: AuthenticatedRunContext,
            question: str,
            poi_id: str | None,
            language: TripLanguage,
            mode: Literal["short", "detailed"],
        ):
            scoped_destination = call_context.destination_id
            if scoped_destination is None:
                raise ToolError("invalid_data", "query_location_knowledge")
            scoped_runtime = replace(
                runtime,
                context=call_context,
                trace=runtime.trace.with_context(call_context),
            )
            return await NarrationGraph(
                scoped_runtime,
                knowledge.bind(scoped_destination),
                destinations,
            ).run(question, poi_id, language, mode)

        location_knowledge_runner = dynamic_location
    travel = travel or TravelTimeTool(destinations, ProviderHttpClient())
    workflows = ChatbotWorkflowTools(
        CreateItineraryTool(
            destinations,
            session=session,
            runner=create_itinerary_runner,
            skills=runner,
            preview_stager=create_itinerary_stager,
        )
        if session is not None or create_itinerary_runner is not None
        else None,
        AdjustItineraryTool(
            destinations,
            session=session,
            runner=adjust_itinerary_runner,
            skills=runner,
            version_resolver=version_resolver,
            preview_stager=adjust_itinerary_stager,
        )
        if session is not None or adjust_itinerary_runner is not None
        else None,
        QueryLocationKnowledgeTool(
            destinations, runner=location_knowledge_runner, graph=graph, skills=runner
        ),
    )
    tools = AgentToolRegistry(
        destinations,
        poi,
        weather,
        knowledge=knowledge,
        travel=travel,
        session=session,
        chatbot_workflows=workflows,
        trip_selection_publisher=trip_selection_publisher,
    )
    return ChatbotCapabilities(
        context,
        skills,
        render_skill_prompt_catalog(skills),
        tools,
        tools.for_context(context),
        runner,
    )
