"""Wire the read-only companion graph to the server-scoped tool registry (D-27)."""

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.trip_companion.contract import COMPANION_TOOL_NAMES, CompanionToolName
from src.agentic.workflows.trip_companion.graph import TripCompanionGraph
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.modules.trip_companion.companion_runs import blocking_runner
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder

CLIENT_CLOSE_DELAY_SECONDS = 30.0


def close_later(*closers: Callable[[], object], delay: float = CLIENT_CLOSE_DELAY_SECONDS) -> None:
    """Close provider clients after a grace period.

    Cancelling a run cannot stop a worker thread already inside a blocking retrieval call, so
    closing its clients immediately would make that thread fail noisily.
    """

    def run() -> None:
        for close in closers:
            try:
                close()
            except Exception:
                continue

    asyncio.get_running_loop().call_later(delay, run)


async def _qdrant_client() -> Any | None:
    settings = get_settings()
    if not os.getenv("GEMINI_API_KEY", "").strip():
        return None
    if not settings.qdrant_url or not settings.qdrant_api_key:
        return None
    try:
        return await asyncio.to_thread(get_qdrant_client, settings)
    except ValueError:
        return None


@asynccontextmanager
async def companion_graph(
    runtime: AgentRuntime, destinations: DestinationRegistry, session: AsyncSession
) -> AsyncIterator[TripCompanionGraph]:
    """Missing RAG configuration only drops retrieve_knowledge; the companion still answers."""
    config = get_agent_model_config()
    settings = get_settings()
    client = await _qdrant_client()
    http = httpx.Client(timeout=10)
    try:
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, ProviderHttpClient()),
            travel=TravelTimeTool(destinations, ProviderHttpClient()),
            session=session,
        )
        if client is not None:
            registry = registry.with_knowledge(
                RetrieveKnowledgeTool(
                    destinations,
                    GeminiEmbedder(http, os.environ["GEMINI_API_KEY"].strip()).embed_query,
                    client,
                    collection_name=settings.qdrant_collection_name,
                    collection_version=settings.qdrant_collection_version,
                    run_blocking=blocking_runner(runtime.context.user_id),
                )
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
        )
    finally:
        close_later(*([client.close] if client is not None else []), http.close)
