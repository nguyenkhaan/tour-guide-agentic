"""Wire the read-only companion graph to the server-scoped tool registry (D-27)."""

import asyncio
import os
from collections.abc import AsyncIterator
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
from src.agentic.workflows.narration.graph import NarrationGraph
from src.agentic.workflows.trip_companion.contract import COMPANION_TOOL_NAMES, CompanionToolName
from src.agentic.workflows.trip_companion.graph import TripCompanionGraph
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.modules.narration.narration_dto import Language, NarrationResponse
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder


@asynccontextmanager
async def companion_graph(
    runtime: AgentRuntime, destinations: DestinationRegistry, session: AsyncSession
) -> AsyncIterator[TripCompanionGraph]:
    """Operational tools plus a trip-gated verified RAG callback, initialized only on use."""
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
        if name == "retrieve_knowledge":
            continue
        try:
            tools[name] = registry.require(name, runtime.context)
        except ToolError:
            continue

    async def answer_place(question: str, poi_id: str, language: Language) -> NarrationResponse:
        settings = get_settings()
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not gemini_key or not settings.qdrant_url or not settings.qdrant_api_key:
            raise ToolError("unavailable", "retrieve_knowledge")
        try:
            qdrant = await asyncio.to_thread(get_qdrant_client, settings)
        except (ValueError, httpx.HTTPError):
            raise ToolError("unavailable", "retrieve_knowledge", True) from None
        try:
            with httpx.Client(timeout=10) as client:
                knowledge = RetrieveKnowledgeTool(
                    destinations,
                    GeminiEmbedder(client, gemini_key).embed_query,
                    qdrant,
                    collection_name=settings.qdrant_collection_name,
                    collection_version=settings.qdrant_collection_version,
                    retrieval_mode=settings.rag_retrieval_mode,
                )
                retrieval = registry.with_knowledge(knowledge).require(
                    "retrieve_knowledge", runtime.context
                )
                return await NarrationGraph(runtime, retrieval, destinations).run(
                    question, poi_id, language, "short"
                )
        except (ValueError, httpx.HTTPError):
            raise ToolError("unavailable", "retrieve_knowledge", True) from None
        finally:
            qdrant.close()

    yield TripCompanionGraph(
        runtime,
        tools,
        LangChainModelFactory(config).token_counter(),
        build_context_budget(config),
        destinations,
        knowledge_runner=answer_place,
    )
