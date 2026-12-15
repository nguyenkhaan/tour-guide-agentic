"""FastAPI dependency providers and workflow wiring for general travel assistant chat (D-29)."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Annotated, Literal

import httpx
from fastapi import Depends
from langchain_core.tools import StructuredTool
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry, describe_tools
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.assistant_chat.contract import ASSISTANT_TOOL_NAMES
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
from src.agentic.workflows.narration.graph import NarrationGraph
from src.agentic.workflows.place_qa.contract import PlaceQaDecision
from src.agentic.workflows.place_qa.graph import PlaceQaGraph
from src.core.qdrant import get_qdrant_client
from src.core.setting import get_settings
from src.db import get_db
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.narration.narration_dto import NarrationResponse
from src.services.destination_registry import DestinationRegistry
from src.services.rag_embedding import GeminiEmbedder


@asynccontextmanager
async def assistant_chat_graph(
    runtime: AgentRuntime,
    destinations: DestinationRegistry,
    session: AsyncSession,
) -> AsyncIterator[AssistantChatGraph]:
    """Wire AssistantChatGraph with scoped read-only tools only after destination verification."""
    config = get_agent_model_config()
    settings = get_settings()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    qdrant_client = None
    http_client: httpx.Client | None = None
    knowledge: RetrieveKnowledgeTool | None = None
    if gemini_key and settings.qdrant_url and settings.qdrant_api_key:
        try:
            qdrant_client = await asyncio.to_thread(get_qdrant_client, settings)
            http_client = httpx.Client(timeout=10)
            knowledge = RetrieveKnowledgeTool(
                destinations,
                GeminiEmbedder(http_client, gemini_key).embed_query,
                qdrant_client,
                collection_name=settings.qdrant_collection_name,
                collection_version=settings.qdrant_collection_version,
                retrieval_mode=settings.rag_retrieval_mode,
            )
        except ValueError:
            qdrant_client = None
            if http_client is not None:
                http_client.close()
                http_client = None

    try:
        registry = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            WeatherForecastTool(destinations, ProviderHttpClient()),
            knowledge=knowledge,
            travel=TravelTimeTool(destinations, ProviderHttpClient()),
            session=session,
        )

        def tool_provider(destination_id: str) -> dict[str, StructuredTool]:
            scoped = AuthenticatedRunContext(
                user_id=runtime.context.user_id,
                trip_id=None,
                destination_id=destination_id,
                agent_session_id=runtime.context.agent_session_id,
                run_id=runtime.context.run_id,
                actor="assistant_chat",
            )
            tools: dict[str, StructuredTool] = {}
            for name in ASSISTANT_TOOL_NAMES:
                try:
                    tools[name] = registry.require(name, scoped)
                except ToolError:
                    continue
            return tools

        async def answer_place(
            question: str,
            destination_id: str,
            poi_ids: tuple[str, ...],
            language: Literal["vi", "en"],
        ) -> NarrationResponse:
            scoped = runtime.context.model_copy(update={"destination_id": destination_id})
            scoped_runtime = replace(
                runtime, context=scoped, trace=TraceRecorder(scoped, runtime.trace._sink)
            )
            retrieval = registry.require("retrieve_knowledge", scoped)
            return await PlaceQaGraph(
                scoped_runtime,
                destinations=destinations,
                narration_graph=NarrationGraph(scoped_runtime, retrieval, destinations),
            ).answer(
                PlaceQaDecision(route="knowledge"),
                language=language,
                question=question,
                poi_ids=poi_ids,
            )

        # Read schemas only. This does not select a destination for the chat or execute a tool.
        catalog = destinations.catalog()
        definitions = describe_tools(tool_provider(catalog[0].destination_id)) if catalog else []
        yield AssistantChatGraph(
            runtime,
            destinations=destinations,
            tool_provider=tool_provider,
            counter=LangChainModelFactory(config).token_counter(),
            budget=build_context_budget(config),
            place_runner=answer_place,
            tool_definitions=definitions,
        )
    finally:
        if http_client is not None:
            http_client.close()
        if qdrant_client is not None:
            qdrant_client.close()


def get_assistant_chat_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AssistantChatService:
    return AssistantChatService(db, graph_factory=assistant_chat_graph)
