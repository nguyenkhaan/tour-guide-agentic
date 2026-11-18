import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.trip_assistant.graph import TripAssistantGraph
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder


class TripAssistantConfigurationError(Exception):
    pass


@asynccontextmanager
async def trip_assistant_graph(
    runtime: AgentRuntime, destinations: DestinationRegistry, session: AsyncSession
) -> AsyncIterator[TripAssistantGraph]:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    settings = get_settings()
    if not key or not settings.qdrant_url or not settings.qdrant_api_key:
        raise TripAssistantConfigurationError
    try:
        client = await asyncio.to_thread(get_qdrant_client, settings)
    except ValueError:
        raise TripAssistantConfigurationError from None
    try:
        with httpx.Client(timeout=10) as http:
            knowledge = RetrieveKnowledgeTool(
                destinations,
                GeminiEmbedder(http, key).embed_query,
                client,
                collection_name=settings.qdrant_collection_name,
                collection_version=settings.qdrant_collection_version,
            )
            registry = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                WeatherForecastTool(destinations, ProviderHttpClient()),
                knowledge,
                session=session,
            )
            yield TripAssistantGraph(
                runtime,
                registry.require("get_trip_context", runtime.context),
                registry.require("retrieve_knowledge", runtime.context),
            )
    finally:
        client.close()
