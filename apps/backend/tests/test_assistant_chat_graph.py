import unittest
from importlib import import_module
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.chatbot_bundle import build_chatbot_capabilities
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
from src.modules.narration.narration_dto import CitationResponse, NarrationResponse
from src.services.destination_registry import DestinationRegistry
from tests.test_chatbot_skills_and_tools import (
    CREATE_ARGS,
    PRIVATE_PROMPT,
    _itinerary,
    _PoiHandler,
    _Travel,
    _WeatherHandler,
)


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


class _ScriptedToolModel:
    def __init__(self, script: list[object]) -> None:
        self.script = script
        self.position = 0
        self.calls: list[tuple[str | None, list[object]]] = []
        self.bound_tools: list[tuple[str, ...]] = []
        self.tool_choices: list[str | None] = []

    def bind_tools(self, tools, *, tool_choice: str | None = None) -> RunnableLambda:
        names = tuple(getattr(tool, "name", str(tool)) for tool in tools)
        self.bound_tools.append(names)
        self.tool_choices.append(tool_choice)

        async def respond(messages):
            self.calls.append((tool_choice, list(messages)))
            if self.position >= len(self.script):
                raise AssertionError("scripted model ran out of responses")
            response = self.script[self.position]
            self.position += 1
            return response(messages, tool_choice) if callable(response) else response

        return RunnableLambda(respond)


def _tool_call(name: str, arguments: dict, call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": arguments, "id": call_id, "type": "tool_call"}],
    )


class AssistantChatToolGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.events: list[TraceEvent] = []
        self.create = AsyncMock()
        self.adjust = AsyncMock()
        self.narrate = AsyncMock()
        self.resolve_version = AsyncMock(return_value=2)
        self.created_draft = None
        self.destinations = DestinationRegistry()
        self.poi = _PoiHandler()
        self.weather = _WeatherHandler()
        self.travel = _Travel()

        async def create(context, profile, input_dto):
            self.created_draft = _itinerary(context, version=1)
            return self.created_draft

        async def adjust(context, request):
            return _itinerary(context, version=3)

        async def narrate(context, question, poi_id, language, mode):
            destination = context.destination_id
            citation = CitationResponse(
                chunk_id=f"{destination}:chunk:1",
                doc_id=f"{destination}:doc:history",
                section=f"{destination} history",
                source_url="https://example.com/public-guide",
                quote=f"Reviewed public fact about {destination}.",
            )
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=destination,
                language=language,
                status="completed",
                answer=f"Grounded answer for {destination}.",
                citations=(citation,),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
            )

        self.create.side_effect = create
        self.adjust.side_effect = adjust
        self.narrate.side_effect = narrate

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    def _runtime(self, model: _ScriptedToolModel) -> AgentRuntime:
        context = AuthenticatedRunContext(
            user_id="synthetic-user", trip_id=None, destination_id=None, actor="chatbot"
        )
        return AgentRuntime(
            context=context,
            model=model,
            trace=TraceRecorder(context, self._sink),
            model_provider="fake",
            model_name="scripted-tool-model",
        )

    def _capabilities(self, runtime: AgentRuntime, *, session: AsyncSession | None = None):
        return build_chatbot_capabilities(
            runtime,
            destinations=self.destinations,
            poi=self.poi,
            weather=self.weather,
            travel=self.travel,
            session=session,
            create_itinerary_runner=self.create,
            adjust_itinerary_runner=self.adjust,
            location_knowledge_runner=self.narrate,
            version_resolver=self.resolve_version,
        )

    def _events_of(self, event_type: str) -> list[TraceEvent]:
        return [event for event in self.events if event.event_type == event_type]

    @staticmethod
    def _tool_messages(messages: list[object]) -> list[object]:
        return [message for message in messages if isinstance(message, ToolMessage)]

    @staticmethod
    def _citation_doc_ids(result) -> set[str]:
        doc_ids = set()
        for citation in result.citations:
            doc_ids.add(citation.get("doc_id") if isinstance(citation, dict) else citation.doc_id)
        return doc_ids

    def test_contract_publishes_the_bounded_loop_and_dynamic_prompt(self) -> None:
        contract = import_module("src.agentic.workflows.assistant_chat.contract")
        self.assertEqual(contract.MAX_TOOL_ROUNDS, 4)
        self.assertEqual(set(contract.WRITE_TOOLS), {"create_itinerary", "adjust_itinerary"})
        self.assertTrue(hasattr(contract, "AssistantChatResult"))
        prompt = contract.build_assistant_chat_system_prompt(
            "Skill catalog: itinerary-planning", self.destinations
        )
        self.assertIn("Skill catalog: itinerary-planning", prompt)
        self.assertIn("da-lat", prompt)
        self.assertIn("nha-trang", prompt)

    async def test_natural_chat_answers_in_one_round_without_tools_or_citations(self) -> None:
        model = _ScriptedToolModel([AIMessage(content="Hello, happy to help with your trip.")])
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Hi there")])

        self.assertEqual(result.answer, "Hello, happy to help with your trip.")
        self.assertEqual(tuple(result.citations), ())
        self.assertEqual(tuple(result.created_trip_ids), ())
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(
            set(model.bound_tools[0]),
            {
                "create_itinerary",
                "adjust_itinerary",
                "query_location_knowledge",
                "search_poi",
                "get_poi",
                "get_opening_hours",
                "get_weather_forecast",
                "get_travel_time",
                "get_current_datetime",
            },
        )
        self.assertEqual(
            [(event.node, event.event_type) for event in self.events],
            [("assistant_chat_respond", "model_call")],
        )

    async def test_multi_destination_questions_collect_grounded_citations_per_turn(self) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call(
                    "query_location_knowledge",
                    {
                        "destination_id": "da-lat",
                        "question": "What is documented about the station?",
                        "language": "en",
                    },
                    "call-da-lat",
                ),
                AIMessage(content="Da Lat answer."),
                _tool_call(
                    "query_location_knowledge",
                    {
                        "destination_id": "nha-trang",
                        "question": "What is documented about the beach?",
                        "language": "en",
                    },
                    "call-nha-trang",
                ),
                AIMessage(content="Nha Trang answer."),
            ]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))

        da_lat = await graph.run([HumanMessage(content="Tell me about Da Lat.")])
        nha_trang = await graph.run([HumanMessage(content="And Nha Trang?")])

        self.assertEqual(self._citation_doc_ids(da_lat), {"da-lat:doc:history"})
        self.assertEqual(self._citation_doc_ids(nha_trang), {"nha-trang:doc:history"})
        scoped_destinations = [call.args[0].destination_id for call in self.narrate.await_args_list]
        self.assertEqual(scoped_destinations, ["da-lat", "nha-trang"])
        self.assertEqual(
            [
                event.destination_id
                for event in self._events_of("skill_call")
                if event.payload.skill_name == "location-qa"
            ],
            ["da-lat", "nha-trang"],
        )

    async def test_create_itinerary_returns_the_created_trip_id_for_the_assistant_turn(
        self,
    ) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call(
                    "create_itinerary",
                    CREATE_ARGS | {"destination_id": "nha-trang"},
                    "call-create",
                ),
                AIMessage(content="Your draft is ready."),
            ]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Plan a Nha Trang trip.")])

        self.create.assert_awaited_once()
        context = self.create.await_args.args[0]
        self.assertEqual((context.destination_id, context.actor), ("nha-trang", "chatbot"))
        self.assertEqual(tuple(result.created_trip_ids), (self.created_draft.trip_id,))
        self.assertEqual(result.answer, "Your draft is ready.")
        self.assertEqual(
            [event.destination_id for event in self._events_of("tool_call")],
            ["nha-trang"],
        )

    async def test_tool_loop_is_bounded_and_synthesizes_a_final_tool_free_answer(self) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call(
                    "get_poi",
                    {"destination_id": "da-lat", "poi_id": "da-lat:poi:002"},
                    f"call-read-{index}",
                )
                for index in range(4)
            ]
            + [AIMessage(content="I used the available lookup results.")]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Keep looking until you find it.")])

        self.assertEqual(result.answer, "I used the available lookup results.")
        self.assertEqual(len(model.calls), 5)
        self.assertEqual(len(self._events_of("tool_call")), 4)

    async def test_clock_tool_returns_timezone_aware_time_without_destination(self) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call("get_current_datetime", {}, "call-clock"),
                AIMessage(content="The current time is available from the app clock."),
            ]
        )
        runtime = self._runtime(model)
        capabilities = self._capabilities(runtime)
        graph = AssistantChatGraph(runtime, capabilities)
        result = await graph.run([HumanMessage(content="What time is it now?")])

        self.assertEqual(result.answer, "The current time is available from the app clock.")
        tool_message = self._tool_messages(model.calls[-1][1])[-1]
        self.assertIn('"timezone":"Asia/Ho_Chi_Minh"', str(tool_message.content))
        self.assertIn('"current_datetime":"', str(tool_message.content))
        clock_events = [
            event
            for event in self._events_of("tool_call")
            if event.payload.tool_name == "get_current_datetime"
        ]
        self.assertEqual(len(clock_events), 1)
        self.assertEqual(clock_events[0].payload.permission, "read")
        self.assertIsNone(clock_events[0].destination_id)

    async def test_second_write_tool_is_rejected_before_execution(self) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call(
                    "create_itinerary",
                    CREATE_ARGS | {"destination_id": "da-lat"},
                    "call-create",
                ),
                _tool_call(
                    "adjust_itinerary",
                    {"trip_id": str(uuid4()), **{"target_days": [2]}},
                    "call-adjust",
                ),
                AIMessage(content="I created one draft and stopped."),
            ]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Create then change it in one turn.")])

        self.create.assert_awaited_once()
        self.adjust.assert_not_awaited()
        self.assertEqual(result.answer, "I created one draft and stopped.")
        guardrails = self._events_of("guardrail")
        self.assertTrue(guardrails)
        self.assertEqual(guardrails[0].payload.decision, "denied")
        tool_messages = self._tool_messages(model.calls[-1][1])
        self.assertTrue(tool_messages)
        self.assertTrue(getattr(tool_messages[-1], "content", ""))

    async def test_unknown_tool_is_rejected_with_a_sanitized_tool_message(self) -> None:
        model = _ScriptedToolModel(
            [
                _tool_call("memory_write", {"value": PRIVATE_PROMPT}, "call-unknown"),
                AIMessage(content="I cannot change memory from this chat."),
            ]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Remember this privately.")])

        self.assertEqual(result.answer, "I cannot change memory from this chat.")
        self.assertEqual(self._events_of("tool_call"), [])
        guardrails = self._events_of("guardrail")
        self.assertTrue(guardrails)
        self.assertEqual(guardrails[0].payload.decision, "denied")
        tool_messages = self._tool_messages(model.calls[-1][1])
        self.assertTrue(tool_messages)
        self.assertNotIn(PRIVATE_PROMPT, str(tool_messages[-1].content))

    async def test_tool_error_becomes_a_sanitized_tool_message_and_truthful_answer(self) -> None:
        self.create.side_effect = ToolError("unavailable", "create_itinerary")
        model = _ScriptedToolModel(
            [
                _tool_call(
                    "create_itinerary",
                    CREATE_ARGS | {"destination_id": "da-lat", "feedback": [PRIVATE_PROMPT]},
                    "call-create",
                ),
                AIMessage(content="The planner is temporarily unavailable."),
            ]
        )
        runtime = self._runtime(model)
        graph = AssistantChatGraph(runtime, self._capabilities(runtime))
        result = await graph.run([HumanMessage(content="Plan my trip.")])

        self.assertEqual(result.answer, "The planner is temporarily unavailable.")
        tool_events = self._events_of("tool_call")
        self.assertEqual([event.payload.status for event in tool_events], ["error"])
        tool_messages = self._tool_messages(model.calls[-1][1])
        self.assertTrue(tool_messages)
        content = str(tool_messages[-1].content)
        self.assertIn("unavailable", content)
        self.assertNotIn(PRIVATE_PROMPT, content)
        self.assertNotIn(PRIVATE_PROMPT, "".join(event.model_dump_json() for event in self.events))
