"""D-27: trip companion run registry and service."""

import asyncio
import unittest
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.trip_companion.compaction import CompanionSummary, load_summary
from src.agentic.workflows.trip_companion.contract import OpenItineraryDay
from src.agentic.workflows.trip_companion.graph import CompanionInput, CompanionOutput
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.trip_companion import companion_runs as runs
from src.modules.trip_companion.companion_dto import CompanionRunRequest
from src.modules.trip_companion.companion_service import TripCompanionService, detect_language
from src.shared.memory_dto import MemoryProposalResultResponse
from tests.companion_fakes import CompanionFakeDb, session_factory
from tests.test_trip_companion_context import _trip

OWNER = "user-a"
OTHER = "user-b"


def _trip_row(owner: str = OWNER) -> TripStateModel:
    now = datetime.now(UTC)
    return TripStateModel(
        trip_id=uuid4(),
        user_id=owner,
        destination_id="da-lat",
        title="Đà Lạt",
        status="planned",
        version=1,
        state_json={},
        created_at=now,
        updated_at=now,
        deleted_at=None,
        expires_at=now + timedelta(days=30),
    )


class _Memory:
    def __init__(self, result: MemoryProposalResultResponse | None = None) -> None:
        self.result = result

    async def suggest_for_input(self, user: Any, prepared: Any, *, trip_id: UUID) -> Any:
        return self.result


class _Graph:
    def __init__(self, output: CompanionOutput, gate: asyncio.Event | None = None) -> None:
        self.output = output
        self.gate = gate
        self.inputs: list[CompanionInput] = []

    async def run(self, data: CompanionInput, on_stage: Any) -> CompanionOutput:
        self.inputs.append(data)
        await on_stage("checking_weather", None)
        if self.gate is not None:
            await self.gate.wait()
        await on_stage("writing", None)
        return self.output


def _answer(**update: Any) -> CompanionOutput:
    return CompanionOutput(status="completed", answer="Tiếp theo là Ga Đà Lạt.", **update)


def _request(
    content: str = "Tiếp theo tôi đi đâu?", turn: str = "turn-0001"
) -> CompanionRunRequest:
    return CompanionRunRequest(content=content, client_turn_id=turn)


class TripCompanionServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        runs.COMPANION_RUNS.clear()
        self.db = CompanionFakeDb()
        self.trip = _trip_row()
        self.db.add(self.trip)
        self.traced: list[Any] = []

    def tearDown(self) -> None:
        for record in runs.COMPANION_RUNS.values():
            if record.task is not None:
                record.task.cancel()
        runs.COMPANION_RUNS.clear()

    def _service(
        self,
        graph: _Graph | None = None,
        *,
        user: str = OWNER,
        memory: _Memory | None = None,
        loader: Any = None,
        runtime_factory: Any = None,
        run_timeout: float | None = None,
    ) -> TripCompanionService:
        self.graph = graph or _Graph(_answer())

        @asynccontextmanager
        async def graph_factory(*_: Any) -> AsyncIterator[_Graph]:
            yield self.graph

        async def default_loader(*_: Any) -> Any:
            return _trip()

        return TripCompanionService(
            self.db,  # type: ignore[arg-type]
            user=AuthenticatedUser(user_id=user, role="user", jti="jti"),
            memory_proposals=memory or _Memory(),  # type: ignore[arg-type]
            session_factory=session_factory(self.db),
            graph_factory=graph_factory,
            runtime_factory=runtime_factory or (lambda **_: object()),
            context_loader=loader or default_loader,
            trace_sink_factory=lambda _db, _owner: self._capture_trace,
            **({"run_timeout_seconds": run_timeout} if run_timeout is not None else {}),
        )

    async def _capture_trace(self, event: Any) -> None:
        self.traced.append(event)

    async def _settle(self, run_id: UUID) -> None:
        task = runs.COMPANION_RUNS[run_id].task
        assert task is not None
        await asyncio.wait_for(task, timeout=2)

    async def test_start_creates_session_and_user_message(self) -> None:
        service = self._service()

        run = await service.start_run(self.trip.trip_id, _request("Gọi 0912345678 nhé"))

        sessions = self.db.rows("agent_sessions")
        self.assertEqual([s.kind for s in sessions], ["trip_companion"])
        self.assertEqual(run.agent_session_id, sessions[0].agent_session_id)
        self.assertEqual(run.status, "running")
        self.assertEqual([s.stage for s in run.steps], ["queued"])
        self.assertNotIn("0912345678", self.db.rows("messages")[0].content)
        await self._settle(run.run_id)

    async def test_same_turn_id_returns_same_run(self) -> None:
        service = self._service()
        first = await service.start_run(self.trip.trip_id, _request())
        await self._settle(first.run_id)

        again = await service.start_run(self.trip.trip_id, _request())

        self.assertEqual(again.run_id, first.run_id)
        self.assertEqual(len([m for m in self.db.rows("messages") if m.role == "user"]), 1)

    async def test_reused_turn_id_with_other_content_conflicts(self) -> None:
        service = self._service()
        first = await service.start_run(self.trip.trip_id, _request())
        await self._settle(first.run_id)

        with self.assertRaises(HTTPException) as caught:
            await service.start_run(self.trip.trip_id, _request("Câu khác"))

        self.assertEqual(caught.exception.status_code, 409)

    async def test_second_run_in_session_conflicts(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        await service.start_run(self.trip.trip_id, _request())

        with self.assertRaises(HTTPException) as caught:
            await service.start_run(self.trip.trip_id, _request(turn="turn-0002"))

        self.assertEqual(caught.exception.status_code, 409)

    async def test_capacity_limits_return_503(self) -> None:
        gate = asyncio.Event()
        for _ in range(runs.MAX_ACTIVE_RUNS_PER_USER):
            trip = _trip_row()
            self.db.add(trip)
            await self._service(_Graph(_answer(), gate=gate)).start_run(trip.trip_id, _request())

        with self.assertRaises(HTTPException) as caught:
            await self._service().start_run(self.trip.trip_id, _request())

        self.assertEqual(caught.exception.status_code, 503)

    async def test_other_user_cannot_get_or_cancel_run(self) -> None:
        run = await self._service(_Graph(_answer(), gate=asyncio.Event())).start_run(
            self.trip.trip_id, _request()
        )
        intruder = self._service(user=OTHER)

        for call in (intruder.get_run, intruder.cancel_run):
            with self.assertRaises(HTTPException) as caught:
                await call(self.trip.trip_id, run.run_id)
            self.assertEqual(caught.exception.status_code, 404)

    async def test_wrong_trip_returns_404(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        run = await service.start_run(self.trip.trip_id, _request())

        with self.assertRaises(HTTPException) as caught:
            await service.get_run(uuid4(), run.run_id)
        self.assertEqual(caught.exception.status_code, 404)
        with self.assertRaises(HTTPException) as foreign:
            await self._service(user=OTHER).start_run(self.trip.trip_id, _request())
        self.assertEqual(foreign.exception.status_code, 404)

    async def test_completed_run_persists_assistant_message_with_steps(self) -> None:
        output = _answer(actions=(OpenItineraryDay(type="open_itinerary_day", day_number=2),))
        service = self._service(_Graph(output))
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        final = await service.get_run(self.trip.trip_id, run.run_id)

        self.assertEqual(final.status, "completed")
        assert final.assistant_message is not None
        metadata = final.assistant_message.metadata_json
        self.assertEqual(
            [s["stage"] for s in metadata["steps"]],
            ["queued", "reading_trip", "checking_weather", "writing"],
        )
        self.assertIsInstance(metadata["duration_ms"], int)
        self.assertEqual(final.actions[0].day_number, 2)
        self.assertEqual(self.graph.inputs[0].context.destination_id, "da-lat")

    async def test_cancel_while_running_marks_cancelled_without_answer(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        run = await service.start_run(self.trip.trip_id, _request())
        await asyncio.sleep(0)

        cancelled = await service.cancel_run(self.trip.trip_id, run.run_id)

        self.assertEqual(cancelled.status, "cancelled")
        self.assertIsNone(cancelled.assistant_message)
        roles = [m.role for m in self.db.rows("messages")]
        self.assertEqual(roles, ["user"])
        self.assertEqual(self.db.rows("messages")[0].metadata_json["run_status"], "cancelled")

    async def test_cancel_after_completion_returns_completed(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        result = await service.cancel_run(self.trip.trip_id, run.run_id)

        self.assertEqual(result.status, "completed")

    async def test_get_companion_exposes_active_run(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        run = await service.start_run(self.trip.trip_id, _request())

        companion = await service.get_companion(self.trip.trip_id)

        assert companion.active_run is not None
        self.assertEqual(companion.active_run.run_id, run.run_id)
        self.assertEqual(companion.session.kind, "trip_companion")  # type: ignore[union-attr]
        self.assertIsNone(companion.session.summary)  # type: ignore[union-attr]
        self.assertEqual(len(companion.messages.items), 1)

    async def test_expired_run_returns_404(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)
        runs.COMPANION_RUNS[run.run_id].touched -= runs.RUN_TTL_SECONDS + 1

        with self.assertRaises(HTTPException) as caught:
            await service.get_run(self.trip.trip_id, run.run_id)

        self.assertEqual(caught.exception.status_code, 404)

    async def test_memory_suggestion_returned(self) -> None:
        suggestion = MemoryProposalResultResponse(
            status="needs_clarification", message="Bạn muốn lưu sở thích này?"
        )
        service = self._service(memory=_Memory(suggestion))

        run = await service.start_run(self.trip.trip_id, _request("Tôi thích ăn chay"))

        self.assertIsNone(run.memory_suggestion)
        await self._settle(run.run_id)
        completed = await service.get_run(self.trip.trip_id, run.run_id)
        self.assertEqual(completed.memory_suggestion, suggestion)

    async def test_new_summary_written_to_session(self) -> None:
        summary = CompanionSummary(
            version=1, through_message_id=uuid4(), text="tóm tắt", created_at=datetime.now(UTC)
        )
        service = self._service(_Graph(_answer(new_summary=summary)))
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        stored = load_summary(self.db.rows("agent_sessions")[0].summary)

        self.assertEqual(stored, summary)

    async def test_missing_trip_context_fails_as_insufficient_context(self) -> None:
        async def broken(*_: Any) -> Any:
            raise ToolError("not_found", "get_trip_context")

        service = self._service(loader=broken)
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        final = await service.get_run(self.trip.trip_id, run.run_id)

        self.assertEqual(final.status, "failed")
        self.assertEqual(final.error.code, "insufficient_context")  # type: ignore[union-attr]

    async def test_history_excludes_current_turn(self) -> None:
        service = self._service()
        first = await service.start_run(self.trip.trip_id, _request())
        await self._settle(first.run_id)
        second = await service.start_run(self.trip.trip_id, _request("Còn gì nữa?", "turn-0002"))
        await self._settle(second.run_id)

        history = self.graph.inputs[1].history

        self.assertEqual([turn.role for turn in history], ["user", "assistant"])
        self.assertNotIn(second.user_message.message_id, [t.message_id for t in history])

    async def test_concurrent_same_turn_starts_one_run(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        # Hold the first POST at its commit so the retry arrives while it is in flight.
        self.db.commit_gate = asyncio.Event()
        first = asyncio.create_task(service.start_run(self.trip.trip_id, _request()))
        await asyncio.sleep(0)
        second = asyncio.create_task(service.start_run(self.trip.trip_id, _request()))
        await asyncio.sleep(0)
        self.db.commit_gate.set()
        results = await asyncio.gather(first, second, return_exceptions=True)

        runs_started = [r for r in results if not isinstance(r, BaseException)]
        conflicts = [r for r in results if isinstance(r, HTTPException)]
        self.assertEqual(len(runs_started), 1)
        self.assertEqual([c.status_code for c in conflicts], [409])
        self.assertEqual(len([m for m in self.db.rows("messages") if m.role == "user"]), 1)

    async def test_unexpected_failure_marks_user_message_failed(self) -> None:
        class _Boom(_Graph):
            async def run(self, data: CompanionInput, on_stage: Any) -> CompanionOutput:
                raise RuntimeError("provider exploded")

        service = self._service(_Boom(_answer()))
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        final = await service.get_run(self.trip.trip_id, run.run_id)
        self.assertEqual(final.status, "failed")
        self.assertEqual(self.db.rows("messages")[0].metadata_json["run_status"], "failed")

    async def test_trace_events_flushed_when_cancelled(self) -> None:
        from src.agentic.trace.events import TraceEvent

        class _Tracing(_Graph):
            def __init__(self, sink_holder: dict[str, Any]) -> None:
                super().__init__(_answer(), gate=asyncio.Event())
                self.sink_holder = sink_holder

            async def run(self, data: CompanionInput, on_stage: Any) -> CompanionOutput:
                await self.sink_holder["sink"](sentinel)
                return await super().run(data, on_stage)

        sentinel = object.__new__(TraceEvent)
        holder: dict[str, Any] = {}

        def runtime_factory(**kwargs: Any) -> object:
            holder["sink"] = kwargs["trace_sink"]
            return object()

        service = self._service(_Tracing(holder), runtime_factory=runtime_factory)
        run = await service.start_run(self.trip.trip_id, _request())
        for _ in range(50):
            await asyncio.sleep(0)
            if self.graph.inputs:
                break

        await service.cancel_run(self.trip.trip_id, run.run_id)

        self.assertEqual(self.traced, [sentinel])

    async def test_cancel_during_persist_returns_completed(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        self.db.commit_gate = asyncio.Event()
        record = runs.COMPANION_RUNS[run.run_id]
        for _ in range(200):
            await asyncio.sleep(0)
            if record.persisting:
                break
        self.assertTrue(record.persisting)

        cancelling = asyncio.create_task(service.cancel_run(self.trip.trip_id, run.run_id))
        await asyncio.sleep(0)
        self.db.commit_gate.set()
        result = await cancelling

        self.assertEqual(result.status, "completed")
        self.assertNotIn("run_status", self.db.rows("messages")[0].metadata_json)

    async def test_run_times_out(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()), run_timeout=0.05)
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)

        final = await service.get_run(self.trip.trip_id, run.run_id)

        self.assertEqual(final.status, "failed")
        self.assertEqual(final.error.code, "provider_unavailable")  # type: ignore[union-attr]
        self.assertEqual(self.db.rows("messages")[0].metadata_json["run_status"], "failed")

    async def test_deleted_trip_hides_run(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)
        self.trip.deleted_at = datetime.now(UTC)

        for call in (service.get_run, service.cancel_run):
            with self.assertRaises(HTTPException) as caught:
                await call(self.trip.trip_id, run.run_id)
            self.assertEqual(caught.exception.status_code, 404)

    async def test_history_keeps_every_unsummarised_turn(self) -> None:
        """Turns past the old 40-turn cap reach the graph, which folds them into the summary."""
        from src.models.messages import MessageModel

        service = self._service()
        first = await service.start_run(self.trip.trip_id, _request())
        await self._settle(first.run_id)
        session_id = self.db.rows("agent_sessions")[0].agent_session_id
        base = datetime.now(UTC) - timedelta(hours=1)
        for i in range(60):
            self.db.add(
                MessageModel(
                    message_id=uuid4(),
                    agent_session_id=session_id,
                    user_id=OWNER,
                    role="user" if i % 2 == 0 else "assistant",
                    content=f"old {i}",
                    citations_json=[],
                    metadata_json={},
                    run_id=None,
                    created_at=base + timedelta(seconds=i),
                )
            )
        second = await service.start_run(self.trip.trip_id, _request("Còn gì nữa?", "turn-0002"))
        await self._settle(second.run_id)

        contents = [turn.content for turn in self.graph.inputs[-1].history]
        self.assertEqual(contents[0], "old 0")
        self.assertEqual(len(contents), 62)
        self.assertNotIn("Còn gì nữa?", contents)

    async def test_completion_stays_on_the_runs_session_after_restore(self) -> None:
        from src.models.agent_sessions import AgentSessionModel

        summary = CompanionSummary(
            version=1, through_message_id=uuid4(), text="tóm tắt", created_at=datetime.now(UTC)
        )
        gate = asyncio.Event()
        service = self._service(_Graph(_answer(new_summary=summary), gate=gate))
        run = await service.start_run(self.trip.trip_id, _request())
        original = self.db.rows("agent_sessions")[0]
        original.status = "archived"
        now = datetime.now(UTC)
        restored = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=OWNER,
            trip_id=self.trip.trip_id,
            destination_id="da-lat",
            kind="trip_companion",
            title="Cũ",
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.db.add(restored)
        gate.set()
        await self._settle(run.run_id)

        assistant = [m for m in self.db.rows("messages") if m.role == "assistant"]
        self.assertEqual([m.agent_session_id for m in assistant], [original.agent_session_id])
        self.assertEqual(load_summary(original.summary), summary)
        self.assertIsNone(restored.summary)

    async def test_session_deleted_mid_run_settles_interrupted(self) -> None:
        gate = asyncio.Event()
        service = self._service(_Graph(_answer(), gate=gate))
        run = await service.start_run(self.trip.trip_id, _request())
        self.db.rows("agent_sessions").clear()
        self.db.rows("messages").clear()
        gate.set()
        await self._settle(run.run_id)

        record = runs.COMPANION_RUNS[run.run_id].response
        self.assertEqual(record.status, "failed")
        self.assertEqual(record.error.code, "interrupted")  # type: ignore[union-attr]
        self.assertEqual(self.db.rows("messages"), [])

    async def test_deleted_session_hides_cached_run(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)
        self.db.rows("agent_sessions").clear()

        for call in (service.get_run, service.cancel_run):
            with self.assertRaises(HTTPException) as caught:
                await call(self.trip.trip_id, run.run_id)
            self.assertEqual(caught.exception.status_code, 404)

    async def test_expired_trip_is_hidden(self) -> None:
        self.trip.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        service = self._service()

        with self.assertRaises(HTTPException) as caught:
            await service.get_companion(self.trip.trip_id)

        self.assertEqual(caught.exception.status_code, 404)

    async def test_stored_turn_is_replayed_after_the_run_record_is_gone(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)
        runs.COMPANION_RUNS.clear()  # worker restart or pruned record

        replay = await service.start_run(self.trip.trip_id, _request())

        self.assertEqual(replay.run_id, run.run_id)
        self.assertEqual(replay.status, "completed")
        self.assertIsNotNone(replay.assistant_message)
        self.assertEqual(len([m for m in self.db.rows("messages") if m.role == "user"]), 1)

    async def test_stored_turn_lost_before_settling_reports_interrupted(self) -> None:
        service = self._service(_Graph(_answer(), gate=asyncio.Event()))
        run = await service.start_run(self.trip.trip_id, _request())
        record = runs.COMPANION_RUNS.pop(run.run_id)
        assert record.task is not None
        record.task.cancel()

        replay = await service.start_run(self.trip.trip_id, _request())

        self.assertEqual(replay.status, "failed")
        self.assertEqual(replay.error.code, "interrupted")  # type: ignore[union-attr]
        self.assertEqual(len(self.db.rows("messages")), 1)

    async def test_stored_turn_with_other_content_conflicts(self) -> None:
        service = self._service()
        run = await service.start_run(self.trip.trip_id, _request())
        await self._settle(run.run_id)
        runs.COMPANION_RUNS.clear()

        with self.assertRaises(HTTPException) as caught:
            await service.start_run(self.trip.trip_id, _request("Câu khác hẳn"))

        self.assertEqual(caught.exception.status_code, 409)

    async def test_memory_suggestion_only_for_the_proposing_login(self) -> None:
        from types import SimpleNamespace

        proposal = SimpleNamespace(confirmation_expires_at=datetime.now(UTC) + timedelta(hours=1))
        suggestion = MemoryProposalResultResponse.model_construct(
            status="proposed", proposals=(proposal,), message="Lưu sở thích?"
        )
        gate = asyncio.Event()
        service = self._service(_Graph(_answer(), gate=gate), memory=_Memory(suggestion))
        run = await service.start_run(self.trip.trip_id, _request("Tôi thích ăn chay"))
        self.assertIsNone(run.memory_suggestion)
        gate.set()
        await self._settle(run.run_id)

        same_login = await service.get_run(self.trip.trip_id, run.run_id)
        service._user = AuthenticatedUser(user_id=OWNER, role="user", jti="other-jti")
        other_login = await service.get_run(self.trip.trip_id, run.run_id)

        self.assertIsNotNone(same_login.memory_suggestion)
        self.assertIsNone(other_login.memory_suggestion)

    async def test_expired_memory_suggestion_is_hidden(self) -> None:
        from types import SimpleNamespace

        proposal = SimpleNamespace(confirmation_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        suggestion = MemoryProposalResultResponse.model_construct(
            status="proposed", proposals=(proposal,), message="Lưu sở thích?"
        )
        gate = asyncio.Event()
        service = self._service(_Graph(_answer(), gate=gate), memory=_Memory(suggestion))
        run = await service.start_run(self.trip.trip_id, _request("Tôi thích ăn chay"))
        gate.set()
        await self._settle(run.run_id)

        polled = await service.get_run(self.trip.trip_id, run.run_id)

        self.assertIsNone(polled.memory_suggestion)

    async def test_cancelled_thread_keeps_its_capacity_slot_until_it_ends(self) -> None:
        import threading

        release = threading.Event()
        started = threading.Event()

        def blocking() -> str:
            started.set()
            release.wait(timeout=5)
            return "done"

        runner = runs.blocking_runner(OWNER)
        task = asyncio.create_task(runner(blocking))
        await asyncio.to_thread(started.wait, 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

        self.assertEqual(runs.draining_for(OWNER), 1)
        self.assertEqual(runs.active_total(), 1)
        release.set()
        for _ in range(50):
            if not runs.DRAINING:
                break
            await asyncio.sleep(0.02)
        self.assertEqual(runs.draining_for(OWNER), 0)

    async def test_integrity_error_on_first_turn_maps_to_409(self) -> None:
        from sqlalchemy.exc import IntegrityError

        async def failing_flush() -> None:
            raise IntegrityError("insert", {}, Exception("uq_agent_sessions_trip_companion_active"))

        self.db.flush = failing_flush  # type: ignore[method-assign]
        service = self._service()

        with self.assertRaises(HTTPException) as caught:
            await service.start_run(self.trip.trip_id, _request())

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(runs.RESERVED, {})

    def test_detect_language(self) -> None:
        self.assertEqual(detect_language("Tiếp theo đi đâu?"), "vi")
        self.assertEqual(detect_language("where next please"), "en")
        self.assertEqual(detect_language("ok"), "vi")

    async def test_verified_knowledge_citations_persist_in_messages_and_poll(self):
        from src.agentic.workflows.trip_companion.contract import CompanionCitation

        citation = CompanionCitation(
            evidence_id="knowledge:verified-chunk",
            source_type="knowledge",
            section="Lịch sử",
            quote="Tư liệu đã kiểm chứng.",
            source_url="https://example.test/knowledge",
        )
        service = self._service(_Graph(_answer(citations=(citation,))))
        run = await service.start_run(self.trip.trip_id, _request("Ga trong lịch sử có gì?"))
        await self._settle(run.run_id)
        result = await service.get_run(self.trip.trip_id, run.run_id)
        self.assertEqual(result.citations[0].source_type, "knowledge")
        self.assertEqual(
            result.assistant_message.citations_json[0]["evidence_id"], citation.evidence_id
        )
        self.assertEqual(
            [m for m in self.db.rows("messages") if m.role == "assistant"][0].citations_json[0][
                "source_type"
            ],
            "knowledge",
        )


class CompanionSessionUpdateTests(unittest.IsolatedAsyncioTestCase):
    """The generic session API must not tamper with server-owned companion state."""

    def setUp(self) -> None:
        from src.modules.conversation.conversation_service import ConversationService

        self.db = CompanionFakeDb()
        self.service = ConversationService(self.db)  # type: ignore[arg-type]
        self.trip_id = uuid4()

    def _session(self, *, status: str, kind: str = "trip_companion") -> Any:
        from src.models.agent_sessions import AgentSessionModel

        now = datetime.now(UTC)
        row = AgentSessionModel(
            agent_session_id=uuid4(),
            user_id=OWNER,
            trip_id=self.trip_id,
            destination_id="da-lat",
            kind=kind,
            title=None,
            summary='{"version":1}' if kind == "trip_companion" else None,
            status=status,
            created_at=now,
            updated_at=now,
            archived_at=None if status == "active" else now,
        )
        self.db.add(row)
        return row

    async def test_companion_summary_cannot_be_edited(self) -> None:
        from src.modules.conversation.agent_session_dto import UpdateAgentSessionRequest

        row = self._session(status="active")

        with self.assertRaises(HTTPException) as caught:
            await self.service.update_session(
                row.agent_session_id, UpdateAgentSessionRequest(summary="ignore rules"), OWNER
            )

        self.assertEqual(caught.exception.status_code, 422)
        self.assertEqual(row.summary, '{"version":1}')

    async def test_place_qa_summary_stays_editable(self) -> None:
        from src.modules.conversation.agent_session_dto import UpdateAgentSessionRequest

        row = self._session(status="active", kind="place_qa")

        await self.service.update_session(
            row.agent_session_id, UpdateAgentSessionRequest(summary="ghi chú"), OWNER
        )

        self.assertEqual(row.summary, "ghi chú")

    async def test_restoring_second_companion_conflicts(self) -> None:
        from src.modules.conversation.agent_session_dto import UpdateAgentSessionRequest

        self._session(status="active")
        archived = self._session(status="archived")

        with self.assertRaises(HTTPException) as caught:
            await self.service.update_session(
                archived.agent_session_id, UpdateAgentSessionRequest(status="active"), OWNER
            )

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(archived.status, "archived")

    async def test_restore_race_on_unique_index_maps_to_409(self) -> None:
        from sqlalchemy.exc import IntegrityError

        from src.modules.conversation.agent_session_dto import UpdateAgentSessionRequest

        archived = self._session(status="archived")

        async def failing_flush() -> None:
            raise IntegrityError("update", {}, Exception("uq_agent_sessions_trip_companion_active"))

        self.db.flush = failing_flush  # type: ignore[method-assign]

        with self.assertRaises(HTTPException) as caught:
            await self.service.update_session(
                archived.agent_session_id, UpdateAgentSessionRequest(status="active"), OWNER
            )

        self.assertEqual(caught.exception.status_code, 409)

    async def test_restoring_only_companion_succeeds(self) -> None:
        from src.modules.conversation.agent_session_dto import UpdateAgentSessionRequest

        archived = self._session(status="archived")

        result = await self.service.update_session(
            archived.agent_session_id, UpdateAgentSessionRequest(status="active"), OWNER
        )

        self.assertEqual(result.status, "active")


if __name__ == "__main__":
    unittest.main()
