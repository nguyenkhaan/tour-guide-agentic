"""Service-level tests for the single-draft chat planning intake (design 2026-12-07)."""

import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
from sqlalchemy.dialects import postgresql

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.narration.graph import CitationVerdict
from src.agentic.workflows.plan_chat.contract import PlanIntakeState, PlanPatch, PlanTurn
from src.app import app
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.modules.narration import narration_service
from tests.test_narration import FakeModel, draft_fixture, hit_fixture, make_graph

RUNS = "/api/narration/runs"
SYNC = "/api/narration"
FULL = PlanPatch(
    requested_destination="Đà Lạt",
    start_date=date(2099, 12, 20),
    end_date=date(2099, 12, 21),
    travelers=ExtractedTravelers(adults=2),
    budget_vnd={"total": 5_000_000},  # type: ignore[arg-type]
    lodging={"mode": "auto"},  # type: ignore[arg-type]
    interests=["cafe"],
)


class _Result:
    def __init__(self, session, rows):
        self.session = session
        self.rows = rows

    def scalar_one_or_none(self):
        return self.session

    def scalars(self):
        result = Mock()
        result.all.return_value = self.rows
        return result


class InMemoryMessages:
    """Minimal async-session stand-in that keeps saved messages in order."""

    def __init__(self, session: AgentSessionModel) -> None:
        self.session = session
        self.messages: list[MessageModel] = []
        self.statements: list[str] = []
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.flush = AsyncMock()
        self.add = Mock()

    def add_all(self, rows) -> None:
        self.messages.extend(rows)

    async def scalar(self, statement):
        text = str(statement)
        self.statements.append(text)
        if "EXISTS" in text.upper():
            return False
        visible = [
            row
            for row in self.messages
            if not (row.metadata_json or {}).get("background_plan_delivery")
        ]
        if "plan_chat_state" in text:
            rows = [
                row
                for row in visible
                if row.role == "assistant" and "plan_chat_state" in row.metadata_json
            ]
            return rows[-1] if rows else None
        return visible[-1] if visible else None

    async def execute(self, statement):
        compiled = str(statement.compile(dialect=postgresql.dialect()))
        self.statements.append(compiled)
        return _Result(self.session, list(reversed(self.messages)))


class IntakeHarness(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hit = hit_fixture()
        self.model = FakeModel([])
        self.session = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id="test-user",
            destination_id="da-lat",
            status="active",
            kind="place_qa",
        )
        self.db = InMemoryMessages(self.session)
        self.trace = AsyncMock()
        self.rag_calls = 0

        async def database():
            yield self.db

        @asynccontextmanager
        async def worker_database():
            yield self.db

        def runtime(*, context, session, trace_sink):
            return AgentRuntime(
                context, self.model, TraceRecorder(context, trace_sink), "test", "fixture"
            )

        @asynccontextmanager
        async def graph(agent_runtime, destinations):
            self.rag_calls += 1
            yield make_graph(agent_runtime.context, (self.hit,), self.model, agent_runtime.trace)

        user = AuthenticatedUser(user_id="test-user", role="user", jti="test-session")
        self.enterContext(
            patch.dict(app.dependency_overrides, {get_db: database, auth_middleware: lambda: user})
        )
        self.reserve = Mock(side_effect=AssertionError("no job expected"))
        for name, replacement in (
            ("LEGACY_CHAT_PLAN_CUTOVER", False),
            ("NARRATION_RUNS", {}),
            ("get_sessionmaker", lambda: worker_database),
            ("create_agent_runtime", runtime),
            ("narration_graph", graph),
            ("DatabaseTraceSink", Mock(return_value=self.trace)),
            (
                "GetUserPreferencesTool",
                Mock(return_value=AsyncMock(return_value=UserPreferenceSnapshot())),
            ),
        ):
            self.enterContext(patch.object(narration_service, name, replacement))
        self.enterContext(patch.object(narration_service.CHAT_PLAN_JOBS, "reserve", self.reserve))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )

    async def ask(self, question: str, *turns: PlanTurn, route: str = SYNC, language="vi"):
        self.model.responses.extend(turns)
        response = await self.client.post(
            route,
            json={
                "agent_session_id": str(self.session.agent_session_id),
                "destination_id": "da-lat",
                "language": language,
                "intent": "auto",
                "question": question,
            },
        )
        if route == SYNC:
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()
        self.assertEqual(response.status_code, 202, response.text)
        run = response.json()
        async with asyncio.timeout(5):
            while run["status"] == "running":
                await asyncio.sleep(0.01)
                run = (
                    await self.client.get(
                        f"{route}/{run['run_id']}", params={"destination_id": "da-lat"}
                    )
                ).json()
        self.assertEqual(run["status"], "completed", run)
        return run["result"]

    def latest_state(self) -> PlanIntakeState | None:
        rows = [
            row
            for row in self.db.messages
            if row.role == "assistant" and "plan_chat_state" in row.metadata_json
        ]
        raw = rows[-1].metadata_json["plan_chat_state"] if rows else None
        return PlanIntakeState.model_validate(raw) if raw else None

    def queue_rag(self) -> None:
        self.model.responses.extend(
            (draft_fixture(self.hit.chunk_id), CitationVerdict(supported=[True]))
        )


class ChatPlanIntakeServiceTests(IntakeHarness):
    async def test_two_people_then_da_lat_never_hits_rag(self):
        first = await self.ask(
            "Tôi muốn một chuyến đi 2 người",
            PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2))),
            route=RUNS,
        )
        second = await self.ask(
            "Đà Lạt",
            PlanTurn(kind="knowledge", patch=PlanPatch(requested_destination="Đà Lạt")),
            route=RUNS,
        )
        self.assertEqual(self.rag_calls, 0)
        for reply in (first, second):
            self.assertEqual(reply["status"], "needs_clarification")
            self.assertEqual(reply["answer"].count("?"), 1, reply["answer"])
        state = self.latest_state()
        assert state is not None
        self.assertEqual(state.awaiting_field, "dates")
        self.assertEqual(state.draft.destination_id, "da-lat")
        classify = [data for schema, data in self.model.calls if schema is PlanTurn]
        self.assertEqual(classify[0]["message"], "Tôi muốn một chuyến đi 2 người")
        self.assertEqual(classify[1]["awaiting_field"], "destination")
        self.assertEqual(classify[1]["recent_turns"][-1][0], "assistant")

    async def test_full_message_proposes_one_plan(self):
        reply = await self.ask("Đi Đà Lạt...", PlanTurn(kind="plan", patch=FULL))
        proposal = reply["plan_proposal"]
        self.assertEqual(proposal["plan_count"], 1)
        self.assertEqual(proposal["status"], "awaiting_approval")
        self.assertNotIn("1. ", reply["answer"].splitlines()[0])
        state = self.latest_state()
        assert state is not None and state.proposal_expires_at is not None
        self.assertGreater(state.proposal_expires_at, datetime.now(UTC))

    async def test_preference_only_message_reaches_plan_turn(self):
        await self.ask(
            "Tôi muốn một chuyến đi 2 người",
            PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2))),
        )
        reply = await self.ask(
            "mình thích đi chậm",
            PlanTurn(kind="answer", patch=PlanPatch(pace="relaxed")),
        )
        self.assertEqual(reply["status"], "needs_clarification")
        self.assertIsNotNone(reply["answer"])
        state = self.latest_state()
        assert state is not None
        self.assertEqual(state.draft.pace, "relaxed")
        user_rows = [row for row in self.db.messages if row.role == "user"]
        self.assertNotIn("memory_only", user_rows[-1].metadata_json)

    async def test_knowledge_mid_draft_appends_reminder_and_keeps_state(self):
        await self.ask(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        before = self.latest_state()
        self.queue_rag()
        reply = await self.ask("Ga Đà Lạt xây năm nào?", PlanTurn(kind="knowledge"))
        self.assertEqual(self.rag_calls, 1)
        self.assertIn("\n\nQuay lại kế hoạch: ", reply["answer"])
        self.assertTrue(reply["answer"].endswith("?"))
        self.assertEqual(self.latest_state(), before)

    async def test_rag_failure_mid_draft_saves_nothing(self):
        await self.ask(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        saved = len(self.db.messages)
        with patch.object(
            narration_service,
            "narration_graph",
            Mock(side_effect=narration_service.NarrationConfigurationError),
        ):
            reply = await self.ask("Ga Đà Lạt xây năm nào?", PlanTurn(kind="knowledge"))
        self.assertEqual(reply["status"], "provider_unavailable")
        self.assertIsNone(reply["answer"])
        self.assertEqual(len(self.db.messages), saved)

    async def test_saved_trip_gets_fixed_reply(self):
        await self.ask(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        before = self.latest_state()
        reply = await self.ask("Chuyến tuần sau của tôi đi đâu?", PlanTurn(kind="saved_trip"))
        self.assertIn("Hỏi AI", reply["answer"])
        self.assertEqual(self.rag_calls, 0)
        self.assertEqual(self.latest_state(), before)

    async def test_edit_after_proposal_supersedes(self):
        first = await self.ask("Đi Đà Lạt...", PlanTurn(kind="plan", patch=FULL))
        second = await self.ask(
            "đổi thành 3 người",
            PlanTurn(kind="answer", patch=PlanPatch(travelers=ExtractedTravelers(adults=3))),
        )
        self.assertEqual(second["plan_proposal"]["plans"][0]["adults"], 3)
        self.assertNotEqual(
            first["plan_proposal"]["proposal_id"], second["plan_proposal"]["proposal_id"]
        )
        old = next(
            row
            for row in self.db.messages
            if row.metadata_json.get("plan_proposal", {}).get("proposal_id")
            == first["plan_proposal"]["proposal_id"]
        )
        self.assertEqual(old.metadata_json["plan_proposal"]["status"], "superseded")

    async def test_expired_proposal_text_approval_reproposes(self):
        first = await self.ask("Đi Đà Lạt...", PlanTurn(kind="plan", patch=FULL))
        row = next(row for row in self.db.messages if "plan_chat_state" in row.metadata_json)
        state = PlanIntakeState.model_validate(row.metadata_json["plan_chat_state"])
        row.metadata_json = {
            **row.metadata_json,
            "plan_chat_state": state.model_copy(
                update={"proposal_expires_at": datetime.now(UTC) - timedelta(minutes=1)}
            ).model_dump(mode="json"),
        }
        reply = await self.ask("chốt nhé", PlanTurn(kind="approve"))
        self.reserve.assert_not_called()
        self.assertIsNone(reply["plan_job"])
        self.assertEqual(reply["plan_proposal"]["status"], "awaiting_approval")
        self.assertNotEqual(
            reply["plan_proposal"]["proposal_id"], first["plan_proposal"]["proposal_id"]
        )

    async def test_cancel_draft_clears_state(self):
        await self.ask(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        reply = await self.ask("thôi không lập nữa", PlanTurn(kind="cancel"))
        self.assertIn("Đã huỷ", reply["answer"])
        self.assertIsNone(self.latest_state())

    async def test_recent_turns_filtered_by_owner_and_session(self):
        await self.ask(
            "Đi Đà Lạt", PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt"))
        )
        recent = [
            text for text in self.db.statements if "messages.role IN" in text and "LIMIT" in text
        ]
        self.assertTrue(recent, self.db.statements)
        self.assertIn("messages.agent_session_id =", recent[-1])
        self.assertIn("messages.user_id =", recent[-1])

    async def test_prompt_payload_is_json_with_message(self):
        await self.ask("Đi Đà Lạt", PlanTurn(kind="plan"))
        payload = [data for schema, data in self.model.calls if schema is PlanTurn][0]
        self.assertEqual(payload["message"], "Đi Đà Lạt")
        json.dumps(payload)


if __name__ == "__main__":
    unittest.main()
