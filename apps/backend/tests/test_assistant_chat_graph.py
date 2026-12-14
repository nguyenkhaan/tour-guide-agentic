import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph


class AssistantChatGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.events: list[TraceEvent] = []
        self.model = LangChainModelFactory(
            AgentModelConfig("openai", "test-model", "synthetic-test-only", 1000, 0, 0, 100)
        )
        context = AuthenticatedRunContext(
            user_id="test-owner", trip_id=None, actor="assistant_chat"
        )
        self.graph = AssistantChatGraph(
            AgentRuntime(
                context, self.model, TraceRecorder(context, self.record), "openai", "test-model"
            )
        )

    async def record(self, event: TraceEvent) -> None:
        self.events.append(event)

    async def test_returns_text_blocks_and_traces_provider_usage_without_message_text(self) -> None:
        messages = [SystemMessage(content="System prompt"), HumanMessage(content="Private input")]
        raw = AIMessage(
            content=[{"type": "text", "text": "Plain answer"}],
            usage_metadata={"input_tokens": 23, "output_tokens": 4, "total_tokens": 27},
            response_metadata={"model_name": "resolved-model"},
        )
        with (
            patch.object(self.model, "chat", return_value=RunnableLambda(lambda prompt: raw)),
            patch.object(self.model, "structured") as structured,
        ):
            self.assertEqual(await self.graph.run(messages), "Plain answer")
            structured.assert_not_called()
        (event,) = self.events
        self.assertEqual((event.node, event.event_type), ("assistant_chat_respond", "model_call"))
        self.assertEqual(event.payload.input_tokens, 23)
        self.assertEqual(event.payload.resolved_model, "resolved-model")
        self.assertNotIn("Private input", event.model_dump_json())
        self.assertNotIn("Plain answer", event.model_dump_json())

    async def test_empty_reply_is_an_invalid_model_response(self) -> None:
        chat = RunnableLambda(lambda prompt: AIMessage(content="  "))
        with (
            patch.object(self.model, "chat", return_value=chat),
            self.assertRaises(ToolError) as error,
        ):
            await self.graph.run([HumanMessage(content="Hi")])
        self.assertEqual(error.exception.code, "invalid_data")
        (event,) = self.events
        self.assertEqual(event.payload.status, "error")
