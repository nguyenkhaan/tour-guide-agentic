"""Unit tests for AssistantChatGraph (D-29 Task 7)."""

import json
import unittest
from typing import Any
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
)
from src.agentic.workflows.assistant_chat.graph import AssistantChatGraph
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


class AssistantChatGraphTests(unittest.IsolatedAsyncioTestCase):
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
        self.assertEqual(result_limit.status, "failed")
        self.assertEqual(result_limit.error_code, "generation_failed")
        self.assertIsNone(result_limit.answer)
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
        self.assertEqual(result_schema.status, "failed")
        self.assertEqual(result_schema.error_code, "generation_failed")
        self.assertIsNone(result_schema.answer)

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
        self.assertEqual(result_unavailable.status, "failed")
        self.assertEqual(result_unavailable.error_code, "provider_unavailable")
        self.assertIsNone(result_unavailable.answer)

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
