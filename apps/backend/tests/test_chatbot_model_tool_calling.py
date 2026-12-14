import asyncio
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI

from src.agentic.model import contract as model_contract
from src.agentic.model.config import AgentModelConfig
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime import model_call
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent

SYNTHETIC_MODEL_CREDENTIAL = "offline-model-placeholder"
PRIVATE_PROMPT_MARKER = "synthetic private model prompt"


def _lookup(poi_id: str) -> str:
    return poi_id


class _StructuredOnlyProvider:
    def structured(self, schema: type) -> RunnableLambda:
        return RunnableLambda(lambda _: schema(ok=True))


class _RejectedByProvider(Exception):
    status_code = 401


class ChatbotModelToolCallingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.factory = LangChainModelFactory(
            AgentModelConfig(
                provider="openai",
                model="gpt-4o-mini",
                api_key=SYNTHETIC_MODEL_CREDENTIAL,
                timeout_ms=100,
                max_retries=1,
                temperature=0,
                max_output_tokens=256,
            )
        )
        self.tools = (
            StructuredTool.from_function(
                _lookup, name="get_poi", description="Find a public point of interest"
            ),
        )
        self.messages = [HumanMessage(content=PRIVATE_PROMPT_MARKER)]
        self.message = AIMessage(
            content="",
            tool_calls=[
                {"name": "get_poi", "args": {"poi_id": "da-lat:poi:002"}, "id": "call_fixture"}
            ],
            usage_metadata={"input_tokens": 12, "output_tokens": 4, "total_tokens": 16},
        )
        self.events: list[TraceEvent] = []
        context = AuthenticatedRunContext(
            user_id="synthetic-user", trip_id=None, destination_id="da-lat"
        )

        async def sink(event: TraceEvent) -> None:
            self.events.append(event)

        self.runtime = AgentRuntime(
            context=context,
            model=self.factory,
            trace=TraceRecorder(context, sink),
            model_provider="openai",
            model_name="gpt-4o-mini",
        )

    def test_tool_calling_protocol_does_not_expand_structured_only_provider(self) -> None:
        self.assertTrue(
            hasattr(model_contract, "ToolCallingModelProvider"), "missing tool model protocol"
        )
        self.assertTrue(hasattr(model_contract.AgentModelProvider, "structured"))
        self.assertFalse(hasattr(model_contract.AgentModelProvider, "bind_tools"))
        self.assertNotIsInstance(_StructuredOnlyProvider(), model_contract.ToolCallingModelProvider)
        self.assertIsInstance(self.factory, model_contract.ToolCallingModelProvider)

    async def test_provider_binding_omits_none_and_disables_sdk_retries(self) -> None:
        await self._assert_provider_binding(None, {})

    async def test_provider_binding_forwards_explicit_tool_choice(self) -> None:
        await self._assert_provider_binding("get_poi", {"tool_choice": "get_poi"})

    async def _assert_provider_binding(self, tool_choice: str | None, expected: dict) -> None:
        self.assertTrue(hasattr(self.factory, "bind_tools"), "missing governed tool binding")
        bound_arguments = []

        def bind(provider, tools, **kwargs):
            bound_arguments.append((provider.max_retries, tuple(tools), kwargs))
            return RunnableLambda(lambda messages: self.message)

        with patch.object(ChatOpenAI, "bind_tools", bind):
            bound = self.factory.bind_tools(self.tools, tool_choice=tool_choice)
            result = await bound.ainvoke(self.messages)
        self.assertEqual(bound_arguments, [(0, self.tools, expected)])
        self.assertEqual(result, self.message)

    async def test_tool_model_success_preserves_calls_and_provider_token_usage(self) -> None:
        self.assertTrue(
            hasattr(model_call, "invoke_tool_calling_model"), "missing tool model entrypoint"
        )
        observed_inputs = []

        async def provider(messages):
            observed_inputs.append(messages)
            return self.message

        with patch.object(ChatOpenAI, "bind_tools", return_value=RunnableLambda(provider)) as bind:
            result = await model_call.invoke_tool_calling_model(
                self.runtime, self.tools, self.messages, node="choose_tool", round_number=2
            )
        self.assertEqual(bind.call_count, 1)
        self.assertEqual(observed_inputs, [self.messages])
        self.assertEqual(result.message, self.message)
        self.assertEqual(result.tool_calls, tuple(self.message.tool_calls))
        self.assertEqual((result.usage["input_tokens"], result.usage["output_tokens"]), (12, 4))
        self.assertEqual(len(self.events), 1)
        self.assertEqual(
            (self.events[0].event_type, self.events[0].node), ("model_call", "choose_tool")
        )
        payload = self.events[0].payload
        self.assertEqual((payload.status, payload.attempt, payload.round), ("success", 1, 2))
        self.assertEqual(
            (payload.input_tokens, payload.output_tokens, payload.token_source), (12, 4, "provider")
        )
        self.assertNotIn(PRIVATE_PROMPT_MARKER, self.events[0].model_dump_json())

    async def test_one_transient_failure_retries_and_traces_each_attempt(self) -> None:
        self.assertTrue(
            hasattr(model_call, "invoke_tool_calling_model"), "missing tool model entrypoint"
        )
        attempts = 0

        async def provider(messages):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise TimeoutError
            return self.message

        with patch.object(ChatOpenAI, "bind_tools", return_value=RunnableLambda(provider)):
            result = await model_call.invoke_tool_calling_model(
                self.runtime, self.tools, self.messages, node="choose_tool"
            )
        self.assertEqual(result.message, self.message)
        self.assertEqual(attempts, 2)
        self.assertEqual(
            [
                (event.event_type, event.payload.attempt, event.payload.status, event.payload.code)
                for event in self.events
            ],
            [("model_call", 1, "error", "timeout"), ("model_call", 2, "success", None)],
        )

    async def test_hung_provider_is_cut_off_each_attempt_and_never_runs_a_third(self) -> None:
        self.assertTrue(
            hasattr(model_call, "invoke_tool_calling_model"), "missing tool model entrypoint"
        )
        cancelled_attempts = 0

        async def provider(messages):
            nonlocal cancelled_attempts
            try:
                await asyncio.Event().wait()
            finally:
                cancelled_attempts += 1

        with patch.object(ChatOpenAI, "bind_tools", return_value=RunnableLambda(provider)):
            async with asyncio.timeout(15):
                with self.assertRaises(ToolError) as raised:
                    await model_call.invoke_tool_calling_model(
                        self.runtime, self.tools, self.messages, node="choose_tool"
                    )
        self.assertEqual(raised.exception.code, "timeout")
        self.assertEqual(cancelled_attempts, 2)
        self.assertEqual(
            [(event.payload.attempt, event.payload.code) for event in self.events],
            [(1, "timeout"), (2, "timeout")],
        )

    async def test_provider_auth_failure_is_mapped_once_without_leaking_details(self) -> None:
        self.assertTrue(
            hasattr(model_call, "invoke_tool_calling_model"), "missing tool model entrypoint"
        )
        attempts = 0

        async def provider(messages):
            nonlocal attempts
            attempts += 1
            raise _RejectedByProvider(PRIVATE_PROMPT_MARKER)

        with patch.object(ChatOpenAI, "bind_tools", return_value=RunnableLambda(provider)):
            with self.assertRaises(ToolError) as raised:
                await model_call.invoke_tool_calling_model(
                    self.runtime, self.tools, self.messages, node="choose_tool"
                )
        self.assertEqual(raised.exception.code, "permission_denied")
        self.assertEqual(attempts, 1)
        self.assertEqual(len(self.events), 1)
        self.assertEqual(
            (self.events[0].event_type, self.events[0].payload.code),
            ("model_call", "permission_denied"),
        )
        self.assertNotIn(PRIVATE_PROMPT_MARKER, self.events[0].model_dump_json())
