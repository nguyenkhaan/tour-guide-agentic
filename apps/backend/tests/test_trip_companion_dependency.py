"""Companion binds operational tools only and never allocates RAG clients."""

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
                self.assertEqual(set(graph._tools), set(COMPANION_TOOL_NAMES))
                self.assertNotIn("retrieve_knowledge", graph._tools)
            qdrant.assert_not_called()
            embedder.assert_not_called()
            knowledge.assert_not_called()


if __name__ == "__main__":
    unittest.main()
