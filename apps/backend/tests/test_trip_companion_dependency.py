"""Companion exposes operational reads plus a lazy, server-bound verified RAG callback."""

import unittest
from unittest.mock import Mock, patch

from src.agentic.model.config import AgentModelConfig
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.workflows.trip_companion.contract import COMPANION_TOOL_NAMES
from src.modules.trip_companion.companion_dependency import companion_graph
from src.services.destination_registry import DestinationRegistry
from tests.companion_fakes import FakeRuntime, ScriptedModel


class CompanionDependencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_operational_tools_without_any_embedding_or_qdrant_client(self):
        config = AgentModelConfig("openai", "synthetic", "synthetic", 10000, 0, 0, 1024, 32000)
        with (
            patch(
                "src.modules.trip_companion.companion_dependency.get_agent_model_config",
                return_value=config,
            ),
            patch("src.core.qdrant.get_qdrant_client") as qdrant,
            patch("src.services.rag_embedding.GeminiEmbedder") as embedder,
            patch.object(AgentToolRegistry, "with_knowledge") as knowledge,
        ):
            async with companion_graph(
                FakeRuntime(ScriptedModel([])), DestinationRegistry(), Mock()
            ) as graph:
                self.assertEqual(
                    set(graph._tools), set(COMPANION_TOOL_NAMES) - {"retrieve_knowledge"}
                )
                self.assertNotIn("retrieve_knowledge", graph._tools)
            qdrant.assert_not_called()
            embedder.assert_not_called()
            knowledge.assert_not_called()

    async def test_rag_reuses_verified_trip_context_and_closes_clients(self):
        import os
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        config = AgentModelConfig("openai", "synthetic", "synthetic", 10000, 0, 0, 1024, 32000)
        runtime = FakeRuntime(ScriptedModel([]))
        prefix = "src.modules.trip_companion.companion_dependency."
        synthetic_embedding_material = "synthetic-embedding-material"
        synthetic_qdrant_material = "synthetic-qdrant-material"
        settings = SimpleNamespace(
            qdrant_url="https://example.test",
            qdrant_api_key=synthetic_qdrant_material,
            qdrant_collection_name="synthetic",
            qdrant_collection_version="v1",
            rag_retrieval_mode="dense",
        )
        with (
            patch(prefix + "get_agent_model_config", return_value=config),
            patch(prefix + "get_settings", return_value=settings),
            patch.dict(os.environ, {"GEMINI_API_KEY": synthetic_embedding_material}),
            patch(prefix + "get_qdrant_client") as client,
            patch(prefix + "GeminiEmbedder"),
            patch(prefix + "RetrieveKnowledgeTool"),
            patch.object(AgentToolRegistry, "with_knowledge") as scoped,
            patch(prefix + "NarrationGraph") as narration,
        ):
            narration.return_value.run = AsyncMock(return_value=object())
            async with companion_graph(runtime, DestinationRegistry(), Mock()) as graph:
                client.assert_not_called()
                await graph._knowledge_runner("Lịch sử ga?", "da-lat:poi:ga-da-lat", "vi")
            self.assertIs(narration.call_args.args[0], runtime)
            self.assertIs(scoped.return_value.require.call_args.args[1], runtime.context)
            client.return_value.close.assert_called_once()
            narration.return_value.run.assert_awaited_once_with(
                "Lịch sử ga?", "da-lat:poi:ga-da-lat", "vi", "short"
            )


if __name__ == "__main__":
    unittest.main()
