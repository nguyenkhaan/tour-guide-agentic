"""Wire the read-only companion graph to the server-scoped tool registry (D-27)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.trip_companion.contract import COMPANION_TOOL_NAMES, CompanionToolName
from src.agentic.workflows.trip_companion.graph import TripCompanionGraph
from src.services.destination_registry import DestinationRegistry


@asynccontextmanager
async def companion_graph(
    runtime: AgentRuntime, destinations: DestinationRegistry, session: AsyncSession
) -> AsyncIterator[TripCompanionGraph]:
    """Companion has operational trip tools only; no embedding or knowledge client."""
    config = get_agent_model_config()
    registry = AgentToolRegistry(
        destinations,
        PoiSearchTool(destinations),
        WeatherForecastTool(destinations, ProviderHttpClient()),
        travel=TravelTimeTool(destinations, ProviderHttpClient()),
        session=session,
    )
    tools: dict[CompanionToolName, Any] = {}
    for name in COMPANION_TOOL_NAMES:
        try:
            tools[name] = registry.require(name, runtime.context)
        except ToolError:
            continue
    yield TripCompanionGraph(
        runtime,
        tools,
        LangChainModelFactory(config).token_counter(),
        build_context_budget(config),
        destinations,
    )
