"""PostgreSQL integration tests for general travel assistant chat (D-29 Task 7)."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
from langchain_core.messages import BaseMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.workflows.assistant_chat.contract import (
    AssistantRunRequest,
    AssistantTurnResult,
)
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser, auth_middleware
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.assistant_chat import assistant_chat_service as ac_mod
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.memory_proposal.memory_proposal_service import PRIVATE_INPUT_PLACEHOLDER
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


class _StubAssistantGraph:
    def __init__(
        self,
        result: AssistantTurnResult | None = None,
        *,
        gate: asyncio.Event | None = None,
    ) -> None:
        self.result = result or AssistantTurnResult(
            status="completed",
            outcome="greeting",
            answer="Xin chào! Mình là trợ lý du lịch của bạn.",
        )
        self.gate = gate
        self.calls: list[tuple[AssistantRunRequest, tuple[BaseMessage, ...]]] = []

    async def run(
        self,
        body: AssistantRunRequest,
        *,
        history: tuple[BaseMessage, ...] = (),
        on_stage: Any = None,
        language: str | None = None,
    ) -> AssistantTurnResult:
        self.calls.append((body, tuple(history)))
        if on_stage is not None:
            await on_stage("understanding", None)
        if self.gate is not None:
            await self.gate.wait()
        return self.result


class AssistantChatApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        ac_mod.ASSISTANT_RUNS.clear()
        ac_mod.RESERVED.clear()
        self.addCleanup(ac_mod.ASSISTANT_RUNS.clear)
        self.addCleanup(ac_mod.RESERVED.clear)

        await self.create_test_users("assistant-owner", "assistant-other")
        self.subject = "assistant-owner"
        self.stub_graph = _StubAssistantGraph()

        app.dependency_overrides[auth_middleware] = lambda: AuthenticatedUser(
            user_id=self.subject, role="user", jti="jti-assistant"
        )
        self.addCleanup(app.dependency_overrides.pop, auth_middleware, None)

        test_sessionmaker = self.test_sessionmaker

        @asynccontextmanager
        async def bg_session_factory() -> AsyncIterator[AsyncSession]:
            async with test_sessionmaker() as session:
                yield session

        @asynccontextmanager
        async def graph_factory(
            runtime: Any, destinations: Any, session: AsyncSession
        ) -> AsyncIterator[_StubAssistantGraph]:
            yield self.stub_graph

        def runtime_factory(
            *, context: AuthenticatedRunContext, session: Any, trace_sink: Any
        ) -> Any:
            return type("_StubRuntime", (), {"context": context, "trace_sink": trace_sink})()

        async def _override_service() -> AsyncIterator[AssistantChatService]:
            async with test_sessionmaker() as db:
                yield AssistantChatService(
                    db,
                    session_factory=bg_session_factory,
                    graph_factory=graph_factory,
                    runtime_factory=runtime_factory,
                )

        app.dependency_overrides[get_assistant_chat_service] = _override_service
        self.addCleanup(app.dependency_overrides.pop, get_assistant_chat_service, None)

        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )
        self.addAsyncCleanup(self._cleanup_background_runs)
        self.addAsyncCleanup(self.client.aclose)

    async def _cleanup_background_runs(self) -> None:
        tasks = [
            record.task
            for record in ac_mod.ASSISTANT_RUNS.values()
            if record.task is not None and not record.task.done()
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _poll_settled(self, session_id: str, run_id: str) -> dict[str, Any]:
        record = ac_mod.ASSISTANT_RUNS.get(UUID(run_id))
        if record is not None and record.task is not None and not record.task.done():
            await asyncio.wait_for(asyncio.shield(record.task), timeout=25.0)
        deadline = asyncio.get_running_loop().time() + 20.0
        while True:
            resp = await self.client.get(f"/api/assistant-chat/sessions/{session_id}/runs/{run_id}")
            self.assertEqual(resp.status_code, 200, resp.text)
            payload = resp.json()
            if payload["status"] != "running":
                return payload
            if asyncio.get_running_loop().time() >= deadline:
                raise AssertionError(f"Run {run_id} did not settle in time")
            await asyncio.sleep(0.2)

    async def test_create_session_and_hello_run_persists_without_destination(self) -> None:
        created = await self.client.post(
            "/api/assistant-chat/sessions",
            json={"title": "Trò chuyện du lịch"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        session = created.json()
        session_id = session["agent_session_id"]
        self.assertEqual(session["kind"], "assistant_chat")
        self.assertIsNone(session["trip_id"])
        self.assertIsNone(session["destination_id"])

        started = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs",
            json={
                "content": "Hello",
                "language": "vi",
                "client_turn_id": "pg-turn-hello-01",
            },
        )
        self.assertEqual(started.status_code, 202, started.text)
        run_id = started.json()["run_id"]
        self.assertIsNone(started.json()["memory_suggestion"])

        settled = await self._poll_settled(session_id, run_id)
        self.assertEqual(settled["status"], "completed")
        self.assertEqual(settled["outcome"], "greeting")
        self.assertIsNone(settled["destination_id"])
        self.assertIsNone(settled["memory_suggestion"])
        self.assertEqual(settled["assistant_message"]["content"], self.stub_graph.result.answer)

        # Verify persisted DB rows directly in PostgreSQL integration_test schema.
        async with self.test_sessionmaker() as db:
            session_row = (
                await db.execute(
                    select(AgentSessionModel).where(
                        AgentSessionModel.agent_session_id == UUID(session_id)
                    )
                )
            ).scalar_one()
            self.assertEqual(session_row.kind, "assistant_chat")
            self.assertIsNone(session_row.trip_id)
            self.assertIsNone(session_row.destination_id)

            msgs = list(
                (
                    await db.execute(
                        select(MessageModel)
                        .where(MessageModel.agent_session_id == UUID(session_id))
                        .order_by(MessageModel.created_at.asc())
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(msgs), 2)
            self.assertEqual([m.role for m in msgs], ["user", "assistant"])

            trips = list((await db.execute(select(TripStateModel))).scalars().all())
            self.assertEqual(trips, [])

    async def test_client_turn_id_dedup_across_restart_and_conflict(self) -> None:
        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]
        body = {
            "content": "Đi du lịch cuối tuần nên mang gì?",
            "language": "vi",
            "client_turn_id": "pg-turn-dedup-01",
        }
        started = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs", json=body
        )
        self.assertEqual(started.status_code, 202)
        run_id = started.json()["run_id"]
        settled = await self._poll_settled(session_id, run_id)
        self.assertEqual(settled["status"], "completed")
        self.assertEqual(len(self.stub_graph.calls), 1)

        # Simulate worker restart: wipe in-memory run registry.
        ac_mod.ASSISTANT_RUNS.clear()

        replayed = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs", json=body
        )
        self.assertEqual(replayed.status_code, 202)
        self.assertEqual(replayed.json()["run_id"], run_id)
        self.assertEqual(replayed.json()["status"], "completed")
        self.assertEqual(len(self.stub_graph.calls), 1)

        # Mismatched payload with same client_turn_id after restart -> 409 Conflict.
        conflict = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs",
            json={
                "content": "Một câu hỏi hoàn toàn khác",
                "language": "vi",
                "client_turn_id": "pg-turn-dedup-01",
            },
        )
        self.assertEqual(conflict.status_code, 409)

        async with self.test_sessionmaker() as db:
            msgs = list(
                (
                    await db.execute(
                        select(MessageModel).where(
                            MessageModel.agent_session_id == UUID(session_id)
                        )
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(msgs), 2)

    async def test_owner_isolation_and_cancel(self) -> None:
        gate = asyncio.Event()
        self.stub_graph = _StubAssistantGraph(gate=gate)

        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]
        started = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs",
            json={
                "content": "Gợi ý hành lý đi biển",
                "language": "vi",
                "client_turn_id": "pg-turn-cancel-01",
            },
        )
        self.assertEqual(started.status_code, 202)
        run_id = started.json()["run_id"]

        # Switch to another user: poll, cancel, and start MUST return 404.
        self.subject = "assistant-other"
        self.assertEqual(
            (
                await self.client.get(f"/api/assistant-chat/sessions/{session_id}/runs/{run_id}")
            ).status_code,
            404,
        )
        self.assertEqual(
            (
                await self.client.post(
                    f"/api/assistant-chat/sessions/{session_id}/runs/{run_id}/cancel"
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            (
                await self.client.post(
                    f"/api/assistant-chat/sessions/{session_id}/runs",
                    json={
                        "content": "Hello",
                        "language": "vi",
                        "client_turn_id": "pg-turn-other-01",
                    },
                )
            ).status_code,
            404,
        )

        # Switch back to owner and cancel cleanly.
        self.subject = "assistant-owner"
        cancelled = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs/{run_id}/cancel"
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertEqual(cancelled.json()["status"], "cancelled")
        gate.set()

        async with self.test_sessionmaker() as db:
            user_row = (
                await db.execute(
                    select(MessageModel).where(
                        MessageModel.agent_session_id == UUID(session_id),
                        MessageModel.role == "user",
                    )
                )
            ).scalar_one()
            self.assertEqual((user_row.metadata_json or {}).get("run_status"), "cancelled")

    async def test_privacy_redaction_persists_placeholder_in_postgresql(self) -> None:
        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]

        # Pure health statement -> fully redacted, safe acknowledgement, model NOT called.
        pure_resp = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs",
            json={
                "content": "Tôi bị dị ứng hải sản nặng và huyết áp cao",
                "language": "vi",
                "client_turn_id": "pg-turn-priv-01",
            },
        )
        self.assertEqual(pure_resp.status_code, 202, pure_resp.text)
        pure_data = pure_resp.json()
        self.assertEqual(pure_data["status"], "completed")
        self.assertEqual(pure_data["user_message"]["content"], PRIVATE_INPUT_PLACEHOLDER)
        self.assertEqual(len(self.stub_graph.calls), 0)

        # Mixed statement -> health & email removed before DB and model.
        mixed_resp = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/runs",
            json={
                "content": (
                    "Tôi bị tiểu đường. Email secret@example.com. "
                    "Gợi ý chuẩn bị hành lý đi du lịch cuối tuần?"
                ),
                "language": "vi",
                "client_turn_id": "pg-turn-priv-02",
            },
        )
        self.assertEqual(mixed_resp.status_code, 202, mixed_resp.text)
        await self._poll_settled(session_id, mixed_resp.json()["run_id"])
        self.assertEqual(len(self.stub_graph.calls), 1)
        self.assertNotIn("tiểu đường", self.stub_graph.calls[0][0].content)
        self.assertNotIn("secret@example.com", self.stub_graph.calls[0][0].content)

        async with self.test_sessionmaker() as db:
            msgs = list(
                (
                    await db.execute(
                        select(MessageModel).where(
                            MessageModel.agent_session_id == UUID(session_id)
                        )
                    )
                )
                .scalars()
                .all()
            )
            all_db_text = " ".join(f"{m.content} {m.metadata_json}" for m in msgs)
            for forbidden in ("dị ứng hải sản", "huyết áp cao", "tiểu đường", "secret@example.com"):
                self.assertNotIn(forbidden, all_db_text)

    async def test_trip_choices_owner_filter_stable_pagination_and_selection_in_postgresql(
        self,
    ) -> None:
        now = datetime.now(UTC)
        t1_id, t2_id, t3_id = uuid4(), uuid4(), uuid4()
        other_trip_id, deleted_trip_id, expired_trip_id = uuid4(), uuid4(), uuid4()

        async with self.test_sessionmaker() as db:
            db.add_all(
                [
                    TripStateModel(
                        trip_id=t1_id,
                        user_id="assistant-owner",
                        destination_id="da-lat",
                        title="Đà Lạt 01",
                        start_date=date(2026, 12, 20),
                        end_date=date(2026, 12, 22),
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now - timedelta(hours=3),
                        updated_at=now - timedelta(minutes=10),
                        expires_at=now + timedelta(days=30),
                    ),
                    TripStateModel(
                        trip_id=t2_id,
                        user_id="assistant-owner",
                        destination_id="nha-trang",
                        title="Nha Trang 02",
                        start_date=date(2026, 12, 25),
                        end_date=date(2026, 12, 27),
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now - timedelta(hours=4),
                        updated_at=now - timedelta(minutes=20),
                        expires_at=now + timedelta(days=30),
                    ),
                    TripStateModel(
                        trip_id=t3_id,
                        user_id="assistant-owner",
                        destination_id="da-lat",
                        title="Đà Lạt 03",
                        start_date=date(2027, 1, 5),
                        end_date=date(2027, 1, 7),
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now - timedelta(hours=5),
                        updated_at=now - timedelta(minutes=30),
                        expires_at=now + timedelta(days=30),
                    ),
                    TripStateModel(
                        trip_id=other_trip_id,
                        user_id="assistant-other",
                        destination_id="da-lat",
                        title="Chuyến của user khác",
                        start_date=date(2026, 12, 20),
                        end_date=date(2026, 12, 22),
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now,
                        updated_at=now,
                        expires_at=now + timedelta(days=30),
                    ),
                    TripStateModel(
                        trip_id=deleted_trip_id,
                        user_id="assistant-owner",
                        destination_id="da-lat",
                        title="Chuyến đã xóa",
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now,
                        updated_at=now,
                        deleted_at=now,
                        expires_at=now + timedelta(days=30),
                    ),
                    TripStateModel(
                        trip_id=expired_trip_id,
                        user_id="assistant-owner",
                        destination_id="da-lat",
                        title="Chuyến hết hạn",
                        status="planned",
                        version=1,
                        state_json={},
                        created_at=now - timedelta(days=40),
                        updated_at=now - timedelta(days=40),
                        expires_at=now - timedelta(days=1),
                    ),
                ]
            )
            await db.commit()

        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]

        # Page 1 returns newest 2 active owned trips with cursor + selection_turn_id.
        p1_resp = await self.client.get(
            f"/api/assistant-chat/sessions/{session_id}/trip-choices",
            params={"limit": 2},
        )
        self.assertEqual(p1_resp.status_code, 200, p1_resp.text)
        p1 = p1_resp.json()
        self.assertEqual([item["trip_id"] for item in p1["items"]], [str(t1_id), str(t2_id)])
        self.assertIsNotNone(p1["cursor"])
        turn_id = p1["selection_turn_id"]

        # Insert a brand-new trip BEFORE requesting page 2 -> keyset pagination MUST stay stable!
        new_trip_id = uuid4()
        async with self.test_sessionmaker() as db:
            db.add(
                TripStateModel(
                    trip_id=new_trip_id,
                    user_id="assistant-owner",
                    destination_id="da-lat",
                    title="Đà Lạt mới chèn",
                    start_date=date(2027, 2, 1),
                    end_date=date(2027, 2, 3),
                    status="planned",
                    version=1,
                    state_json={},
                    created_at=now + timedelta(seconds=10),
                    updated_at=now + timedelta(seconds=10),
                    expires_at=now + timedelta(days=30),
                )
            )
            await db.commit()

        p2_resp = await self.client.get(
            f"/api/assistant-chat/sessions/{session_id}/trip-choices",
            params={"limit": 2, "cursor": p1["cursor"]},
        )
        self.assertEqual(p2_resp.status_code, 200, p2_resp.text)
        p2 = p2_resp.json()
        self.assertEqual([item["trip_id"] for item in p2["items"]], [str(t3_id)])
        self.assertIsNone(p2["cursor"])
        # Same selection turn continues across pages so user can pick from page 1 or page 2.
        self.assertEqual(p2["selection_turn_id"], turn_id)

        # Foreign owner cannot search or select on this session -> 404.
        self.subject = "assistant-other"
        self.assertEqual(
            (
                await self.client.get(f"/api/assistant-chat/sessions/{session_id}/trip-choices")
            ).status_code,
            404,
        )
        self.assertEqual(
            (
                await self.client.post(
                    f"/api/assistant-chat/sessions/{session_id}/trip-selection",
                    json={"selection_turn_id": turn_id, "trip_id": str(t3_id)},
                )
            ).status_code,
            404,
        )
        self.subject = "assistant-owner"

        # Owner cannot select foreign user's trip -> 409.
        foreign_pick = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/trip-selection",
            json={"selection_turn_id": turn_id, "trip_id": str(other_trip_id)},
        )
        self.assertEqual(foreign_pick.status_code, 409)

        # Owner selects valid trip from page 2 -> 200, session row stays unpinned!
        selected = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/trip-selection",
            json={"selection_turn_id": turn_id, "trip_id": str(t3_id)},
        )
        self.assertEqual(selected.status_code, 200, selected.text)
        sel_body = selected.json()
        self.assertEqual(sel_body["kind"], "assistant_chat")
        self.assertIsNone(sel_body["trip_id"])
        self.assertIsNone(sel_body["destination_id"])
        self.assertIsNone(sel_body["summary"])

        # Re-using consumed selection_turn_id -> 409.
        reused = await self.client.post(
            f"/api/assistant-chat/sessions/{session_id}/trip-selection",
            json={"selection_turn_id": turn_id, "trip_id": str(t1_id)},
        )
        self.assertEqual(reused.status_code, 409)

        # Verify DB row directly: trip_id and destination_id remain NULL!
        async with self.test_sessionmaker() as db:
            row = (
                await db.execute(
                    select(AgentSessionModel).where(
                        AgentSessionModel.agent_session_id == UUID(session_id)
                    )
                )
            ).scalar_one()
            self.assertIsNone(row.trip_id)
            self.assertIsNone(row.destination_id)
            self.assertIsNotNone(row.summary)
            self.assertIn(str(t3_id), row.summary or "")

    async def test_create_preview_persists_proposal_but_no_trip(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch

        from src.modules.trip.trip_dto import CandidatePreparationResult
        from tests.test_itinerary_proposal import _make_candidate

        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]
        candidate = _make_candidate(session_id=UUID(session_id))
        self.stub_graph.result = AssistantTurnResult(
            status="completed", outcome="planning", answer="Preparing"
        )
        intake = SimpleNamespace(kind="plan", state=None, spec=object(), question=None)
        prefix = "src.modules.assistant_chat.assistant_chat_service."
        with (
            patch(prefix + "run_plan_intake", AsyncMock(return_value=intake)),
            patch(prefix + "proposal_profile", return_value=candidate.profile),
            patch(prefix + "TripPlanningService") as planner,
        ):
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            start = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "Tạo chuyến mới", "client_turn_id": "preview-create-001"},
            )
            self.assertEqual(start.status_code, 202, start.text)
            settled = await self._poll_settled(session_id, start.json()["run_id"])
            self.assertEqual(settled["status"], "completed", settled)
            proposal = settled["assistant_message"]["itinerary_proposal"]
            self.assertEqual(proposal["status"], "awaiting_confirmation")
            async with self.test_sessionmaker() as db:
                self.assertEqual(len((await db.execute(select(TripStateModel))).scalars().all()), 0)
            cancel = await self.client.post(
                f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal['proposal_id']}/cancel"
            )
            self.assertEqual(cancel.status_code, 200, cancel.text)
            self.assertEqual(cancel.json()["status"], "cancelled")
            ac_mod.ASSISTANT_RUNS.clear()  # Simulate losing the worker run registry.
            replay = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "Tạo chuyến mới", "client_turn_id": "preview-create-001"},
            )
            self.assertEqual(replay.status_code, 202)
            planner.return_value.prepare_candidate.assert_awaited_once()

    async def test_preview_confirm_and_replay_create_exactly_one_trip(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch

        from src.modules.trip.trip_dto import CandidatePreparationResult
        from tests.test_itinerary_proposal import _make_candidate

        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]
        candidate = _make_candidate(session_id=UUID(session_id))
        self.stub_graph.result = AssistantTurnResult(
            status="completed", outcome="planning", answer="Preparing"
        )
        prefix = "src.modules.assistant_chat.assistant_chat_service."
        intake = SimpleNamespace(kind="plan", state=None, spec=object(), question=None)
        with (
            patch(prefix + "run_plan_intake", AsyncMock(return_value=intake)),
            patch(prefix + "proposal_profile", return_value=candidate.profile),
            patch(prefix + "TripPlanningService") as planner,
        ):
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            started = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "Tạo chuyến", "client_turn_id": "preview-confirm-001"},
            )
            self.assertEqual(started.status_code, 202, started.text)
            settled = await self._poll_settled(session_id, started.json()["run_id"])
            self.assertEqual(settled["status"], "completed", settled)
            proposal = settled["assistant_message"]["itinerary_proposal"]
            url = f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal['proposal_id']}/confirm"
            body = dict(
                revision=proposal["revision"],
                digest=proposal["digest"],
                idempotency_key="preview-save-once-001",
            )
            confirmed = await self.client.post(url, json=body)
            self.assertEqual(confirmed.status_code, 200, confirmed.text)
            replay = await self.client.post(url, json=body)
            self.assertEqual(replay.status_code, 200, replay.text)
            self.assertEqual(confirmed.json()["trip"]["trip_id"], replay.json()["trip"]["trip_id"])
            async with self.test_sessionmaker() as db:
                trips = (await db.execute(select(TripStateModel))).scalars().all()
                self.assertEqual(len(trips), 1)
                self.assertEqual(
                    trips[0].state_json["itinerary"]["itinerary"],
                    candidate.itinerary.model_dump(mode="json"),
                )
            planner.return_value.prepare_candidate.assert_awaited_once()

    async def test_update_preview_uses_selected_trip_snapshot_and_requires_confirm(self):
        from datetime import time
        from unittest.mock import AsyncMock, patch

        from src.modules.assistant_chat.assistant_chat_service import _dump_session_state
        from src.modules.trip.trip_dto import CandidatePreparationResult, ItineraryUpdateIntent
        from src.shared.trip_state_dto import TripState
        from tests.integration.test_itinerary_proposal_api import (
            _candidate,
            _itinerary,
            _profile,
            _slot,
        )

        session_id = (await self.client.post("/api/assistant-chat/sessions", json={})).json()[
            "agent_session_id"
        ]
        trip_id = uuid4()
        before = _itinerary(trip_id)
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as db:
            db.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=self.subject,
                    destination_id="da-lat",
                    version=1,
                    status="planned",
                    title="Chuyến cần sửa",
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=10),
                    state_json=TripState(
                        profile=_profile(), itinerary={"itinerary": before.model_dump(mode="json")}
                    ).model_dump(mode="json"),
                )
            )
            session = await db.get(AgentSessionModel, UUID(session_id))
            session.summary = _dump_session_state({"selected_trip": {"trip_id": str(trip_id)}})
            await db.commit()
        candidate = _candidate(
            session_id=UUID(session_id),
            operation="update",
            target_trip_id=trip_id,
            base_version=1,
            before_itinerary=before,
            slots=(
                _slot(),
                _slot(
                    slot_id="new-slot",
                    poi_id="da-lat:poi:thung-lung-tinh-yeu",
                    start_time=time(11),
                    end_time=time(12),
                ),
            ),
        )
        self.stub_graph.result = AssistantTurnResult(
            status="completed",
            outcome="itinerary_update",
            answer="Preparing",
            update_intent=ItineraryUpdateIntent(target_days=(1,)),
        )
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            start = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "Thêm điểm ngày 1", "client_turn_id": "update-selected-001"},
            )
            self.assertEqual(start.status_code, 202, start.text)
            await asyncio.wait_for(
                ac_mod.ASSISTANT_RUNS[UUID(start.json()["run_id"])].task, timeout=30
            )
            settled = await self._poll_settled(session_id, start.json()["run_id"])
            self.assertEqual(settled["status"], "completed", settled)
            proposal = settled["assistant_message"]["itinerary_proposal"]
            self.assertEqual(proposal["target_trip_id"], str(trip_id))
            self.assertEqual(proposal["base_version"], 1)
            request = planner.return_value.prepare_candidate.call_args.args[1]
            self.assertEqual((request.target_trip_id, request.target_days), (trip_id, (1,)))
            async with self.test_sessionmaker() as db:
                row = await db.get(TripStateModel, trip_id)
                self.assertEqual(row.version, 1)
                self.assertEqual(
                    row.state_json["itinerary"]["itinerary"], before.model_dump(mode="json")
                )
            # OK is still a separate answer, never a confirmation or a supersede.
            self.stub_graph.result = AssistantTurnResult(
                status="completed", outcome="thanks", answer="Dùng nút để xác nhận."
            )
            ok = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "OK", "client_turn_id": "update-social-001"},
            )
            await asyncio.wait_for(
                ac_mod.ASSISTANT_RUNS[UUID(ok.json()["run_id"])].task, timeout=30
            )
            await self._poll_settled(session_id, ok.json()["run_id"])
            current = await self.client.get(
                f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal['proposal_id']}"
            )
            self.assertEqual(current.json()["status"], "awaiting_confirmation")
            planner.return_value.prepare_candidate.assert_awaited_once()
            ac_mod.ASSISTANT_RUNS.clear()
            replay = await self.client.post(
                f"/api/assistant-chat/sessions/{session_id}/runs",
                json={"content": "Thêm điểm ngày 1", "client_turn_id": "update-selected-001"},
            )
            self.assertEqual(
                replay.json()["assistant_message"]["itinerary_proposal"]["proposal_id"],
                proposal["proposal_id"],
            )
            body = {
                "revision": proposal["revision"],
                "digest": proposal["digest"],
                "idempotency_key": "update-save-once-001",
            }
            url = f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal['proposal_id']}/confirm"
            saved = await self.client.post(url, json=body)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["version"], 2)
            replayed = await self.client.post(url, json=body)
            self.assertEqual(replayed.status_code, 200, replayed.text)
            self.assertEqual(replayed.json()["version"], 2)
