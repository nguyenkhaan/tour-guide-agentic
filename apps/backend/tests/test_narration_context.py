import asyncio
import unittest
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.workflows.place_qa.contract import PlaceQaDecision
from src.agentic.workflows.place_qa.graph import PlaceQaGraph
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.memory_proposal.memory_proposal_service import (
    PRIVATE_INPUT_PLACEHOLDER,
    MemoryProposalService,
)
from src.modules.narration.narration_dto import (
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
)
from src.modules.narration.narration_service import NARRATION_RUNS, NarrationRun, NarrationService
from src.services.narration_context import NarrationTurn, resolve_narration
from src.shared.memory_dto import MemoryProposalResultResponse

POIS = [
    {"poi_id": "da-lat:poi:002", "name_vi": "Ga Đà Lạt", "name_en": "Da Lat Railway Station"},
    {"poi_id": "da-lat:poi:006", "name_vi": "Chùa Linh Phước", "name_en": "Linh Phuoc Pagoda"},
]
DESTINATIONS = [
    {"destination_id": "da-lat", "name_vi": "Đà Lạt", "name_en": "Da Lat"},
    {"destination_id": "nha-trang", "name_vi": "Nha Trang", "name_en": "Nha Trang"},
]


class ContextTests(unittest.TestCase):
    def test_short_numeral_names_resolve_to_distinct_catalog_pois(self):
        from src.services.destination_registry import DestinationRegistry

        registry = DestinationRegistry()
        for title, expected in (("Dinh II", "da-lat:poi:014"), ("Dinh III", "da-lat:poi:003")):
            with self.subTest(title=title):
                question = f"Thế {title} Đà Lạt có gì?"
                result = resolve_narration(
                    NarrationRequest(destination_id="da-lat", question=question),
                    question,
                    registry.list_pois("da-lat"),
                    DESTINATIONS,
                )
                self.assertEqual(result.poi_ids, (expected,))

    def test_public_request_no_longer_accepts_trip_intent(self):
        from pydantic import ValidationError

        for removed_scope in (
            {"intent": "trip"},
            {"trip_evidence": {"text": "Injected saved schedule"}},
            {"knowledge_enabled": False},
        ):
            with self.assertRaises(ValidationError):
                NarrationRequest(destination_id="da-lat", question="My trip", **removed_scope)

    def test_narration_response_rejects_saved_trip_citations(self):
        from pydantic import ValidationError

        from src.modules.narration.narration_dto import CitationResponse

        with self.assertRaises(ValidationError):
            CitationResponse(
                chunk_id="trip_context",
                doc_id="trip_context",
                section="Lịch trình đã lưu",
                source_url=None,
                quote="Saved schedule",
                source_type="trip_context",
            )

    def resolve(self, question, turns=(), **kwargs):
        body = NarrationRequest(destination_id="da-lat", question=question, **kwargs)
        return resolve_narration(body, question, POIS, DESTINATIONS, turns)

    def test_language_ignores_vietnamese_proper_names(self):
        self.assertEqual(self.resolve("When was Ga Đà Lạt completed?").language, "en")
        self.assertEqual(self.resolve("Ga Đà Lạt hoàn thành năm nào?").language, "vi")
        self.assertEqual(
            self.resolve("When was it built?", language="vi", poi_id="da-lat:poi:002").language,
            "vi",
        )
        self.assertEqual(self.resolve("Ga Đà Lạt", preferred_language="en").language, "en")

    def test_follow_up_uses_only_scoped_question_metadata(self):
        turns = (
            NarrationTurn(
                "Giới thiệu Ga Đà Lạt", {"poi_ids": ["da-lat:poi:002"], "language": "vi"}
            ),
        )
        result = self.resolve("Kiến trúc của nó có gì đặc biệt?", turns)
        self.assertEqual(result.poi_ids, ("da-lat:poi:002",))
        self.assertIn("Ga Đà Lạt", result.question)
        self.assertNotIn("1938", result.question)

    def test_multiple_references_require_clarification(self):
        turns = (NarrationTurn("So sánh hai nơi", {"poi_ids": [poi["poi_id"] for poi in POIS]}),)
        result = self.resolve("Nó hoàn thành năm nào?", turns)
        self.assertTrue(result.clarification)
        self.assertEqual(len(result.options), 2)
        self.assertFalse(result.poi_ids)

    def test_compare_and_switch_override_old_single_filter(self):
        result = self.resolve("So sánh Ga Đà Lạt và Chùa Linh Phước", poi_id="da-lat:poi:002")
        self.assertEqual(len(result.poi_ids), 2)
        result = self.resolve("Chùa Linh Phước xây khi nào?", poi_id="da-lat:poi:002")
        self.assertEqual(result.poi_ids, ("da-lat:poi:006",))

    def test_context_from_unknown_poi_is_not_forwarded(self):
        result = self.resolve(
            "Nó xây khi nào?", (NarrationTurn("Hi", {"poi_ids": ["nha-trang:poi:001"]}),)
        )
        self.assertTrue(result.clarification)
        self.assertTrue(all(option.poi_id.startswith("da-lat:") for option in result.options))
        with self.assertRaises(ValueError):
            self.resolve("History", poi_ids=("nha-trang:poi:001",))

    def test_destination_switch_does_not_query_old_destination(self):
        result = self.resolve("Giới thiệu Nha Trang")
        self.assertEqual(result.suggested_destination, "nha-trang")
        self.assertTrue(result.clarification)

    def test_language_change_and_detail_reuse_prior_question_not_answer(self):
        turns = (
            NarrationTurn(
                "Ga Đà Lạt xây khi nào?",
                {"poi_ids": ["da-lat:poi:002"], "resolved_question": "Ga Đà Lạt xây khi nào?"},
            ),
        )
        result = self.resolve("English please", turns)
        self.assertEqual(result.language, "en")
        self.assertIn("xây khi nào", result.question)
        self.assertEqual(result.poi_ids, ("da-lat:poi:002",))

    def test_trip_requests_are_outside_scope_without_transfer_actions(self):
        for question in (
            "Đổi lịch trình ngày mai giúp tôi",
            "Lịch trình ngày 2 đi đâu?",
            "My trip tomorrow",
            "Ngày 2 tôi đi đâu?",
            "Thời tiết hôm nay ở Đà Lạt thế nào?",
            "What is my next stop?",
        ):
            result = self.resolve(question)
            self.assertTrue(result.clarification)
            self.assertEqual(result.options, ())
            self.assertFalse(hasattr(result, "use_trip"))
            self.assertFalse(hasattr(result, "edit_trip"))

    def test_legacy_trip_followup_does_not_supply_place_context(self):
        result = self.resolve(
            "Ngày đó tôi đi đâu?",
            (NarrationTurn("Ngày mai đi đâu?", {"intent": "trip", "poi_ids": None}),),
        )
        self.assertTrue(result.clarification)
        self.assertNotIn("Ngày mai", result.question)

    def test_followup_preserves_current_instruction_with_long_prior_question(self):
        result = self.resolve(
            "Nói bằng tiếng Anh",
            (NarrationTurn("Ga Đà Lạt " + "rất dài " * 70, {"poi_ids": ["da-lat:poi:002"]}),),
        )
        self.assertEqual(result.language, "en")
        self.assertIn("Nói bằng tiếng Anh", result.question)
        self.assertLessEqual(len(result.question), 500)

    def test_details_can_continue_a_destination_topic_without_a_poi(self):
        result = self.resolve(
            "Chi tiết hơn",
            (
                NarrationTurn(
                    "Đơn vị tiền tệ chính thức là gì?", {"poi_ids": [], "intent": "knowledge"}
                ),
            ),
        )
        self.assertIsNone(result.clarification)
        self.assertIn("tiền tệ", result.question)

    def test_language_change_does_not_reuse_a_legacy_trip_question(self):
        result = self.resolve(
            "English please",
            (NarrationTurn("Ngày mai tôi đi đâu?", {"poi_ids": [], "intent": "trip"}),),
        )
        self.assertEqual(result.language, "en")
        self.assertNotIn("Ngày mai", result.question)

    def test_out_of_scope_turn_does_not_override_prior_knowledge_poi(self):
        turns = (
            NarrationTurn("Cảm ơn", {"intent": "out_of_scope", "outcome": "out_of_scope"}),
            NarrationTurn(
                "Ga Đà Lạt xây năm nào?",
                {"poi_ids": ["da-lat:poi:002"], "intent": "knowledge", "outcome": "knowledge"},
            ),
        )
        result = self.resolve("Kiến trúc của nó có gì đặc biệt?", turns)
        self.assertIsNone(result.clarification)
        self.assertEqual(result.poi_ids, ("da-lat:poi:002",))
        self.assertIn("Ga Đà Lạt", result.question)


class RunTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        NARRATION_RUNS.clear()
        self.db = Mock(spec=AsyncSession)
        self.service = NarrationService(self.db)
        self.body = NarrationRequest(
            destination_id="da-lat",
            question="Ga Đà Lạt xây năm nào?",
            agent_session_id=uuid4(),
            client_turn_id="synthetic-turn-1",
        )

    async def asyncTearDown(self):
        tasks = [record.task for record in NARRATION_RUNS.values() if record.task is not None]
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        NARRATION_RUNS.clear()

    async def test_progress_idempotency_and_owner_destination_isolation(self):
        entered = asyncio.Event()
        release = asyncio.Event()

        @asynccontextmanager
        async def database():
            yield self.db

        async def narration(service, body, subject, *, on_progress):
            await on_progress("retrieving")
            entered.set()
            await release.wait()
            await on_progress("generating")
            await on_progress("checking_citation")
            return NarrationResponse(
                run_id=uuid4(),
                destination_id="da-lat",
                language="vi",
                status="insufficient_evidence",
                answer="Chưa đủ bằng chứng.",
                citations=(),
                insufficient_evidence=True,
                retryable=False,
                progress=(),
            )

        with (
            patch.object(NarrationService, "_session", new=AsyncMock()),
            patch(
                "src.modules.narration.narration_service.get_sessionmaker", return_value=database
            ),
            patch.object(NarrationService, "narrate", new=narration),
        ):
            initial = await self.service.start_run(self.body, "owner-a")
            await asyncio.wait_for(entered.wait(), 2)
            progress = await self.service.get_run(initial.run_id, "owner-a", "da-lat")
            self.assertEqual(progress.current_stage, "retrieving")
            self.assertIsNone(progress.result)
            retry = await self.service.start_run(self.body, "owner-a")
            self.assertEqual(retry.run_id, initial.run_id)
            for owner, destination in (("owner-b", "da-lat"), ("owner-a", "nha-trang")):
                with self.assertRaises(HTTPException) as caught:
                    await self.service.get_run(initial.run_id, owner, destination)
                self.assertEqual(caught.exception.status_code, 404)
            with self.assertRaises(HTTPException):
                await self.service.start_run(
                    self.body.model_copy(update={"question": "Another question"}), "owner-a"
                )
            release.set()
            await NARRATION_RUNS[initial.run_id].task
            final = await self.service.get_run(initial.run_id, "owner-a", "da-lat")
            self.assertEqual(final.status, "completed")
            self.assertEqual(final.result.status, "insufficient_evidence")
            self.assertIn("checking_citation", [item.stage for item in final.progress])
            self.assertEqual(
                (await self.service.start_run(self.body, "owner-a")).run_id, initial.run_id
            )

    async def test_foreign_poi_is_rejected_before_job_or_database_work(self):
        with self.assertRaises(HTTPException) as caught:
            await self.service.start_run(
                self.body.model_copy(update={"poi_ids": ("nha-trang:poi:005",)}), "owner-a"
            )
        self.assertEqual(caught.exception.status_code, 422)
        self.assertFalse(NARRATION_RUNS)
        self.db.execute.assert_not_called()

    async def test_memory_suggestion_is_bound_to_the_login_and_worker_gets_only_public_input(self):
        end = datetime.now(UTC) + timedelta(hours=1)
        owner = AuthenticatedUser("owner-a", "user", "login-a", end)
        other_login = AuthenticatedUser("owner-a", "user", "login-b", end)
        service = NarrationService(self.db, user=owner)
        question = "Ga Đà Lạt xây năm nào?"
        private = "Tôi bị dị ứng với đậu phộng"
        trip_id = uuid4()
        suggestion = MemoryProposalResultResponse(
            status="needs_clarification", message="Chọn cách sử dụng"
        )
        with (
            patch.object(
                NarrationService,
                "_session",
                new=AsyncMock(return_value=SimpleNamespace(trip_id=trip_id)),
            ),
            patch.object(NarrationService, "_execute_run", new=AsyncMock()) as execute,
            patch.object(
                MemoryProposalService, "suggest_for_input", return_value=suggestion
            ) as propose,
        ):
            request = self.body.model_copy(update={"question": f"{private}. {question}"})
            started = await service.start_run(request, owner.user_id)
            await NARRATION_RUNS[started.run_id].task
            self.assertEqual(execute.call_args.args[1].question, question.rstrip("?"))
            self.assertEqual(propose.call_args.args[1].candidates, (private,))
            self.assertEqual(propose.call_args.kwargs["trip_id"], trip_id)
            self.assertEqual(started.memory_suggestion, suggestion)
            self.assertEqual(
                (await service.get_run(started.run_id, owner.user_id, "da-lat")).memory_suggestion,
                suggestion,
            )
            self.assertIsNone(
                (
                    await NarrationService(self.db, user=other_login).get_run(
                        started.run_id, owner.user_id, "da-lat"
                    )
                ).memory_suggestion
            )

    async def test_private_memory_only_turn_saves_placeholder_without_invoking_rag(self):
        body = self.body.model_copy(update={"question": "Tôi mắc vảy nến"})
        session = SimpleNamespace(
            agent_session_id=body.agent_session_id, updated_at=datetime.now(UTC)
        )
        with (
            patch.object(self.service, "_session", new=AsyncMock(return_value=session)),
            patch("src.modules.narration.narration_service.create_agent_runtime") as runtime,
        ):
            result = await self.service.narrate(body, "owner-a")
        runtime.assert_not_called()
        self.assertEqual(result.status, "completed")
        self.assertIsNone(result.answer)
        messages = self.db.add_all.call_args.args[0]
        self.assertEqual(
            [(item.role, item.content) for item in messages], [("user", PRIVATE_INPUT_PLACEHOLDER)]
        )
        self.db.commit.assert_awaited_once()

    async def test_history_query_has_owner_destination_and_session_filters(self):
        result = Mock()
        result.scalars.return_value.all.return_value = []
        self.db.execute.return_value = result
        session_id = uuid4()
        await self.service._recent_turns(session_id, "owner-a", "da-lat")
        query = self.db.execute.call_args.args[0]
        params = query.compile().params
        self.assertIn("owner-a", params.values())
        self.assertIn("da-lat", params.values())
        self.assertIn(session_id, params.values())
        self.assertIn("user", params.values())
        sql = str(query)
        self.assertIn("messages.user_id", sql)
        self.assertIn("agent_sessions.user_id", sql)

    async def test_place_history_keeps_knowledge_turns_only(self):
        result = Mock()
        result.scalars.return_value.all.return_value = [
            SimpleNamespace(
                content="Ga Đà Lạt xây năm nào?", metadata_json={"intent": "knowledge"}
            ),
            SimpleNamespace(content="Ngày mai tôi đi đâu?", metadata_json={"intent": "trip"}),
            SimpleNamespace(content=PRIVATE_INPUT_PLACEHOLDER, metadata_json={"memory_only": True}),
        ]
        self.db.execute.return_value = result

        turns = await self.service._recent_turns(self.body.agent_session_id, "owner-a", "da-lat")

        self.assertEqual(turns, (NarrationTurn("Ga Đà Lạt xây năm nào?", {"intent": "knowledge"}),))

    async def test_unknown_or_expired_run_does_not_query_database(self):
        with self.assertRaises(HTTPException) as caught:
            await self.service.get_run(uuid4(), "owner-a", "da-lat")
        self.assertEqual(caught.exception.status_code, 404)
        self.db.execute.assert_not_called()

    async def test_expired_result_is_not_returned_even_to_its_owner(self):
        run_id = uuid4()
        NARRATION_RUNS[run_id] = NarrationRun(
            "owner-a",
            "da-lat",
            None,
            NarrationRunResponse(run_id=run_id, destination_id="da-lat", status="completed"),
            "fingerprint",
            None,
            touched=-1000,
        )
        with self.assertRaises(HTTPException) as caught:
            await self.service.get_run(run_id, "owner-a", "da-lat")
        self.assertEqual(caught.exception.status_code, 404)
        self.db.execute.assert_not_called()

    async def test_worker_failure_does_not_expose_internal_error(self):
        run_id = uuid4()
        record = NarrationRun(
            "owner-a",
            "da-lat",
            None,
            NarrationRunResponse(run_id=run_id, destination_id="da-lat", status="running"),
            "fingerprint",
            None,
        )
        with patch(
            "src.modules.narration.narration_service.get_sessionmaker",
            side_effect=RuntimeError("synthetic internal details"),
        ):
            await self.service._execute_run(record, self.body)
        self.assertEqual(record.response.status, "failed")
        self.assertIsNone(record.response.result)
        self.assertNotIn("internal details", record.response.model_dump_json())

    async def test_trip_linked_place_qa_never_loads_a_trip_snapshot(self):
        session = SimpleNamespace(trip_id=uuid4())
        graph = Mock()
        graph.run = AsyncMock(
            return_value=NarrationResponse(
                run_id=uuid4(),
                destination_id="da-lat",
                language="vi",
                status="generation_failed",
                answer=None,
                citations=(),
                insufficient_evidence=False,
                retryable=True,
                progress=(),
            )
        )

        @asynccontextmanager
        async def graph_context(*args):
            yield graph

        with (
            patch.object(self.service, "_session", new=AsyncMock(return_value=session)),
            patch.object(self.service, "_recent_turns", new=AsyncMock(return_value=())),
            patch("src.agentic.tools.get_trip_context.tool.GetTripContextTool") as trip_tool,
            patch(
                "src.modules.narration.narration_service.create_agent_runtime", return_value=Mock()
            ),
            patch.object(
                PlaceQaGraph,
                "classify",
                new=AsyncMock(return_value=PlaceQaDecision(route="knowledge")),
            ),
            patch("src.modules.narration.narration_service.narration_graph", graph_context),
        ):
            await self.service.narrate(
                self.body.model_copy(update={"question": "Ga Đà Lạt xây khi nào?"}), "owner-a"
            )
        trip_tool.assert_not_called()
        self.assertNotIn("trip_evidence", graph.run.await_args.kwargs)
        self.assertNotIn("knowledge_enabled", graph.run.await_args.kwargs)

    async def test_trip_question_stops_before_graph_without_cross_navigation(self):
        with (
            patch.object(
                self.service,
                "_session",
                new=AsyncMock(
                    return_value=SimpleNamespace(
                        agent_session_id=self.body.agent_session_id,
                        trip_id=uuid4(),
                        destination_id="da-lat",
                        updated_at=datetime.now(UTC),
                    )
                ),
            ),
            patch.object(self.service, "_recent_turns", new=AsyncMock(return_value=())),
            patch(
                "src.modules.narration.narration_service.create_agent_runtime", return_value=Mock()
            ),
            patch.object(
                PlaceQaGraph,
                "classify",
                new=AsyncMock(
                    return_value=PlaceQaDecision(
                        route="out_of_scope", out_of_scope_reason="trip_or_booking"
                    )
                ),
            ),
            patch("src.modules.narration.narration_service.write_trace_events", new=AsyncMock()),
            patch("src.modules.narration.narration_service.narration_graph") as graph,
        ):
            result = await self.service.narrate(
                self.body.model_copy(update={"question": "Lịch trình ngày mai tôi đi đâu?"}),
                "owner-a",
            )
        graph.assert_not_called()
        self.assertEqual(result.status, "completed")
        self.assertEqual(result.outcome, "out_of_scope")
        self.assertEqual(result.citations, ())
        self.assertNotIn("suggested_action", result.model_dump())


if __name__ == "__main__":
    unittest.main()
