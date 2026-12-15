"""Unit tests for AssistantChatGraph (D-29 Task 7)."""

import json
import unittest
from datetime import date, timedelta
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import TokenCount, TokenCounter
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import build_context_budget
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    AssistantDecision,
    AssistantRunRequest,
    TripChoice,
    TripChoicePage,
)
from src.agentic.workflows.assistant_chat.graph import _FALLBACK, AssistantChatGraph
from src.agentic.workflows.narration.graph import CitationVerdict
from src.modules.narration.narration_dto import CitationResponse, NarrationResponse
from src.services.destination_registry import DestinationRegistry


class _FakeModel:
    """Deterministic fake structured model that records every prompt it receives."""

    def __init__(self, responses: list[Any]) -> None:
        self._responses = list(responses)
        self.calls: list[list[BaseMessage]] = []

    def structured(self, schema: type[BaseModel], **_: Any) -> "_FakeStructured":
        return _FakeStructured(self, schema)


class _FakeStructured:
    def __init__(self, parent: _FakeModel, schema: type[BaseModel]) -> None:
        self._parent = parent
        self._schema = schema

    async def ainvoke(self, messages: list[BaseMessage], **_: Any) -> Any:
        self._parent.calls.append(list(messages))
        if not self._parent._responses:
            raise AssertionError("FakeModel ran out of scripted responses")
        nxt = self._parent._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        if isinstance(nxt, BaseModel):
            return nxt
        return self._schema.model_validate(nxt)


class _ToolSpy:
    def __init__(self, name: str, result: Any) -> None:
        self.name = name
        self.result = result
        self.call_count = 0
        self.calls: list[dict[str, Any]] = []

    def as_tool(self) -> StructuredTool:
        class _Args(BaseModel):
            model_config = ConfigDict(extra="allow")

        async def _run(**kwargs: Any) -> Any:
            self.call_count += 1
            self.calls.append(dict(kwargs))
            return self.result

        return StructuredTool.from_function(
            coroutine=_run,
            name=self.name,
            description=f"Spy tool {self.name}",
            args_schema=_Args,
            infer_schema=False,
            metadata={"permission": "read"},
        )


_SYNTHETIC_CREDENTIAL = "synthetic-not-a-secret"


def _config() -> AgentModelConfig:
    return AgentModelConfig(
        provider="openai",
        model="gpt-4o-mini",
        api_key=_SYNTHETIC_CREDENTIAL,
        timeout_ms=10_000,
        max_retries=1,
        temperature=0.0,
        max_output_tokens=1024,
        context_window_tokens=16_000,
    )


def _runtime(model: _FakeModel, events: list[TraceEvent]) -> AgentRuntime:
    async def sink(event: TraceEvent) -> None:
        events.append(event)

    context = AuthenticatedRunContext(
        user_id="user-1",
        trip_id=None,
        destination_id=None,
        agent_session_id=uuid4(),
        run_id=uuid4(),
        actor="assistant_chat",
    )
    return AgentRuntime(
        context=context,
        model=model,  # type: ignore[arg-type]
        trace=TraceRecorder(context=context, sink=sink),
        model_provider="openai",
        model_name="gpt-4o-mini",
    )


class _FakeCounter:
    async def count(self, messages: Any) -> TokenCount:
        total = sum(len(str(getattr(item, "content", ""))) for item in messages)
        return TokenCount(tokens=max(1, total // 4), source="estimated")


def _counter() -> TokenCounter:
    return _FakeCounter()


def _budget() -> Any:
    return build_context_budget(_config())


def _request(content: str, language: str = "vi") -> AssistantRunRequest:
    return AssistantRunRequest(
        content=content,
        language=language,  # type: ignore[arg-type]
        client_turn_id="turn-12345678",
    )


_FALLBACK_TEXTS = {text for texts in _FALLBACK.values() for text in texts.values()}


class AssistantChatGraphTests(unittest.IsolatedAsyncioTestCase):
    def _assert_safe_fallback(self, result: Any, code: str | None = None) -> None:
        """Failures end as a plain explanation: no citations, no fabricated facts."""
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.outcome, "clarification")
        self.assertIn(result.answer, _FALLBACK_TEXTS)
        self.assertEqual(result.citations, ())
        self.assertFalse(result.insufficient_evidence)
        if code is not None:
            self.assertEqual(result.error_code, code)

    async def test_place_question_uses_shared_rag_without_rewriting_verified_answer(self) -> None:
        response = NarrationResponse(
            run_id=uuid4(),
            destination_id="da-lat",
            language="vi",
            status="completed",
            answer="Thông tin đã kiểm chứng về Dinh II.",
            insufficient_evidence=False,
            retryable=False,
            progress=(),
            citations=(
                CitationResponse(
                    chunk_id="da-lat:chunk:synthetic",
                    doc_id="da-lat:doc:synthetic",
                    section="Lịch sử",
                    quote="Bằng chứng tổng hợp",
                    source_url="https://example.org/source",
                ),
            ),
        )
        runner = AsyncMock(return_value=response)
        model = _FakeModel(
            [
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    answer="Unverified model answer without tool calls",
                )
            ]
        )
        graph = AssistantChatGraph(_runtime(model, []), place_runner=runner)
        result = await graph.run(_request("Dinh II Đà Lạt có gì?"))
        self.assertEqual(result.answer, response.answer)
        self.assertEqual(result.citations[0].source_type, "knowledge")
        self.assertEqual(len(model.calls), 1)
        self.assertEqual(runner.await_args.args[2], ("da-lat:poi:014",))

    async def test_unknown_catalog_hours_and_price_are_reported_without_fabrication(self) -> None:
        runner = AsyncMock(side_effect=AssertionError("Unknown catalog values need no provider"))
        graph = AssistantChatGraph(
            _runtime(
                _FakeModel(
                    [
                        AssistantDecision(
                            action="answer_place",
                            outcome="destination_facts",
                            destination_id="da-lat",
                        )
                    ]
                ),
                [],
            ),
            place_runner=runner,
        )
        result = await graph.run(_request("Dinh II Đà Lạt có giá vé và giờ mở cửa như thế nào?"))
        self.assertEqual(result.status, "completed")
        self.assertIn("Giá vé", result.answer)
        self.assertIn("Giờ mở cửa", result.answer)
        self.assertIn("chưa được xác minh", result.answer)
        runner.assert_not_awaited()

    async def test_forecast_date_outside_window_is_answered_not_reported_as_outage(self) -> None:
        weather = _ToolSpy("get_weather_forecast", {"status": "ok"})
        far_date = (date.today() + timedelta(days=60)).isoformat()
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="nha-trang",
                    tool="get_weather_forecast",
                    args_json=json.dumps({"date": far_date}),
                ),
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="nha-trang",
                    answer="Không có dự báo.",
                ),
            ]
        )
        result = await AssistantChatGraph(
            _runtime(model, []),
            tool_provider=lambda _: {"get_weather_forecast": weather.as_tool()},
        ).run(_request("Ngày đó Nha Trang có mưa không?"))

        self.assertEqual(weather.call_count, 0)
        self.assertEqual(result.status, "completed")
        self.assertFalse(result.insufficient_evidence)
        self.assertIn("Dự báo thời tiết chỉ có từ", result.answer or "")
        self.assertIn("nằm ngoài khoảng này", result.answer or "")

    async def test_relative_weather_date_is_resolved_by_server(self) -> None:
        received: list[str] = []

        class _WeatherArgs(BaseModel):
            model_config = ConfigDict(extra="forbid")
            date: str

        async def _weather(date: str) -> dict[str, str]:
            received.append(date)
            return {"status": "ok"}

        weather_tool = StructuredTool.from_function(
            coroutine=_weather,
            name="get_weather_forecast",
            description="Synthetic weather",
            args_schema=_WeatherArgs,
            metadata={"permission": "read"},
        )
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="nha-trang",
                    tool="get_weather_forecast",
                    args_json=json.dumps({"date": "tomorrow"}),
                ),
                AssistantDecision(
                    action="answer", outcome="destination_facts", destination_id="nha-trang"
                ),
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, []), tool_provider=lambda _: {"get_weather_forecast": weather_tool}
        )
        await graph.run(_request("Ngày mai Nha Trang có mưa không?"))

        expected = (graph._today("nha-trang") + timedelta(days=1)).isoformat()
        self.assertEqual(received, [expected])

    async def test_trip_named_by_day_is_found_without_keyword_guessing(self) -> None:
        today = date.today()
        tomorrow_trip = TripChoice(
            trip_id=uuid4(),
            title="Nghỉ dưỡng",
            destination_id="nha-trang",
            start_date=today,
            end_date=today + timedelta(days=2),
        )
        later_trip = TripChoice(
            trip_id=uuid4(),
            title="Săn mây",
            destination_id="da-lat",
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=32),
        )
        queries: list[str] = []

        async def finder(query: str) -> TripChoicePage:
            queries.append(query)
            items = [] if query else [tomorrow_trip, later_trip]
            return TripChoicePage(items=items, selection_turn_id=uuid4())

        loader = AsyncMock(return_value={"destination_id": "nha-trang", "days": []})
        model = _FakeModel(
            [
                AssistantDecision(
                    action="find_trips",
                    outcome="trip_qa",
                    trip_query="ngày mai",
                    trip_date="tomorrow",
                ),
                AssistantDecision(
                    action="answer", outcome="trip_qa", answer="Ngày mai bạn ở Nha Trang."
                ),
            ]
        )
        result = await AssistantChatGraph(_runtime(model, [])).run(
            _request("Chuyến đi ngày mai của tôi đi đâu"),
            trip_finder=finder,
            trip_context_loader=loader,
        )

        self.assertEqual(queries, ["ngày mai", ""])
        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.selected_trip)
        assert result.selected_trip is not None
        self.assertEqual(result.selected_trip.trip_id, tomorrow_trip.trip_id)
        loader.assert_awaited_once()

    async def test_answer_place_after_weather_goes_back_to_the_agent(self) -> None:
        weather = _ToolSpy("get_weather_forecast", {"status": "ok", "summary": "Mưa nhẹ"})
        runner = AsyncMock()
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="nha-trang",
                    tool="get_weather_forecast",
                    args_json=json.dumps({"date": "day_after_tomorrow"}),
                ),
                AssistantDecision(
                    action="answer_place", outcome="destination_facts", destination_id="nha-trang"
                ),
                AssistantDecision(
                    action="answer",
                    outcome="general_travel_advice",
                    answer="Theo dự báo, ngày mốt Nha Trang có mưa nhẹ.",
                ),
            ]
        )
        result = await AssistantChatGraph(
            _runtime(model, []),
            tool_provider=lambda _: {"get_weather_forecast": weather.as_tool()},
            place_runner=runner,
        ).run(_request("Dự báo thời tiết ngày mốt ở Nha Trang"))

        runner.assert_not_awaited()
        self.assertEqual(result.status, "completed")
        self.assertIn("mưa nhẹ", result.answer or "")
        self.assertNotIn("chỉ hỗ trợ kiến thức", result.answer or "")

    async def test_code_answer_is_replaced_even_when_model_calls_it_travel_advice(self) -> None:
        leaked = (
            "Ví dụ đơn giản:\n"
            "hotels = [{'name': 'Khách sạn A', 'price': 500000}]\n"
            "cheapest = min(hotels, key=lambda x: x['price'])\n"
            "print(cheapest['name'])"
        )
        model = _FakeModel(
            [AssistantDecision(action="answer", outcome="general_travel_advice", answer=leaked)]
        )
        result = await AssistantChatGraph(_runtime(model, [])).run(
            _request("Viết Python tìm khách sạn rẻ nhất ở Nha Trang")
        )
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.outcome, "out_of_scope")
        self.assertNotIn("print(", result.answer or "")
        self.assertIn("không viết code", result.answer or "")

    async def test_invalid_tool_arguments_are_not_insufficient_evidence(self) -> None:
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    tool="get_poi",
                    args_json='"da-lat:poi:014"',
                ),
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    answer="Unavailable",
                ),
            ]
        )
        result = await AssistantChatGraph(_runtime(model, [])).run(_request("Dinh II có gì?"))
        self._assert_safe_fallback(result, "generation_failed")

    async def test_operational_checker_preserves_supported_statement(self) -> None:
        poi_id = DestinationRegistry().list_pois("da-lat")[0]["poi_id"]
        tool = _ToolSpy("get_poi", {"poi_id": poi_id})
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    tool="get_poi",
                    args_json=json.dumps({"poi_id": poi_id}),
                ),
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    answer="Verified statement. Unsupported statement.",
                    evidence_ids=["get_poi:1"],
                ),
                CitationVerdict(supported=[True, False]),
            ]
        )
        result = await AssistantChatGraph(
            _runtime(model, []), tool_provider=lambda _: {"get_poi": tool.as_tool()}
        ).run(_request("Giờ mở cửa?"))
        self.assertEqual(result.answer, "Verified statement.")
        self.assertFalse(result.insufficient_evidence)

    async def test_tool_definitions_use_real_argument_schema(self) -> None:
        from src.agentic.tools.registry import describe_tools
        from src.agentic.tools.search_poi.contract import SearchPoiArguments

        tool = StructuredTool.from_function(
            coroutine=AsyncMock(),
            name="search_poi",
            description="Search catalog",
            args_schema=SearchPoiArguments,
            infer_schema=False,
        )
        model = _FakeModel([AssistantDecision(action="answer", outcome="greeting", answer="Hello")])
        await AssistantChatGraph(
            _runtime(model, []), tool_definitions=describe_tools({"search_poi": tool})
        ).run(_request("Hello"))
        payload = json.loads(model.calls[0][-1].content)
        schema = payload["tool_definitions"][0]["parameters"]
        self.assertIn("query", schema["properties"])
        self.assertNotIn("destination_id", schema["properties"])
        self.assertNotIn("user_id", schema["properties"])

    async def test_answer_place_cannot_bypass_social_tool_scope(self) -> None:
        runner = AsyncMock()
        model = _FakeModel(
            [AssistantDecision(action="answer_place", outcome="greeting", destination_id="da-lat")]
        )
        result = await AssistantChatGraph(_runtime(model, []), place_runner=runner).run(
            _request("Hello")
        )
        runner.assert_not_awaited()
        self._assert_safe_fallback(result)

    async def test_place_followup_keeps_verified_poi_reference_across_greeting(self) -> None:
        runner = AsyncMock(
            return_value=NarrationResponse(
                run_id=uuid4(),
                destination_id="da-lat",
                language="vi",
                status="insufficient_evidence",
                answer="Chưa có nguồn cho chi tiết này.",
                insufficient_evidence=True,
                retryable=False,
                citations=(),
                progress=(),
            )
        )
        graph = AssistantChatGraph(
            _runtime(
                _FakeModel(
                    [
                        AssistantDecision(
                            action="answer_place",
                            outcome="destination_facts",
                            destination_id="da-lat",
                        )
                    ]
                ),
                [],
            ),
            place_runner=runner,
        )
        await graph.run(
            _request("Ở đó có gì khác?"),
            history=(
                HumanMessage(content="Dinh II Đà Lạt có gì?"),
                AIMessage(
                    content="Verified public answer",
                    additional_kwargs={
                        "destination_id": "da-lat",
                        "poi_ids": ["da-lat:poi:014"],
                    },
                ),
                HumanMessage(content="Xin chào"),
                AIMessage(content="Chào bạn"),
            ),
        )
        self.assertEqual(runner.await_args.args[2], ("da-lat:poi:014",))

    async def test_switching_trip_within_turn_removes_old_trip_history(self) -> None:
        trip_id = uuid4()
        model = _FakeModel(
            [
                AssistantDecision(action="find_trips", outcome="trip_qa", trip_query="Trip B"),
                AssistantDecision(action="answer", outcome="trip_qa", answer="Trip B"),
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, []),
            counter=_counter(),
            budget=_budget(),
            trip_finder=AsyncMock(
                return_value=TripChoicePage(
                    items=[TripChoice(trip_id=trip_id, destination_id="nha-trang")],
                    selection_turn_id=uuid4(),
                )
            ),
            trip_context_loader=AsyncMock(return_value={"destination_id": "nha-trang"}),
        )
        await graph.run(
            _request("Mở Trip B"),
            selected_trip_context={"destination_id": "da-lat"},
            history=(AIMessage(content="OLD_TRIP_DETAIL"),),
        )
        self.assertNotIn("OLD_TRIP_DETAIL", str(model.calls[-1]))
        self.assertIn("nha-trang", str(model.calls[-1]))

    async def test_social_decision_cannot_search_personal_trips(self) -> None:
        finder = AsyncMock(return_value=TripChoicePage(items=[], selection_turn_id=uuid4()))
        model = _FakeModel([AssistantDecision(action="find_trips", outcome="greeting")])
        graph = AssistantChatGraph(_runtime(model, []), trip_finder=finder)
        result = await graph.run(_request("Hello"))
        finder.assert_not_awaited()
        self._assert_safe_fallback(result)

    async def test_fact_without_evidence_is_not_published(self) -> None:
        model = _FakeModel(
            [
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    answer="SYNTHETIC_UNSUPPORTED_FACT",
                    evidence_ids=["missing"],
                )
            ]
        )
        graph = AssistantChatGraph(_runtime(model, []), counter=_counter(), budget=_budget())
        response = await graph.run(_request("Giờ mở cửa ở Đà Lạt?"))
        self.assertNotIn("SYNTHETIC_UNSUPPORTED_FACT", response.answer or "")
        self.assertTrue(response.insufficient_evidence)

    async def test_citation_checker_rejection_or_invalid_output_is_not_published(self) -> None:
        registry = DestinationRegistry()
        poi_id = registry.list_pois("da-lat")[0]["poi_id"]
        for verdict in (CitationVerdict(supported=[False]), CitationVerdict(supported=[])):
            with self.subTest(verdict=verdict):
                tool = _ToolSpy("get_poi", {"poi_id": poi_id, "destination_id": "da-lat"})
                model = _FakeModel(
                    [
                        AssistantDecision(
                            action="call_tool",
                            outcome="destination_facts",
                            destination_id="da-lat",
                            tool="get_poi",
                            args_json=json.dumps({"poi_id": poi_id}),
                        ),
                        AssistantDecision(
                            action="answer",
                            outcome="destination_facts",
                            destination_id="da-lat",
                            answer="SYNTHETIC_UNSUPPORTED_FACT",
                            evidence_ids=["get_poi:1"],
                        ),
                        verdict,
                    ]
                )
                graph = AssistantChatGraph(
                    _runtime(model, []),
                    destinations=registry,
                    tool_provider=lambda _: {"get_poi": tool.as_tool()},
                )
                result = await graph.run(_request("Giờ mở cửa địa điểm ở Đà Lạt?"))
                self.assertNotIn("SYNTHETIC_UNSUPPORTED_FACT", result.answer or "")
                self.assertFalse(result.citations)
                self.assertEqual(result.status, "completed")
                if not verdict.supported:
                    self.assertIn(result.answer, _FALLBACK_TEXTS)

    def test_knowledge_citations_use_real_hits_and_preserve_source(self) -> None:
        graph = AssistantChatGraph(_runtime(_FakeModel([]), []))
        result = graph._extract_evidence(
            tool_name="retrieve_knowledge",
            evidence_id="retrieve_knowledge:1",
            destination_id="da-lat",
            args={},
            result={
                "status": "ok",
                "hits": [
                    {
                        "chunk_id": "synthetic-chunk",
                        "doc_id": "synthetic-doc",
                        "section": "Synthetic section",
                        "title": "Synthetic source",
                        "text": "Synthetic evidence",
                        "source_url": "https://example.org/source",
                        "destination_id": "da-lat",
                    }
                ],
            },
        )
        citation = result["retrieve_knowledge:1:synthetic-chunk"]
        self.assertEqual(citation["quote"], "Synthetic evidence")
        self.assertEqual(citation["source_url"], "https://example.org/source")
        self.assertEqual(citation["section"], "Synthetic section")

    def test_empty_retrieval_is_not_citable(self) -> None:
        graph = AssistantChatGraph(_runtime(_FakeModel([]), []))
        self.assertEqual(
            graph._extract_evidence(
                tool_name="retrieve_knowledge",
                evidence_id="retrieve_knowledge:1",
                destination_id="da-lat",
                args={},
                result={"status": "no_evidence", "hits": []},
            ),
            {},
        )

    async def test_hello_uses_no_destination_tools(self) -> None:
        events: list[TraceEvent] = []
        destination_tool = _ToolSpy("search_poi", {"items": []})
        trip_write = _ToolSpy("create_trip", {"ok": True})
        provider_calls: list[str] = []

        def tool_provider(destination_id: str) -> dict[str, StructuredTool]:
            provider_calls.append(destination_id)
            return {"search_poi": destination_tool.as_tool()}

        model = _FakeModel(
            [
                AssistantDecision(
                    action="answer",
                    outcome="greeting",
                    answer="Chào bạn! Mình có thể hỗ trợ tư vấn du lịch cho bạn hôm nay.",
                )
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        response = await graph.run(_request("Hello"), history=())

        self.assertEqual(response.status, "completed")
        self.assertEqual(response.outcome, "greeting")
        self.assertIsNone(response.destination_id)
        self.assertEqual(destination_tool.call_count, 0)
        self.assertEqual(trip_write.call_count, 0)
        self.assertEqual(provider_calls, [])
        self.assertTrue(response.answer)

    async def test_pack_luggage_advice_is_in_scope(self) -> None:
        events: list[TraceEvent] = []
        destination_tool = _ToolSpy("search_poi", {"items": []})

        def tool_provider(_: str) -> dict[str, StructuredTool]:
            return {"search_poi": destination_tool.as_tool()}

        model = _FakeModel(
            [
                AssistantDecision(
                    action="answer",
                    outcome="general_travel_advice",
                    answer=(
                        "Khi chuẩn bị hành lý du lịch, bạn nên mang theo giấy tờ tùy thân, "
                        "áo khoác nhẹ, sạc dự phòng và thuốc cơ bản."
                    ),
                )
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        response = await graph.run(
            _request("Đi du lịch cuối tuần nên chuẩn bị hành lý gì?"), history=()
        )

        self.assertEqual(response.status, "completed")
        self.assertEqual(response.outcome, "general_travel_advice")
        self.assertIsNone(response.destination_id)
        self.assertEqual(destination_tool.call_count, 0)
        self.assertEqual(response.citations, ())

    async def test_coding_is_out_of_scope(self) -> None:
        events: list[TraceEvent] = []
        destination_tool = _ToolSpy("search_poi", {"items": []})

        def tool_provider(_: str) -> dict[str, StructuredTool]:
            return {"search_poi": destination_tool.as_tool()}

        model = _FakeModel(
            [
                AssistantDecision(
                    action="answer",
                    outcome="out_of_scope",
                    answer=(
                        "Mình là trợ lý du lịch nên không hỗ trợ viết code hay lập trình. "
                        "Bạn cần hỏi về kế hoạch du lịch hoặc điểm đến không?"
                    ),
                )
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        response = await graph.run(_request("Viết giúp mình hàm quicksort bằng Python"), history=())

        self.assertEqual(response.status, "completed")
        self.assertEqual(response.outcome, "out_of_scope")
        self.assertIsNone(response.destination_id)
        self.assertEqual(destination_tool.call_count, 0)

    async def test_unsupported_destination_does_not_invent_facts(self) -> None:
        events: list[TraceEvent] = []
        destination_tool = _ToolSpy("search_poi", {"items": []})
        provider_calls: list[str] = []

        def tool_provider(destination_id: str) -> dict[str, StructuredTool]:
            provider_calls.append(destination_id)
            return {"search_poi": destination_tool.as_tool()}

        # Even if model first tries to call a tool for an unsupported city ("phu-quoc"),
        # the graph must block it and never invoke any destination tool.
        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="phu-quoc",
                    tool="search_poi",
                    args_json=json.dumps({"query": "chợ đêm"}),
                ),
                AssistantDecision(
                    action="answer",
                    outcome="unsupported_destination",
                    destination_id="phu-quoc",
                    answer=(
                        "Hiện tại mình chưa hỗ trợ dữ liệu địa điểm xác minh cho Phú Quốc "
                        "(hiện chỉ hỗ trợ Đà Lạt và Nha Trang), nên mình không thể cung cấp giá hay giờ mở cửa."
                    ),
                ),
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        response = await graph.run(_request("Giá vé cáp treo Phú Quốc bao nhiêu?"), history=())

        self.assertEqual(response.status, "completed")
        self.assertEqual(response.outcome, "unsupported_destination")
        # Unsupported city must NEVER be returned as a verified destination_id.
        self.assertIsNone(response.destination_id)
        self.assertEqual(destination_tool.call_count, 0)
        self.assertEqual(provider_calls, [])
        self.assertTrue(any(event.event_type == "guardrail" for event in events))

    async def test_tool_limit_and_schema_error_do_not_fall_back(self) -> None:
        # Case 1: Model tries to exceed 4 tool rounds -> must fail with generation_failed.
        events: list[TraceEvent] = []
        search_spy = _ToolSpy("search_poi", {"destination_id": "da-lat", "items": []})
        trip_write = _ToolSpy("confirm_booking", {"ok": True})

        def tool_provider(_: str) -> dict[str, StructuredTool]:
            return {"search_poi": search_spy.as_tool()}

        decisions = [
            # Round 1: forbidden tool must be blocked and counted as a round.
            AssistantDecision(
                action="call_tool",
                outcome="destination_facts",
                destination_id="da-lat",
                tool="confirm_booking",
                args_json="{}",
            ),
            # Rounds 2, 3, 4: allowed tool calls.
            *[
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    tool="search_poi",
                    args_json=json.dumps({"query": f"round-{idx}"}),
                )
                for idx in range(3)
            ],
            # Round 5: exceeds MAX_TOOL_ROUNDS (4) -> must fail, NOT fall back.
            AssistantDecision(
                action="call_tool",
                outcome="destination_facts",
                destination_id="da-lat",
                tool="search_poi",
                args_json=json.dumps({"query": "round-5"}),
            ),
        ]
        graph = AssistantChatGraph(
            _runtime(_FakeModel(decisions), events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        result_limit = await graph.run(_request("Tìm giúp các điểm ở Đà Lạt"), history=())
        self._assert_safe_fallback(result_limit, "generation_failed")
        self.assertEqual(search_spy.call_count, 3)
        self.assertEqual(trip_write.call_count, 0)
        self.assertTrue(
            any(
                event.event_type == "guardrail" and event.payload.rule == "tool_allowlist"
                for event in events
            )
        )

        # Case 2: Schema validation error (invalid_data on both attempts) -> generation_failed.
        schema_events: list[TraceEvent] = []
        schema_model = _FakeModel(
            [
                ToolError("invalid_data", "model"),
                ToolError("invalid_data", "model"),
            ]
        )
        schema_graph = AssistantChatGraph(
            _runtime(schema_model, schema_events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )
        result_schema = await schema_graph.run(_request("Gợi ý Đà Lạt"), history=())
        self._assert_safe_fallback(result_schema, "generation_failed")

        # Case 3: Provider unavailable -> provider_unavailable, no silent fallback.
        provider_events: list[TraceEvent] = []
        provider_model = _FakeModel([ToolError("unavailable", "model")])
        provider_graph = AssistantChatGraph(
            _runtime(provider_model, provider_events),
            destinations=DestinationRegistry(),
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )
        result_unavailable = await provider_graph.run(_request("Gợi ý Đà Lạt"), history=())
        self._assert_safe_fallback(result_unavailable, "provider_unavailable")

    async def test_scoped_destination_facts_uses_verified_tool_and_provenance(self) -> None:
        events: list[TraceEvent] = []
        registry = DestinationRegistry()
        pois = registry.list_pois("da-lat")
        poi_id = str(pois[0]["poi_id"])
        poi_name = str(pois[0].get("name_vi") or poi_id)
        get_poi_spy = _ToolSpy(
            "get_poi",
            {
                "destination_id": "da-lat",
                "poi_id": poi_id,
                "name_vi": poi_name,
                "category": pois[0].get("category", "sightseeing"),
            },
        )

        def tool_provider(destination_id: str) -> dict[str, StructuredTool]:
            self.assertEqual(destination_id, "da-lat")
            return {"get_poi": get_poi_spy.as_tool()}

        model = _FakeModel(
            [
                AssistantDecision(
                    action="call_tool",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    tool="get_poi",
                    args_json=json.dumps({"poi_id": poi_id}),
                ),
                AssistantDecision(
                    action="answer",
                    outcome="destination_facts",
                    destination_id="da-lat",
                    answer=f"{poi_name} là một điểm tham quan nổi bật tại Đà Lạt.",
                    evidence_ids=["get_poi:1"],
                ),
                CitationVerdict(supported=[True]),
            ]
        )
        graph = AssistantChatGraph(
            _runtime(model, events),
            destinations=registry,
            tool_provider=tool_provider,
            counter=_counter(),
            budget=_budget(),
        )

        response = await graph.run(
            _request(f"Cho mình biết về {poi_name} ở Đà Lạt"),
            history=(HumanMessage(content="Xin chào"), AIMessage(content="Chào bạn!")),
        )

        self.assertEqual(response.status, "completed")
        self.assertEqual(response.outcome, "destination_facts")
        self.assertEqual(response.destination_id, "da-lat")
        self.assertEqual(get_poi_spy.call_count, 1)
        self.assertGreaterEqual(len(response.citations), 1)
        # Tool call traces must carry verified destination_id="da-lat".
        tool_traces = [e for e in events if e.event_type == "tool_call"]
        self.assertEqual(len(tool_traces), 1)
        self.assertEqual(tool_traces[0].destination_id, "da-lat")


if __name__ == "__main__":
    unittest.main()
