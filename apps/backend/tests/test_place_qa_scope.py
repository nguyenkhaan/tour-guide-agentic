"""Unit tests for Task 5: PlaceQaGraph scope gate before resolver/RAG and zero memory/trip side effects."""

import unittest
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from langchain_core.tools import StructuredTool
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.retrieve_knowledge.contract import (
    KnowledgeFilters,
    RetrieveKnowledgeArguments,
    RetrieveKnowledgeOutput,
)
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.narration.graph import (
    CitationVerdict,
    NarrationClaim,
    NarrationDraft,
    NarrationGraph,
)
from src.agentic.workflows.place_qa.contract import (
    PLACE_QA_OUT_OF_SCOPE_NOTICE,
    PlaceQaDecision,
)
from src.agentic.workflows.place_qa.graph import PlaceQaGraph
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.memory_proposal.memory_proposal_service import MemoryProposalService
from src.modules.narration.narration_dto import NarrationRequest
from src.modules.narration.narration_service import NARRATION_RUNS, NarrationService
from src.services.destination_registry import DestinationRegistry
from src.services.narration_context import NarrationTurn
from tests.test_narration import FakeModel, hit_fixture


def _vi_draft(chunk_id: str, text: str = "Ga Đà Lạt hoàn thành năm 1938.") -> NarrationDraft:
    return NarrationDraft(
        language="vi",
        answer=[NarrationClaim(text=text, chunk_ids=[chunk_id])],
        insufficient_evidence=False,
    )


class _SessionStore:
    """In-memory session & message store to exercise multi-turn NarrationService flows."""

    def __init__(self, *, session_id, user_id: str = "owner-a", destination_id: str = "da-lat"):
        now = datetime.now(UTC)
        self.session = AgentSessionModel(
            agent_session_id=session_id,
            user_id=user_id,
            destination_id=destination_id,
            kind="place_qa",
            title="Hỏi đáp địa điểm",
            status="active",
            created_at=now,
            updated_at=now,
        )
        self.messages: list[MessageModel] = []
        self.db = Mock(spec=AsyncSession)
        self.db.commit = AsyncMock()
        self.db.rollback = AsyncMock()
        self.db.execute = AsyncMock()

        def capture_messages(items: list[MessageModel]) -> None:
            self.messages.extend(items)

        self.db.add_all = Mock(side_effect=capture_messages)

    def recent_turns(self) -> tuple[NarrationTurn, ...]:
        user_rows = [row for row in reversed(self.messages) if row.role == "user"]
        return tuple(
            NarrationTurn(row.content, dict(row.metadata_json or {}))
            for row in user_rows[:6]
            if not (row.metadata_json or {}).get("memory_only")
            and (row.metadata_json or {}).get("intent") not in {"trip", "out_of_scope"}
            and (row.metadata_json or {}).get("outcome") != "out_of_scope"
        )


class PlaceQaScopeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        NARRATION_RUNS.clear()
        self.session_id = uuid4()
        self.user = AuthenticatedUser(user_id="owner-a", role="user", jti="jti-scope-1")
        self.store = _SessionStore(session_id=self.session_id, user_id=self.user.user_id)
        self.service = NarrationService(self.store.db, user=self.user)

    def tearDown(self) -> None:
        NARRATION_RUNS.clear()

    async def _run_turn(
        self,
        question: str,
        model_responses: list[object],
        *,
        poi_id: str | None = None,
        poi_ids: tuple[str, ...] = (),
        language: str = "auto",
        intent: str = "knowledge",
        hits: tuple[object, ...] | None = None,
    ):
        hit = hit_fixture()
        effective_hits = (hit,) if hits is None else hits
        model = FakeModel(model_responses)
        retrieve_spy = AsyncMock()
        graph_run_spy = AsyncMock()

        def runtime_factory(*, context, session, trace_sink):
            return AgentRuntime(
                context, model, TraceRecorder(context, trace_sink), "openrouter", "example/model"
            )

        @asynccontextmanager
        async def graph_factory(agent_runtime, destinations):
            async def tracked_retrieve(query, poi_id=None):
                await retrieve_spy(query=query, poi_id=poi_id)
                return RetrieveKnowledgeOutput(
                    filters=KnowledgeFilters(destination_id="da-lat", poi_id=poi_id),
                    status="ok" if effective_hits else "no_evidence",
                    retryable=not effective_hits,
                    hits=effective_hits,  # type: ignore[arg-type]
                )

            retrieval = StructuredTool.from_function(
                coroutine=tracked_retrieve,
                name="retrieve_knowledge",
                description="Read public evidence",
                args_schema=RetrieveKnowledgeArguments,
            )
            real_graph = NarrationGraph(agent_runtime, retrieval, DestinationRegistry())
            original_run = real_graph.run

            async def tracked_run(*args, **kwargs):
                await graph_run_spy(*args, **kwargs)
                return await original_run(*args, **kwargs)

            real_graph.run = tracked_run  # type: ignore[method-assign]
            yield real_graph

        body = NarrationRequest(
            destination_id="da-lat",
            question=question,
            poi_id=poi_id,
            poi_ids=poi_ids,
            agent_session_id=self.session_id,
            language=language,  # type: ignore[arg-type]
            intent=intent,  # type: ignore[arg-type]
        )

        with (
            patch.object(
                NarrationService,
                "_session",
                new=AsyncMock(return_value=self.store.session),
            ),
            patch.object(
                NarrationService,
                "_recent_turns",
                new=AsyncMock(side_effect=lambda *a, **k: self.store.recent_turns()),
            ),
            patch.object(
                NarrationService,
                "_knowledge_only_session",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "src.modules.narration.narration_service.create_agent_runtime",
                side_effect=runtime_factory,
            ),
            patch("src.modules.narration.narration_service.narration_graph", graph_factory),
            patch(
                "src.modules.narration.narration_service.write_trace_events",
                new=AsyncMock(),
            ),
            patch(
                "src.agentic.memory.reader.MemoryReader.read_user_preferences", new=AsyncMock()
            ) as memory_read,
            patch.object(
                MemoryProposalService, "suggest_for_input", new=AsyncMock()
            ) as memory_propose,
            patch("src.agentic.tools.get_trip_context.tool.GetTripContextTool") as trip_tool,
            patch(
                "src.modules.narration.narration_service.resolve_narration",
                wraps=__import__(
                    "src.services.narration_context", fromlist=["resolve_narration"]
                ).resolve_narration,
            ) as resolve_spy,
        ):
            response = await self.service.narrate(body, self.user.user_id)
            return SimpleNamespace(
                response=response,
                model=model,
                retrieve=retrieve_spy,
                graph_run=graph_run_spy,
                memory_read=memory_read,
                memory_propose=memory_propose,
                trip_tool=trip_tool,
                resolve=resolve_spy,
                hit=hit,
            )

    async def test_hello_is_out_of_scope_even_with_selected_poi(self) -> None:
        res = await self._run_turn(
            "Hello",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
            poi_ids=("da-lat:poi:002",),
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "out_of_scope")
        self.assertEqual(res.response.answer, PLACE_QA_OUT_OF_SCOPE_NOTICE)
        self.assertEqual(res.response.citations, ())
        self.assertEqual(res.response.poi_ids, ())
        self.assertFalse(res.response.insufficient_evidence)
        res.retrieve.assert_not_called()
        res.graph_run.assert_not_called()
        res.resolve.assert_not_called()
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()
        res.trip_tool.assert_not_called()

        # Verify classifier received raw "Hello", never prepended with POI name or itinerary context
        self.assertEqual(len(res.model.calls), 1)
        schema, payload = res.model.calls[0]
        self.assertIs(schema, PlaceQaDecision)
        self.assertEqual(payload["question"], "Hello")
        self.assertNotIn("Ga Đà Lạt", payload["question"])
        self.assertNotIn("itinerary", payload)
        self.assertNotIn("memories", payload)

    async def test_thanks_only_returns_scope_notice(self) -> None:
        res = await self._run_turn(
            "Cảm ơn bạn nhiều nhé",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
            poi_ids=("da-lat:poi:002",),
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "out_of_scope")
        self.assertEqual(res.response.answer, PLACE_QA_OUT_OF_SCOPE_NOTICE)
        self.assertEqual(res.response.citations, ())
        res.retrieve.assert_not_called()
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()

    async def test_unrelated_with_poi_name_is_out_of_scope(self) -> None:
        res = await self._run_turn(
            "Viết code Python tính giá vé Ga Đà Lạt giúp tôi",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "out_of_scope")
        self.assertEqual(res.response.answer, PLACE_QA_OUT_OF_SCOPE_NOTICE)
        self.assertEqual(res.response.citations, ())
        res.retrieve.assert_not_called()
        res.resolve.assert_not_called()
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()

    async def test_out_of_scope_does_not_resolve_pending_poi(self) -> None:
        # Turn 1: Ambiguous follow-up without POI -> clarification with POI options
        turn1 = await self._run_turn(
            "Nó xây năm nào?",
            [PlaceQaDecision(route="knowledge")],
        )
        self.assertEqual(turn1.response.status, "needs_clarification")
        self.assertEqual(turn1.response.outcome, "clarification")
        self.assertTrue(turn1.response.clarification_options)
        turn1.retrieve.assert_not_called()

        # Turn 2: Out-of-scope "Hello" while waiting for POI selection -> MUST NOT resolve a POI
        turn2 = await self._run_turn(
            "Hello",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
        )
        self.assertEqual(turn2.response.status, "completed")
        self.assertEqual(turn2.response.outcome, "out_of_scope")
        self.assertEqual(turn2.response.answer, PLACE_QA_OUT_OF_SCOPE_NOTICE)
        self.assertEqual(turn2.response.poi_ids, ())
        self.assertEqual(turn2.response.citations, ())
        turn2.resolve.assert_not_called()
        turn2.retrieve.assert_not_called()
        turn2.memory_read.assert_not_called()
        turn2.memory_propose.assert_not_called()

    async def test_followup_after_scope_notice_keeps_knowledge_topic(self) -> None:
        hit = hit_fixture()
        # Turn 1: Grounded knowledge question about Ga Đà Lạt
        turn1 = await self._run_turn(
            "Ga Đà Lạt xây năm nào?",
            [
                PlaceQaDecision(route="knowledge"),
                _vi_draft(hit.chunk_id),
                CitationVerdict(supported=[True]),
            ],
            hits=(hit,),
        )
        self.assertEqual(turn1.response.status, "completed")
        self.assertEqual(turn1.response.outcome, "knowledge")
        self.assertEqual(len(turn1.response.citations), 1)

        # Turn 2: "Cảm ơn" -> out_of_scope; MUST NOT overwrite POI/topic metadata
        turn2 = await self._run_turn(
            "Cảm ơn",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="general_out_of_scope")],
        )
        self.assertEqual(turn2.response.outcome, "out_of_scope")
        self.assertEqual(turn2.response.answer, PLACE_QA_OUT_OF_SCOPE_NOTICE)
        last_saved_user = [m for m in self.store.messages if m.role == "user"][-1]
        self.assertEqual(last_saved_user.metadata_json.get("outcome"), "out_of_scope")
        self.assertNotIn("poi_ids", last_saved_user.metadata_json)

        # Turn 3: Follow-up "Kiến trúc của nó có gì đặc biệt?" still resolves Ga Đà Lạt!
        turn3 = await self._run_turn(
            "Kiến trúc của nó có gì đặc biệt?",
            [
                PlaceQaDecision(route="knowledge"),
                _vi_draft(hit.chunk_id, "Ga Đà Lạt có ba mái chóp đặc trưng."),
                CitationVerdict(supported=[True]),
            ],
            hits=(hit,),
        )
        self.assertEqual(turn3.response.status, "completed")
        self.assertEqual(turn3.response.outcome, "knowledge")
        self.assertEqual(len(turn3.response.citations), 1)
        # Resolver received the original follow-up question AND resolved Ga Đà Lạt from Turn 1
        turn3.resolve.assert_called_once()
        resolved_arg_question = turn3.resolve.call_args.args[1]
        self.assertEqual(resolved_arg_question, "Kiến trúc của nó có gì đặc biệt?")
        self.assertEqual(turn3.graph_run.await_args.kwargs["poi_ids"], ("da-lat:poi:002",))

    async def test_greeting_with_place_question_only_answers_place_question(self) -> None:
        hit = hit_fixture()
        res = await self._run_turn(
            "Hello, Ga Đà Lạt hoàn thành năm nào?",
            [
                PlaceQaDecision(
                    route="knowledge",
                    extracted_question="Ga Đà Lạt hoàn thành năm nào?",
                ),
                _vi_draft(hit.chunk_id),
                CitationVerdict(supported=[True]),
            ],
            hits=(hit,),
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "knowledge")
        self.assertEqual(len(res.response.citations), 1)
        self.assertNotIn("Hello", res.response.answer or "")
        # Resolver received the clean extracted place question without greeting
        res.resolve.assert_called_once()
        self.assertEqual(res.resolve.call_args.args[1], "Ga Đà Lạt hoàn thành năm nào?")
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()

    async def test_narration_reader_explicit_knowledge_prompt_routes_to_knowledge(self) -> None:
        hit = hit_fixture()
        res = await self._run_turn(
            "Thuyết minh về Ga Đà Lạt: lịch sử, văn hóa và kiến trúc dựa trên tài liệu đã kiểm chứng.",
            [
                PlaceQaDecision(route="knowledge"),
                _vi_draft(hit.chunk_id),
                CitationVerdict(supported=[True]),
            ],
            poi_id="da-lat:poi:002",
            language="vi",
            intent="knowledge",
            hits=(hit,),
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "knowledge")
        self.assertEqual(len(res.response.citations), 1)
        res.retrieve.assert_awaited_once()
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()

    async def test_classifier_errors_never_fall_back_to_knowledge(self) -> None:
        # 1. Schema / malformed output -> generation_failed, zero RAG calls
        schema_err = await self._run_turn(
            "Ga Đà Lạt xây năm nào?",
            [{"invalid_field": "not-a-decision"}],
        )
        self.assertEqual(schema_err.response.status, "generation_failed")
        self.assertIsNone(schema_err.response.answer)
        self.assertEqual(schema_err.response.citations, ())
        schema_err.retrieve.assert_not_called()
        schema_err.resolve.assert_not_called()

        # 2. Provider quota/unavailable -> provider_unavailable, zero RAG calls
        req = httpx.Request("POST", "https://example.org")
        quota_err = await self._run_turn(
            "Ga Đà Lạt xây năm nào?",
            [httpx.HTTPStatusError("quota", request=req, response=httpx.Response(429))],
        )
        self.assertEqual(quota_err.response.status, "provider_unavailable")
        self.assertTrue(quota_err.response.retryable)
        self.assertIsNone(quota_err.response.answer)
        self.assertEqual(quota_err.response.citations, ())
        quota_err.retrieve.assert_not_called()
        quota_err.resolve.assert_not_called()

    async def test_trip_question_returns_trip_guidance_without_trip_lookup(self) -> None:
        res = await self._run_turn(
            "Chuyến đi ngày mai của tôi đi đâu?",
            [PlaceQaDecision(route="out_of_scope", out_of_scope_reason="trip_or_booking")],
        )
        self.assertEqual(res.response.status, "completed")
        self.assertEqual(res.response.outcome, "out_of_scope")
        self.assertIn("Trợ lý chuyến đi", res.response.answer or "")
        self.assertEqual(res.response.citations, ())
        res.retrieve.assert_not_called()
        res.trip_tool.assert_not_called()
        res.memory_read.assert_not_called()
        res.memory_propose.assert_not_called()

    async def test_place_qa_start_run_never_invokes_memory_proposal(self) -> None:
        body = NarrationRequest(
            destination_id="da-lat",
            question="Tôi thích ăn chay. Ga Đà Lạt xây năm nào?",
            agent_session_id=self.session_id,
            intent="knowledge",
            client_turn_id="place-qa-no-mem-1",
        )
        with (
            patch.object(
                NarrationService,
                "_session",
                new=AsyncMock(return_value=self.store.session),
            ),
            patch.object(NarrationService, "_execute_run", new=AsyncMock()),
            patch.object(
                MemoryProposalService, "suggest_for_input", new=AsyncMock()
            ) as propose_spy,
        ):
            started = await self.service.start_run(body, self.user.user_id)
            task = NARRATION_RUNS[started.run_id].task
            if task is not None:
                await task
        self.assertIsNone(started.memory_suggestion)
        propose_spy.assert_not_called()

    async def test_place_qa_graph_classify_signature_and_no_greeting_route(self) -> None:
        # PlaceQaDecision schema must NOT allow greeting or thanks
        from pydantic import ValidationError

        for forbidden in ("greeting", "thanks"):
            with self.assertRaises(ValidationError):
                PlaceQaDecision(route=forbidden)  # type: ignore[arg-type]

        events = []

        async def sink(event) -> None:
            events.append(event)

        ctx = AuthenticatedRunContext(
            user_id="owner-a",
            trip_id=None,
            destination_id="da-lat",
            agent_session_id=self.session_id,
        )
        model = FakeModel([PlaceQaDecision(route="out_of_scope")])
        runtime = AgentRuntime(ctx, model, TraceRecorder(ctx, sink), "openrouter", "example/model")
        decision = await PlaceQaGraph(runtime).classify(
            "Hello",
            poi_ids=("da-lat:poi:002",),
            history=(
                NarrationTurn("Ga Đà Lạt xây năm nào?", {"intent": "knowledge"}),
                NarrationTurn("Cảm ơn", {"outcome": "out_of_scope"}),
            ),
        )
        self.assertEqual(decision.route, "out_of_scope")
        self.assertEqual(len(model.calls), 1)
        _, payload = model.calls[0]
        # Out-of-scope turns must be excluded from classifier history
        self.assertEqual(payload["recent_knowledge_questions"], ["Ga Đà Lạt xây năm nào?"])


if __name__ == "__main__":
    unittest.main()
