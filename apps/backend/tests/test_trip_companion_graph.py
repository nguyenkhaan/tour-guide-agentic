"""D-27: read-only tool-using trip companion graph."""

import json
import unittest
from datetime import datetime
from typing import Any
from uuid import uuid4
from zoneinfo import ZoneInfo

from langchain_core.tools import StructuredTool

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip_companion.compaction import CompanionTurn
from src.agentic.workflows.trip_companion.context import CompanionContext
from src.agentic.workflows.trip_companion.contract import CompanionDecision
from src.agentic.workflows.trip_companion.graph import (
    MAX_TOOL_ROUNDS,
    CompanionInput,
    TripCompanionGraph,
)
from tests.companion_fakes import (
    FakeRuntime,
    FixedCounter,
    LengthCounter,
    ScriptedModel,
    SequenceCounter,
    StageLog,
    budget,
)

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"


def _context() -> CompanionContext:
    return CompanionContext(
        destination_id="da-lat",
        now_local=datetime(2026, 12, 2, 11, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh")),
        trip_day_number=2,
        current_slot_id=None,
        next_slot_id="d2-13",
        slot_ids=frozenset({"d2-13"}),
        day_numbers=frozenset({1, 2}),
        poi_names={"da-lat:poi:002": "Ga Đà Lạt"},
        payload={
            "next_slot_id": "d2-13",
            "itinerary": {"days": [{"day_number": 2, "slots": [{"slot_id": "d2-13"}]}]},
        },
    )


def _decision(**fields: Any) -> dict[str, Any]:
    return {"parsed": CompanionDecision(**fields).model_dump(), "parsing_error": None}


def _answer(text: str = "Tiếp theo là Ga Đà Lạt.", **fields: Any) -> dict[str, Any]:
    return _decision(action="answer", answer=text, **fields)


def _call(tool: str, args: dict[str, Any] | str) -> dict[str, Any]:
    raw = args if isinstance(args, str) else json.dumps(args)
    return _decision(action="call_tool", tool=tool, args_json=raw)


class _ToolBox:
    def __init__(self, results: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.results = results or {}

    def tool(self, name: str) -> StructuredTool:
        async def run(**kwargs: Any) -> Any:
            self.calls.append((name, kwargs))
            result = self.results.get(name, {"status": "ok"})
            if isinstance(result, Exception):
                raise result
            return result

        return StructuredTool.from_function(
            coroutine=run,
            name=name,
            description=name,
            args_schema={"type": "object", "properties": {}, "additionalProperties": True},
        )

    def mapping(self) -> dict[str, StructuredTool]:
        names = ("get_weather_forecast", "get_travel_time", "get_poi", "get_opening_hours")
        return {name: self.tool(name) for name in names}


def _graph(
    model: ScriptedModel,
    tools: _ToolBox,
    *,
    tokens: int = 10,
    counter: Any = None,
    threshold: int = 1000,
) -> TripCompanionGraph:
    return TripCompanionGraph(
        FakeRuntime(model),  # type: ignore[arg-type]
        tools.mapping(),  # type: ignore[arg-type]
        counter or FixedCounter(tokens),
        budget(threshold),
    )


def _input(history: tuple[CompanionTurn, ...] = ()) -> CompanionInput:
    return CompanionInput(
        question="Tiếp theo tôi đi đâu?",
        language="vi",
        context=_context(),
        summary=None,
        history=history,
    )


class TripCompanionGraphTests(unittest.IsolatedAsyncioTestCase):
    def test_unavailable_operational_result_is_not_a_source(self) -> None:
        self.assertEqual(
            TripCompanionGraph._tool_evidence(
                "get_weather_forecast", "get_weather_forecast:1", {"status": "unavailable"}
            ),
            {},
        )

    async def test_answers_directly_without_tools(self) -> None:
        stages = StageLog()
        output = await _graph(ScriptedModel([_answer()]), _ToolBox()).run(_input(), stages)

        self.assertEqual(output.status, "completed")
        self.assertEqual(output.answer, "Tiếp theo là Ga Đà Lạt.")
        self.assertEqual(stages.stages, ["writing"])

    async def test_calls_weather_then_answers(self) -> None:
        tools = _ToolBox({"get_weather_forecast": {"source_url": WEATHER_URL, "days": []}})
        model = ScriptedModel(
            [
                _call("get_weather_forecast", {"date": "2026-12-02"}),
                _answer("Chiều nay có mưa.", evidence_ids=["get_weather_forecast:1"]),
            ]
        )
        stages = StageLog()

        output = await _graph(model, tools).run(_input(), stages)

        self.assertEqual(stages.stages, ["checking_weather", "writing"])
        self.assertEqual(tools.calls, [("get_weather_forecast", {"date": "2026-12-02"})])
        self.assertEqual([c.source_type for c in output.citations], ["weather"])
        self.assertEqual(str(output.citations[0].source_url), WEATHER_URL)

    async def test_label_uses_catalog_name(self) -> None:
        model = ScriptedModel([_call("get_poi", {"poi_id": "da-lat:poi:002"}), _answer()])
        stages = StageLog()

        await _graph(model, _ToolBox()).run(_input(), stages)

        self.assertEqual(stages.items[0], ("looking_up_place", "Ga Đà Lạt"))

    async def test_unknown_tool_and_bad_args_are_not_fatal(self) -> None:
        tools = _ToolBox()
        model = ScriptedModel(
            [
                _decision(action="call_tool", tool=None),
                _call("get_poi", "{not json"),
                _call("search_poi", {"query": "x"}),  # not bound in this graph
                _answer(),
            ]
        )

        output = await _graph(model, tools).run(_input(), StageLog())

        self.assertEqual(output.status, "completed")
        self.assertEqual(tools.calls, [])
        last_prompt = json.loads(model.calls[-1][-1].content)
        self.assertTrue(
            all(r["result"]["status"] == "unavailable" for r in last_prompt["tool_results"])
        )

    async def test_tool_error_becomes_unavailable_result(self) -> None:
        tools = _ToolBox({"get_weather_forecast": ToolError("unavailable", "weather", True)})
        model = ScriptedModel([_call("get_weather_forecast", {"date": "2026-12-02"}), _answer()])

        output = await _graph(model, tools).run(_input(), StageLog())

        self.assertEqual(output.status, "completed")
        last_prompt = json.loads(model.calls[-1][-1].content)
        self.assertEqual(last_prompt["tool_results"][0]["result"], {"status": "unavailable"})

    async def test_stops_after_four_rounds(self) -> None:
        tools = _ToolBox()
        calls = [_call("get_poi", {"poi_id": "da-lat:poi:002"})] * MAX_TOOL_ROUNDS
        model = ScriptedModel([*calls, _answer()])

        output = await _graph(model, tools).run(_input(), StageLog())

        self.assertEqual(output.status, "completed")
        self.assertEqual(len(tools.calls), MAX_TOOL_ROUNDS)
        self.assertTrue(json.loads(model.calls[-1][-1].content)["force_answer"])

    async def test_tool_call_after_forced_answer_fails(self) -> None:
        calls = [_call("get_poi", {"poi_id": "da-lat:poi:002"})] * (MAX_TOOL_ROUNDS + 1)

        output = await _graph(ScriptedModel(calls), _ToolBox()).run(_input(), StageLog())

        self.assertEqual(output.status, "failed")
        self.assertEqual(output.error_code, "generation_failed")

    async def test_drops_fake_evidence_and_foreign_actions(self) -> None:
        model = ScriptedModel(
            [
                _answer(
                    evidence_ids=["made:up", "trip:itinerary"],
                    actions=[
                        {"type": "open_slot", "slot_id": "x"},
                        {"type": "open_itinerary_day", "day_number": 2},
                    ],
                )
            ]
        )

        output = await _graph(model, _ToolBox()).run(_input(), StageLog())

        self.assertEqual([c.evidence_id for c in output.citations], ["trip:itinerary"])
        self.assertEqual(output.citations[0].source_type, "trip_context")
        self.assertEqual(
            [a.model_dump() for a in output.actions],
            [{"type": "open_itinerary_day", "day_number": 2}],
        )

    async def test_retrieval_is_rejected_even_when_a_tool_is_injected(self) -> None:
        tools = _ToolBox()
        denied = {
            "parsed": {"action": "call_tool", "tool": "retrieve_knowledge", "args_json": "{}"},
            "parsing_error": None,
        }
        model = ScriptedModel([denied, _answer()])
        graph = TripCompanionGraph(
            FakeRuntime(model),
            {"retrieve_knowledge": tools.tool("retrieve_knowledge")},
            FixedCounter(10),
            budget(1000),
        )  # type: ignore[arg-type, dict-item]
        output = await graph.run(_input(), StageLog())
        self.assertEqual(output.status, "completed")
        self.assertEqual(tools.calls, [])
        self.assertNotIn(
            "retrieve_knowledge", json.loads(model.calls[0][-1].content)["available_tools"]
        )
        self.assertEqual(len(model.calls), 2)

    async def test_trip_evidence_ids_are_offered_to_the_model(self) -> None:
        model = ScriptedModel([_answer(evidence_ids=["trip:itinerary"])])

        output = await _graph(model, _ToolBox()).run(_input(), StageLog())

        payload = json.loads(model.calls[0][-1].content)
        self.assertEqual(payload["trip_evidence_ids"], ["trip:itinerary"])
        self.assertEqual([c.evidence_id for c in output.citations], ["trip:itinerary"])

    async def test_drops_action_missing_its_target(self) -> None:
        model = ScriptedModel([_answer(actions=[{"type": "open_slot"}])])

        output = await _graph(model, _ToolBox()).run(_input(), StageLog())

        self.assertEqual(output.actions, ())

    async def test_invalid_output_retries_once_then_fails(self) -> None:
        invalid = ToolError("invalid_data", "model")
        model = ScriptedModel([invalid, invalid])

        output = await _graph(model, _ToolBox()).run(_input(), StageLog())

        self.assertEqual(output.status, "failed")
        self.assertEqual(output.error_code, "generation_failed")
        self.assertEqual(len(model.calls), 2)

    async def test_provider_error_fails_as_unavailable(self) -> None:
        model = ScriptedModel([ToolError("unavailable", "model", True)])

        output = await _graph(model, _ToolBox()).run(_input(), StageLog())

        self.assertEqual(output.error_code, "provider_unavailable")

    async def test_compaction_stage_precedes_agent(self) -> None:
        history = tuple(
            CompanionTurn(uuid4(), "user" if i % 2 == 0 else "assistant", f"t{i}")
            for i in range(10)
        )
        model = ScriptedModel([{"parsed": {"text": "tóm tắt"}, "parsing_error": None}, _answer()])
        stages = StageLog()

        counter = SequenceCounter(5000, 10)
        output = await _graph(model, _ToolBox(), counter=counter).run(_input(history), stages)

        self.assertEqual(stages.stages[0], "compacting")
        self.assertIsNotNone(output.new_summary)


class TripCompanionGraphReviewFixTests(unittest.IsolatedAsyncioTestCase):
    async def test_compaction_invalid_output_is_generation_failed(self) -> None:
        history = tuple(
            CompanionTurn(uuid4(), "user" if i % 2 == 0 else "assistant", f"t{i}")
            for i in range(10)
        )
        model = ScriptedModel([ToolError("invalid_data", "model")])

        output = await _graph(model, _ToolBox(), tokens=5000).run(_input(history), StageLog())

        self.assertEqual(output.error_code, "generation_failed")

    async def test_non_allowlisted_tool_name_is_rejected_by_schema(self) -> None:
        tools = _ToolBox()
        raw = {
            "parsed": {
                "action": "call_tool",
                "tool": "memory_write",
                "args_json": "{}",
                "answer": None,
                "evidence_ids": [],
                "actions": [],
            },
            "parsing_error": None,
        }
        model = ScriptedModel([raw, _answer()])

        output = await _graph(model, tools).run(_input(), StageLog())

        self.assertEqual(output.status, "completed")
        self.assertEqual(tools.calls, [])
        self.assertEqual(len(model.calls), 2)

    async def test_over_budget_prompt_truncates_tool_results_and_forces_answer(self) -> None:
        huge = {"source_url": WEATHER_URL, "blob": "x" * 20000}
        tools = _ToolBox({"get_weather_forecast": huge})
        model = ScriptedModel([_call("get_weather_forecast", {"date": "2026-12-02"}), _answer()])

        output = await _graph(model, tools, counter=LengthCounter(), threshold=4000).run(
            _input(), StageLog()
        )

        self.assertEqual(output.status, "completed")
        last = model.calls[-1]
        self.assertLessEqual(sum(len(str(m.content)) for m in last), 8000)
        self.assertTrue(json.loads(last[-1].content)["force_answer"])

    async def test_tool_calls_are_traced(self) -> None:
        model = ScriptedModel([_call("get_poi", {"poi_id": "da-lat:poi:002"}), _answer()])
        runtime = FakeRuntime(model)
        graph = TripCompanionGraph(
            runtime,  # type: ignore[arg-type]
            _ToolBox().mapping(),  # type: ignore[arg-type]
            FixedCounter(10),
            budget(1000),
        )

        await graph.run(_input(), StageLog())

        tool_events = [e for e in runtime.trace.events if e["event_type"] == "tool_call"]
        self.assertEqual(len(tool_events), 1)
        metadata = tool_events[0]["metadata"]
        self.assertEqual(metadata["tool_name"], "get_poi")
        self.assertEqual(metadata["permission"], "read")
        self.assertEqual(metadata["arguments_redacted"], {"poi_id": "da-lat:poi:002"})
        self.assertEqual(metadata["result_summary"]["status"], "success")
        self.assertEqual(metadata["round"], 1)
        self.assertEqual(tool_events[0]["status"], "success")

    async def test_cross_navigation_action_is_rejected(self) -> None:
        denied = {
            "parsed": {
                "action": "answer",
                "answer": "Open place QA",
                "actions": [{"type": "open_place_qa", "poi_id": "da-lat:poi:002"}],
            },
            "parsing_error": None,
        }
        model = ScriptedModel([denied, _answer()])
        output = await _graph(model, _ToolBox()).run(_input(), StageLog())
        self.assertEqual(output.actions, ())
        self.assertEqual(len(model.calls), 2)


if __name__ == "__main__":
    unittest.main()
