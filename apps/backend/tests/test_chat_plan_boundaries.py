import asyncio
import os
import unittest
from collections.abc import Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.contract import Output, StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.shared.contract import ToolError
from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.trace.event_recorder import TraceSink
from src.agentic.workflows.plan_chat.contract import PlanChatOutcome, PlanDraft, PlanIntakeState
from src.agentic.workflows.planning.contract import PlannerDraft
from src.agentic.workflows.planning.graph import get_planner_resources
from src.app import app as production_app
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.conversation.conversation_service import ConversationService
from src.modules.conversation.message_dto import MessageResponse
from src.modules.narration import chat_plan_job_manager, narration_service
from src.modules.narration.narration_dto import (
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
    PlanBoardCardDTO,
    PlanProposalDTO,
    PlanProposalSpecDTO,
)
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from tests.integration.test_rc_linked_api import ControlledPlanningModel, unavailable_provider
from tests.narration_http_server import create_test_app


def _proposal() -> PlanProposalDTO:
    start = datetime.now(UTC).date() + timedelta(days=14)
    return PlanProposalDTO(
        proposal_id=uuid4(),
        status="awaiting_approval",
        plan_count=2,
        plans=tuple(
            PlanProposalSpecDTO(
                plan_index=index,
                destination_id="da-lat",
                destination_name="Da Lat",
                start_date=start,
                end_date=start,
                adults=2,
                budget_total_vnd=5_000_000,
                lodging_mode="none",
                transport="motorbike",
            )
            for index in (1, 2)
        ),
    )


class ChatPlanPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_replaces_snapshot_preview_from_current_itinerary(self) -> None:
        now = datetime.now(UTC)
        card = PlanBoardCardDTO(
            trip_id=uuid4(), destination_id="da-lat", status="draft", created_at=now
        )
        messages = [
            MessageResponse(
                message_id=uuid4(),
                agent_session_id=uuid4(),
                role="assistant",
                content="Draft created.",
                created_at=now,
                created_plans=(card,),
            )
        ]
        day = {
            "day_number": 1,
            "date": now.date().isoformat(),
            "slots": [
                {
                    "slot_id": f"slot-{index}",
                    "poi_id": "da-lat:poi:001",
                    "poi_name": f"Stop {index}",
                    "destination_id": "da-lat",
                    "slot_role": "lodging_checkout" if index == 0 else "activity",
                    "start_time": "10:00:00",
                    "end_time": "11:00:00",
                }
                for index in range(6)
            ],
        }
        trip = TripStateModel(
            trip_id=card.trip_id,
            destination_id=card.destination_id,
            status="planned",
            created_at=now,
            state_json={
                "itinerary": {"itinerary": {"destination_id": "da-lat", "days": [day]}},
                "completed_slot_ids": ["slot-2"],
            },
        )
        database = AsyncMock()
        database.scalars.return_value = [trip]
        service = ConversationService(database)

        await service._hydrate_created_plans(messages, "owner")

        hydrated = messages[0].created_plans[0]
        self.assertEqual((hydrated.day_count, hydrated.stop_count), (1, 5))
        self.assertEqual(
            [stop.slot_id for stop in hydrated.preview_stops], [f"slot-{i}" for i in range(1, 5)]
        )
        self.assertEqual(
            [stop.completed for stop in hydrated.preview_stops], [False, True, False, False]
        )
        self.assertEqual(
            messages[0].metadata_json["created_plans"], [hydrated.model_dump(mode="json")]
        )

        database.scalars.return_value = []
        await service._hydrate_created_plans(messages, "owner")
        unavailable = messages[0].created_plans[0]
        self.assertTrue(unavailable.is_deleted)
        self.assertEqual(
            (unavailable.day_count, unavailable.stop_count, unavailable.preview_stops),
            (None, None, ()),
        )


class ChatPlanTimingTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_ttl_and_heartbeat_boundaries(self) -> None:
        for planning in (False, True):
            with self.subTest(planning=planning):
                proposal = _proposal()
                run_id = uuid4()
                session_id = uuid4() if planning else None
                record = narration_service.NarrationRun(
                    "owner",
                    "da-lat",
                    session_id,
                    NarrationRunResponse(run_id=run_id, destination_id="da-lat", status="running"),
                    "fingerprint",
                    None,
                    general_chat=planning,
                    touched=0,
                )
                body = NarrationRequest(
                    destination_id="da-lat",
                    question="A synthetic chat turn",
                    agent_session_id=session_id,
                    intent="auto" if planning else "knowledge",
                    action="approve_plan" if planning else None,
                    proposal_id=proposal.proposal_id if planning else None,
                )
                database = AsyncMock()
                clock = Mock(return_value=10.0)
                timeouts: list[tuple[int, asyncio.Timeout]] = []
                actual_timeout = asyncio.timeout

                def timeout(delay: int) -> asyncio.Timeout:
                    scope = actual_timeout(delay)
                    timeouts.append((delay, scope))
                    return scope

                @asynccontextmanager
                async def session():
                    yield database

                async def narrate(service, _body, owner, *, on_progress):
                    await on_progress("resolving")
                    self.assertEqual((record.touched, record.ttl), (10.0, 900))
                    if planning:
                        clock.return_value = 15.0
                        await on_progress("planning_itinerary")
                        self.assertEqual(record.touched, 15.0)
                        self.assertIsNotNone(timeouts[0][1].when())
                    self.assertEqual(record.ttl, 900)
                    clock.return_value = record.touched + record.ttl
                    self.assertEqual(
                        (await service.get_run(run_id, owner, "da-lat")).status, "running"
                    )
                    clock.return_value += 0.001
                    with self.assertRaises(HTTPException) as expired:
                        await service.get_run(run_id, owner, "da-lat")
                    self.assertEqual(expired.exception.status_code, 404)
                    return NarrationResponse(
                        run_id=run_id,
                        destination_id="da-lat",
                        language="en",
                        status="completed",
                        answer="Done",
                        citations=(),
                        insufficient_evidence=False,
                        retryable=False,
                        progress=(),
                    )

                with (
                    patch.dict(narration_service.NARRATION_RUNS, {run_id: record}),
                    patch.object(narration_service, "monotonic", new=clock),
                    patch.object(narration_service, "get_sessionmaker", return_value=session),
                    patch.object(narration_service.asyncio, "timeout", side_effect=timeout),
                    patch.object(
                        narration_service.NarrationService, "_session", new_callable=AsyncMock
                    ),
                    patch.object(narration_service.NarrationService, "narrate", new=narrate),
                ):
                    await narration_service.NarrationService._execute_run(record, body)

                self.assertEqual(record.response.status, "completed")
                self.assertEqual([delay for delay, _scope in timeouts], [180])

    async def test_job_timeout_and_terminal_retention_are_independent(self) -> None:
        entered = asyncio.Event()

        async def execute(*_arguments):
            entered.set()
            await asyncio.Event().wait()

        @asynccontextmanager
        async def session():
            yield AsyncMock()

        manager = chat_plan_job_manager.ChatPlanJobManager(plan_executor=execute)
        proposal = _proposal()
        reserved = manager.reserve("owner", uuid4(), proposal, "en")
        with (
            patch.object(chat_plan_job_manager, "_EXECUTION_TIMEOUT_SECONDS", 0.01),
            patch.object(manager, "_persist_delivery", return_value=uuid4()),
        ):
            manager.start(reserved.job_id, proposal, uuid4(), session)
            async with asyncio.timeout(5):
                await entered.wait()
                while (job := manager.get("owner", reserved.job_id)).status == "running":
                    await asyncio.sleep(0)
        self.assertEqual(job.status, "failed")
        self.assertEqual(job.failed_count, proposal.plan_count)
        self.assertIn("timed out", job.summary_answer or "")
        with patch.object(
            chat_plan_job_manager,
            "monotonic",
            return_value=chat_plan_job_manager.monotonic() + 1201,
        ):
            with self.assertRaises(HTTPException) as expired:
                manager.get("owner", reserved.job_id)
        self.assertEqual(expired.exception.status_code, 404)


class _ObservedPlanningModel(ControlledPlanningModel):
    def __init__(self, destination_id: str, *, fail_planning: bool = False) -> None:
        super().__init__(destination_id)
        self.fail_planning = fail_planning
        self.calls: list[type[BaseModel]] = []

    def structured(self, schema: type[Output]) -> StructuredRunnable:
        delegate = super().structured(schema)

        async def invoke(messages: Sequence[BaseMessage]) -> dict[str, object] | BaseModel:
            self.calls.append(schema)
            if self.fail_planning and schema is PlannerDraft:
                raise ToolError("unavailable", "model", retryable=True)
            return await delegate.ainvoke(messages)

        return RunnableLambda(invoke)


class ChatPlanDeliveryBoundaryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        app = create_test_app(live=False)
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        )
        login = await self.client.post(
            "/api/auth/login",
            json={"email": "traveler@example.test", "password": "synthetic-password-123"},
        )
        self.assertEqual(login.status_code, 200)
        self.client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        self.factory = app.state.integration_state["factory"]
        self.owner = app.state.integration_state["owner_ids"][0]
        self.planning_session = None
        self.model = _ObservedPlanningModel("da-lat")

        def planning_runtime(*, context, session, trace_sink, purpose):
            self.planning_session = session
            return self.model.runtime(context=context, session=session, trace_sink=trace_sink)

        get_planner_resources.cache_clear()
        self.addCleanup(get_planner_resources.cache_clear)
        self.enterContext(
            patch("src.modules.trip.trip_planning_service.create_agent_runtime", planning_runtime)
        )
        self.enterContext(patch.object(ProviderHttpClient, "request", unavailable_provider))
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": ""}))

    async def seed(self):
        session = await self.client.post("/api/agent-sessions", json={"destination_id": "da-lat"})
        self.assertEqual(session.status_code, 201)
        session_id = UUID(session.json()["agent_session_id"])
        proposal = _proposal()
        proposal = proposal.model_copy(update={"plan_count": 1, "plans": proposal.plans[:1]})
        now = datetime.now(UTC)
        state = PlanIntakeState(
            proposal=proposal,
            draft=PlanDraft(),
            draft_expires_at=now + timedelta(minutes=15),
            proposal_expires_at=now + timedelta(minutes=15),
        )
        async with self.factory() as db:
            db.add(
                MessageModel(
                    message_id=proposal.proposal_id,
                    agent_session_id=session_id,
                    user_id=self.owner,
                    role="assistant",
                    content="Synthetic proposal",
                    created_at=now,
                    metadata_json={"plan_chat_state": state.model_dump(mode="json")},
                )
            )
            await db.commit()
        return session_id, proposal

    async def approval_response(self, session_id, proposal, *, endpoint="/api/narration"):
        return await self.client.post(
            endpoint,
            json={
                "destination_id": "da-lat",
                "agent_session_id": str(session_id),
                "question": "Approve the plan",
                "language": "en",
                "intent": "auto",
                "action": "approve_plan",
                "proposal_id": str(proposal.proposal_id),
            },
        )

    async def approve(self, session_id, proposal):
        response = await self.approval_response(session_id, proposal)
        self.assertEqual(response.status_code, 200)
        return response.json()["plan_job"]["job_id"]

    async def terminal(self, job_id):
        async with asyncio.timeout(15):
            while True:
                result = await self.client.get(f"/api/narration/plan-jobs/{job_id}")
                self.assertEqual(result.status_code, 200)
                if result.json()["status"] != "running":
                    return result.json()
                await asyncio.sleep(0.05)

    async def deliveries(self, session_id, job_id):
        result = await self.client.get(f"/api/agent-sessions/{session_id}/messages")
        self.assertEqual(result.status_code, 200)
        return [
            message
            for message in result.json()["items"]
            if message["metadata_json"].get("background_plan_delivery") is True
            and message["metadata_json"].get("plan_job_id") == job_id
        ]

    async def test_global_capacity_does_not_consume_approval(self) -> None:
        session_id, proposal = await self.seed()
        manager = chat_plan_job_manager.CHAT_PLAN_JOBS
        occupied = []
        try:
            for _ in range(16):
                reservation = manager.reserve(str(uuid4()), uuid4(), _proposal(), "en")
                occupied.append(reservation.job_id)

            rejected = await self.approval_response(session_id, proposal)
            self.assertEqual(rejected.status_code, 409, rejected.text)
            self.assertEqual(set(rejected.json()), {"path", "timestamp", "detail"})
            async with self.factory() as db:
                row = await db.get(MessageModel, proposal.proposal_id)
                self.assertEqual(
                    row.metadata_json["plan_chat_state"]["proposal"]["status"], "awaiting_approval"
                )
        finally:
            for job_id in occupied:
                manager.release(job_id)

        accepted_job_id = await self.approve(session_id, proposal)
        self.assertEqual((await self.terminal(accepted_job_id))["status"], "completed")

    async def test_explicit_cancellation_without_drafts_has_no_interruption_summary(self) -> None:
        session_id, proposal = await self.seed()
        planner_started = asyncio.Event()
        blocked: asyncio.Future[BaseModel] = asyncio.get_running_loop().create_future()
        structured = self.model.structured

        def block_planner(schema: type[Output]) -> StructuredRunnable:
            if schema is not PlannerDraft:
                return structured(schema)

            async def invoke(_messages: Sequence[BaseMessage]) -> BaseModel:
                planner_started.set()
                return await blocked

            return RunnableLambda(invoke)

        with patch.object(self.model, "structured", side_effect=block_planner):
            async with asyncio.timeout(15):
                job_id = await self.approve(session_id, proposal)
                await planner_started.wait()
                result = await self.client.post(f"/api/narration/plan-jobs/{job_id}/cancel")
                self.assertEqual(result.status_code, 200, result.text)

        job = await self.terminal(job_id)
        self.assertEqual(job["status"], "cancelled")
        self.assertEqual(job["completed_count"], 0)
        self.assertEqual(job["created_plans"], [])
        self.assertEqual(await self.deliveries(session_id, job_id), [])
        self.assertIsNone(job["summary_answer"])

    async def test_all_unavailable_plans_report_a_failed_job(self) -> None:
        session_id, proposal = await self.seed()
        self.model.fail_planning = True

        job = await self.terminal(await self.approve(session_id, proposal))

        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["completed_count"], 0)
        self.assertEqual(job["failed_count"], 1)
        self.assertEqual(job["created_plans"], [])
        self.assertEqual(job["items"][0]["status"], "failed")
        self.assertTrue(job["items"][0]["error_message"].strip())
        self.assertTrue(job["summary_answer"].strip())

    async def test_cancel_waits_for_card_when_draft_commit_acknowledgement_is_delayed(self):
        session_id, proposal = await self.seed()
        committed = asyncio.Event()
        acknowledge = asyncio.Event()
        cancelled = asyncio.Event()
        commit = AsyncSession.commit
        cancel = chat_plan_job_manager.CHAT_PLAN_JOBS._cancel

        async def delayed_commit(db):
            await commit(db)
            if db is self.planning_session and not committed.is_set():
                committed.set()
                await acknowledge.wait()

        def observed_cancel(job):
            cancel(job)
            cancelled.set()

        with (
            patch.object(AsyncSession, "commit", delayed_commit),
            patch.object(chat_plan_job_manager.CHAT_PLAN_JOBS, "_cancel", observed_cancel),
        ):
            async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
                try:
                    job_id = await self.approve(session_id, proposal)
                    await committed.wait()
                    progress = await self.client.get(f"/api/narration/plan-jobs/{job_id}")
                    self.assertEqual(progress.json()["created_plans"], [])
                    request = tasks.create_task(
                        self.client.post(f"/api/narration/plan-jobs/{job_id}/cancel")
                    )
                    await cancelled.wait()
                    self.assertFalse(request.done())
                finally:
                    acknowledge.set()
            self.assertEqual(request.result().status_code, 200)
        delivery = request.result().json()
        self.assertEqual(delivery["status"], "cancelled")
        self.assertEqual(len(delivery["created_plans"]), 1)
        self.assertEqual(
            [row["created_plans"] for row in await self.deliveries(session_id, job_id)],
            [delivery["created_plans"]],
        )

    async def test_retries_terminal_delivery_without_duplicating_an_ambiguous_commit(self):
        for after_commit in (False, True):
            with self.subTest(after_commit=after_commit):
                session_id, proposal = await self.seed()
                commit = AsyncSession.commit
                failed = False

                async def interrupted_commit(db):
                    nonlocal failed
                    delivery = any(
                        isinstance(row, MessageModel)
                        and row.metadata_json.get("background_plan_delivery") is True
                        for row in db.new
                    )
                    if delivery and not failed:
                        failed = True
                        if after_commit:
                            await commit(db)
                        raise ConnectionError("Synthetic terminal delivery failure")
                    await commit(db)

                with patch.object(AsyncSession, "commit", interrupted_commit):
                    job_id = await self.approve(session_id, proposal)
                    job = await self.terminal(job_id)
                self.assertTrue(failed)
                self.assertEqual(job["status"], "completed")
                deliveries = await self.deliveries(session_id, job_id)
                self.assertEqual(
                    [entry["message_id"] for entry in deliveries], [job["result_message_id"]]
                )
                self.assertEqual(len(job["created_plans"]), 1)
                self.assertEqual(deliveries[0]["created_plans"], job["created_plans"])

    async def test_cancellation_cutoff_is_reached_before_terminal_delivery(self):
        session_id, proposal = await self.seed()
        delivering, finish_delivery = asyncio.Event(), asyncio.Event()
        persist = chat_plan_job_manager.ChatPlanJobManager._persist_delivery

        async def gate_delivery(*args):
            delivering.set()
            await finish_delivery.wait()
            return await persist(*args)

        with (
            patch.object(
                chat_plan_job_manager.ChatPlanJobManager,
                "_persist_delivery",
                staticmethod(gate_delivery),
            ),
            self.assertNoLogs(chat_plan_job_manager.__name__, level="WARNING"),
        ):
            job_id = await self.approve(session_id, proposal)
            try:
                async with asyncio.timeout(5):
                    await delivering.wait()
                    snapshot = await self.client.get(f"/api/narration/plan-jobs/{job_id}")
                    self.assertEqual(snapshot.status_code, 200)
                    self.assertEqual(snapshot.json()["status"], "running")
                    self.assertEqual(
                        [item["status"] for item in snapshot.json()["items"]], ["completed"]
                    )
                    cancel = await self.client.post(f"/api/narration/plan-jobs/{job_id}/cancel")
                    self.assertEqual(cancel.status_code, 200)
                    self.assertEqual(cancel.json(), snapshot.json())
            finally:
                finish_delivery.set()
            terminal = await self.terminal(job_id)
        self.assertEqual(terminal["status"], "completed")
        deliveries = await self.deliveries(session_id, job_id)
        self.assertEqual(
            [entry["message_id"] for entry in deliveries], [terminal["result_message_id"]]
        )

    async def test_shutdown_rejects_detached_approval_while_another_job_drains(self):
        first_session, first = await self.seed()
        second_session, second = await self.seed()
        running, draining, finish_drain = asyncio.Event(), asyncio.Event(), asyncio.Event()
        classifying, finish_classifying = asyncio.Event(), asyncio.Event()

        async def execute(*_arguments):
            running.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                draining.set()
                await finish_drain.wait()
                raise

        async def classify(*_arguments, **_options):
            classifying.set()
            await finish_classifying.wait()
            return PlanChatOutcome(kind="approve")

        manager = chat_plan_job_manager.CHAT_PLAN_JOBS
        lifespan = production_app.router.lifespan_context(production_app)
        with (
            patch.object(manager, "_execute", execute),
            patch.object(narration_service, "run_plan_intake", classify),
        ):
            await lifespan.__aenter__()
            shutdown = None
            try:
                async with asyncio.timeout(15):
                    existing = await self.approve(first_session, first)
                    await running.wait()
                    start = await self.client.post(
                        "/api/narration/runs",
                        json={
                            "destination_id": "da-lat",
                            "agent_session_id": str(second_session),
                            "question": "Yes, please",
                            "language": "en",
                            "intent": "auto",
                        },
                    )
                    self.assertEqual(start.status_code, 202)
                    run_id = start.json()["run_id"]
                    await classifying.wait()
                    shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
                    await draining.wait()
                    finish_classifying.set()
                    while True:
                        polled = await self.client.get(
                            f"/api/narration/runs/{run_id}?destination_id=da-lat"
                        )
                        if polled.status_code == 409:
                            break
                        self.assertEqual(polled.status_code, 200)
                        self.assertEqual(polled.json()["status"], "running")
                        await asyncio.sleep(0.02)
                    self.assertEqual(
                        polled.json()["detail"],
                        "Background planning capacity is temporarily unavailable",
                    )
                    self.assertFalse(shutdown.done())
                    async with self.factory() as db:
                        row = await db.get(MessageModel, second.proposal_id)
                        self.assertEqual(
                            row.metadata_json["plan_chat_state"]["proposal"]["status"],
                            "awaiting_approval",
                        )
            finally:
                finish_classifying.set()
                finish_drain.set()
                if shutdown is None:
                    await lifespan.__aexit__(None, None, None)
                else:
                    await shutdown
        self.assertEqual((await self.terminal(existing))["status"], "cancelled")

    async def assert_shutdown_settles_approval(self, outcome):
        session_id, proposal = await self.seed()
        committing, acknowledge = asyncio.Event(), asyncio.Event()
        commit = AsyncSession.commit

        async def gate_approval(db):
            if any(
                isinstance(row, MessageModel) and row.metadata_json.get("plan_job_id")
                for row in db.new
            ):
                if outcome != "normal":
                    await commit(db)
                committing.set()
                if outcome == "timeout":
                    await asyncio.Event().wait()
                else:
                    await acknowledge.wait()
                if outcome == "lost_acknowledgement":
                    raise ConnectionError("Synthetic lost approval acknowledgement")
            await commit(db)

        manager = chat_plan_job_manager.CHAT_PLAN_JOBS
        with (
            patch.object(AsyncSession, "commit", gate_approval),
            patch.object(
                chat_plan_job_manager,
                "_APPROVAL_STEP_TIMEOUT_SECONDS",
                0.5 if outcome == "timeout" else 10,
            ),
        ):
            async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
                approval = tasks.create_task(self.approve(session_id, proposal))
                try:
                    await committing.wait()
                    shutdown = tasks.create_task(manager.shutdown())
                    await asyncio.sleep(0)
                    self.assertFalse(shutdown.done())
                finally:
                    acknowledge.set()
        job_id = approval.result()
        job = await self.terminal(job_id)
        self.assertEqual(job["status"], "cancelled")
        self.assertEqual(self.model.calls, [])
        async with self.factory() as database:
            acknowledgements = (
                await database.scalars(
                    select(MessageModel).where(
                        MessageModel.user_id == self.owner,
                        MessageModel.agent_session_id == session_id,
                        MessageModel.metadata_json.contains({"plan_job_id": job_id}),
                    )
                )
            ).all()
        self.assertEqual(len(acknowledgements), 1)
        self.assertEqual(acknowledgements[0].metadata_json["plan_proposal"]["status"], "approved")

    async def test_shutdown_settles_reserved_approval_without_starting_planning(self):
        await self.assert_shutdown_settles_approval("normal")

    async def test_shutdown_reconciles_committed_approval_after_lost_acknowledgement(self):
        await self.assert_shutdown_settles_approval("lost_acknowledgement")

    async def test_shutdown_reconciles_committed_approval_after_commit_deadline(self):
        await self.assert_shutdown_settles_approval("timeout")

    async def test_approval_commit_deadline_releases_confirmed_rollback(self):
        session_id, proposal = await self.seed()
        commit = AsyncSession.commit
        reserved_id = None

        async def lost_commit(db):
            nonlocal reserved_id
            for row in db.new:
                if isinstance(row, MessageModel) and row.metadata_json.get("plan_job_id"):
                    reserved_id = row.metadata_json["plan_job_id"]
                    await db.flush()
                    await asyncio.Event().wait()
            await commit(db)

        with (
            patch.object(AsyncSession, "commit", lost_commit),
            patch.object(chat_plan_job_manager, "_APPROVAL_STEP_TIMEOUT_SECONDS", 0.5),
        ):
            response = await self.approval_response(session_id, proposal)

        self.assertEqual(response.status_code, 503)
        self.assertIsNotNone(reserved_id)
        unreadable = await self.client.get(f"/api/narration/plan-jobs/{reserved_id}")
        self.assertEqual(unreadable.status_code, 404)
        job_id = await self.approve(session_id, proposal)
        self.assertNotEqual(job_id, reserved_id)
        self.assertEqual((await self.terminal(job_id))["status"], "completed")

    @staticmethod
    @contextmanager
    def gate_lost_approval() -> Iterator[tuple[asyncio.Future[str], asyncio.Event, asyncio.Event]]:
        reserved_id: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        reconciling, resume = asyncio.Event(), asyncio.Event()
        commit = AsyncSession.commit
        rollback = AsyncSession.rollback
        approval_db: AsyncSession | None = None

        async def lose_acknowledgement(db: AsyncSession) -> None:
            nonlocal approval_db
            for row in db.new:
                if isinstance(row, MessageModel) and (
                    job_id := row.metadata_json.get("plan_job_id")
                ):
                    await commit(db)
                    approval_db = db
                    reserved_id.set_result(job_id)
                    raise TimeoutError("Synthetic lost approval commit response")
            await commit(db)

        async def gate_rollback(db: AsyncSession) -> None:
            if db is approval_db:
                reconciling.set()
                await resume.wait()
            await rollback(db)

        with (
            patch.object(AsyncSession, "commit", lose_acknowledgement),
            patch.object(AsyncSession, "rollback", gate_rollback),
        ):
            yield reserved_id, reconciling, resume

    async def assert_interrupted_approval(self, session_id: UUID, job_id: str) -> None:
        job = await self.terminal(job_id)
        self.assertEqual(job["status"], "cancelled")
        self.assertEqual(
            job["summary_answer"], "Plan approval was interrupted. Planning did not start."
        )
        self.assertEqual(job["completed_count"], 0)
        self.assertEqual(job["created_plans"], [])
        self.assertIsNone(job["result_message_id"])
        self.assertTrue(all(item["status"] == "cancelled" for item in job["items"]))
        listing = await self.client.get(f"/api/narration/sessions/{session_id}/plan-jobs")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.json()["items"], [job])
        history = await self.client.get(f"/api/agent-sessions/{session_id}/messages")
        self.assertEqual(history.status_code, 200)
        acknowledgements = [
            message
            for message in history.json()["items"]
            if message["metadata_json"].get("plan_job_id") == job_id
        ]
        self.assertEqual(len(acknowledgements), 1)
        self.assertEqual(acknowledgements[0]["plan_proposal"]["status"], "approved")
        self.assertIsNone(self.planning_session)
        self.assertEqual(self.model.calls, [])

    async def test_foreground_deadline_during_reconciliation_keeps_cancelled_job(self) -> None:
        session_id, proposal = await self.seed()
        actual_timeout = asyncio.timeout
        deadline = actual_timeout(None)

        def timeout(delay: float | None) -> asyncio.Timeout:
            return deadline if delay == 180 else actual_timeout(delay)

        with (
            self.gate_lost_approval() as (job_id, reconciling, _resume),
            patch.object(narration_service.asyncio, "timeout", side_effect=timeout),
        ):
            async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
                approval = tasks.create_task(
                    self.approval_response(session_id, proposal, endpoint="/api/narration/runs")
                )
                await reconciling.wait()
                deadline.reschedule(asyncio.get_running_loop().time())

        response = approval.result()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "failed")
        await self.assert_interrupted_approval(session_id, job_id.result())
        manager = chat_plan_job_manager.CHAT_PLAN_JOBS
        fresh = manager.reserve(self.owner, session_id, proposal, "en")
        manager.release(fresh.job_id)

    async def test_shutdown_deadline_settles_approval_and_fences_late_start(self) -> None:
        session_id, proposal = await self.seed()
        with self.gate_lost_approval() as (job_id, reconciling, resume):
            async with asyncio.timeout(10), asyncio.TaskGroup() as tasks:
                lifespan = production_app.router.lifespan_context(production_app)
                await lifespan.__aenter__()
                try:
                    approval = tasks.create_task(self.approval_response(session_id, proposal))
                    await reconciling.wait()
                finally:
                    with patch.object(chat_plan_job_manager, "_APPROVAL_STEP_TIMEOUT_SECONDS", 0):
                        await lifespan.__aexit__(None, None, None)

                self.assertFalse(approval.done())
                await self.assert_interrupted_approval(session_id, job_id.result())

                async with production_app.router.lifespan_context(production_app):
                    manager = chat_plan_job_manager.CHAT_PLAN_JOBS
                    fresh = manager.reserve(self.owner, session_id, proposal, "en")
                    manager.release(fresh.job_id)
                    resume.set()
                    response = await approval
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["plan_job"]["status"], "cancelled")
                    manager.release(UUID(job_id.result()))

        await self.assert_interrupted_approval(session_id, job_id.result())


class ChatPlanPartialFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_second_planner_outage_preserves_first_draft_and_consumes_proposal(self) -> None:
        app = create_test_app(live=True)
        await self.enterAsyncContext(app.router.lifespan_context(app))
        client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
            )
        )
        login = await client.post(
            "/api/auth/login",
            json={
                "email": "traveler@example.test",
                "password": "synthetic-password-123",
            },
        )
        self.assertEqual(login.status_code, 200)
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        created = await client.post(
            "/api/agent-sessions", json={"destination_id": "da-lat"}, headers=headers
        )
        self.assertEqual(created.status_code, 201)
        session_id = UUID(created.json()["agent_session_id"])
        state = app.state.integration_state
        owner = state["owner_ids"][0]
        factory = state["factory"]
        proposal = _proposal()
        first_plan_title = "First synthetic plan"
        proposal = proposal.model_copy(
            update={
                "plans": (
                    proposal.plans[0].model_copy(update={"title": first_plan_title}),
                    proposal.plans[1].model_copy(update={"title": "Second synthetic plan"}),
                )
            }
        )
        now = datetime.now(UTC)
        plan_state = PlanIntakeState(
            proposal=proposal,
            draft=PlanDraft(),
            draft_expires_at=now + timedelta(minutes=15),
            proposal_expires_at=now + timedelta(minutes=15),
        )
        message_id = uuid4()
        async with factory() as database:
            database.add(
                MessageModel(
                    message_id=message_id,
                    agent_session_id=session_id,
                    user_id=owner,
                    role="assistant",
                    content="Synthetic plan proposal",
                    created_at=now,
                    metadata_json={"plan_chat_state": plan_state.model_dump(mode="json")},
                )
            )
            await database.commit()

        first_model = _ObservedPlanningModel("da-lat")
        second_model = _ObservedPlanningModel("da-lat", fail_planning=True)
        models = iter((first_model, second_model))
        expected_first_calls = [PlannerDraft, *([ReviewReportResponse] * len(REVIEWER_NAMES))]

        def create_runtime(
            *,
            context: AuthenticatedRunContext,
            session: AsyncSession,
            trace_sink: TraceSink | None = None,
            purpose: Literal["default", "planning"] = "default",
        ) -> AgentRuntime:
            self.assertEqual(purpose, "planning")
            model = next(models)
            if model is second_model:
                self.assertEqual(first_model.calls, expected_first_calls)
                self.assertEqual(first_model.reviewers, set(REVIEWER_NAMES))
            return model.runtime(context=context, session=session, trace_sink=trace_sink)

        request = NarrationRequest(
            destination_id="da-lat",
            agent_session_id=session_id,
            question="Approve two plans",
            language="en",
            intent="auto",
            action="approve_plan",
            proposal_id=proposal.proposal_id,
        ).model_dump(mode="json")
        trip_query = select(TripStateModel).where(
            TripStateModel.user_id == owner,
            TripStateModel.destination_id == "da-lat",
        )
        owner_trip_count = (
            select(func.count()).select_from(TripStateModel).where(TripStateModel.user_id == owner)
        )
        proposal_query = (
            select(MessageModel)
            .join(AgentSessionModel)
            .where(
                MessageModel.message_id == message_id,
                MessageModel.agent_session_id == session_id,
                MessageModel.user_id == owner,
                AgentSessionModel.destination_id == "da-lat",
            )
        )
        get_planner_resources.cache_clear()
        self.addCleanup(get_planner_resources.cache_clear)
        with (
            patch(
                "src.modules.trip.trip_planning_service.create_agent_runtime",
                side_effect=create_runtime,
            ) as runtime,
            patch.object(ProviderHttpClient, "request", unavailable_provider),
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}),
        ):
            started = await client.post("/api/narration/runs", json=request, headers=headers)
            self.assertEqual(started.status_code, 202)
            run_id = UUID(started.json()["run_id"])
            response = await client.get(
                f"/api/narration/runs/{run_id}?destination_id=da-lat", headers=headers
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "completed")
            result = response.json()["result"]
            self.assertEqual(result["created_plans"], [])
            async with asyncio.timeout(30):
                while True:
                    polled = await client.get(
                        f"/api/narration/plan-jobs/{result['plan_job']['job_id']}", headers=headers
                    )
                    self.assertEqual(polled.status_code, 200)
                    delivery = polled.json()
                    if delivery["status"] != "running":
                        break
                    await asyncio.sleep(0.05)
            self.assertEqual(
                delivery["summary_answer"],
                "Created 1/2 fully reviewed draft plans. Could not create 1/2 draft plans.",
            )
            self.assertEqual(result["plan_proposal"]["status"], "approved")
            self.assertEqual(result["plan_proposal"]["proposal_id"], str(proposal.proposal_id))
            self.assertEqual(len(delivery["created_plans"]), 1)
            card = delivery["created_plans"][0]
            self.assertEqual(card["title"], first_plan_title)
            self.assertEqual(card["status"], "draft")
            self.assertEqual(card["itinerary_confirmation"], "draft")
            self.assertEqual(card["destination_id"], "da-lat")
            self.assertEqual(card["validation_status"], "valid")
            self.assertIs(card["review_complete"], True)
            self.assertIs(card["requires_user_attention"], False)
            self.assertIsNone(card["error_message"])
            self.assertEqual(card["day_count"], 1)
            self.assertGreater(card["stop_count"], 0)
            self.assertEqual(len(card["preview_stops"]), min(4, card["stop_count"]))
            self.assertTrue(all(not stop["completed"] for stop in card["preview_stops"]))

            messages = await client.get(
                f"/api/agent-sessions/{session_id}/messages?destination_id=da-lat",
                headers=headers,
            )
            self.assertEqual(messages.status_code, 200)
            assistant_turns = [
                message
                for message in messages.json()["items"]
                if message["message_id"] == delivery["result_message_id"]
            ]
            self.assertEqual(len(assistant_turns), 1)
            self.assertEqual(assistant_turns[0]["created_plans"], [card])

            async with factory() as database:
                trip = (await database.scalars(trip_query)).one()
                self.assertEqual(await database.scalar(owner_trip_count), 1)
                self.assertEqual(str(trip.trip_id), card["trip_id"])
                self.assertEqual(trip.title, first_plan_title)
                self.assertEqual(trip.status, "draft")
                self.assertEqual(trip.state_json["itinerary_confirmation"], "draft")
                self.assertGreaterEqual(trip.state_json["review_round"], 1)
                self.assertCountEqual(
                    [report["reviewer"] for report in trip.state_json["review_reports"]],
                    REVIEWER_NAMES,
                )
                before_replay = (trip.trip_id, trip.title, trip.version, trip.state_json)
                proposal_message = (await database.scalars(proposal_query)).one()
                proposal_metadata_before_replay = proposal_message.metadata_json
                self.assertEqual(
                    proposal_metadata_before_replay["plan_chat_state"]["proposal"]["status"],
                    "approved",
                )

            self.assertEqual(runtime.call_count, 2)
            first_context, second_context = [
                call.kwargs["context"] for call in runtime.call_args_list
            ]
            self.assertEqual(first_context.trip_id, before_replay[0])
            self.assertIsNotNone(second_context.trip_id)
            self.assertNotEqual(second_context.trip_id, first_context.trip_id)
            self.assertEqual(first_model.calls, expected_first_calls)
            self.assertEqual(second_model.calls, [PlannerDraft])

            replay = await client.post("/api/narration", json=request, headers=headers)

        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["created_plans"], [])
        self.assertIn("no longer active", replay.json()["answer"])
        self.assertEqual(runtime.call_count, 2)
        self.assertEqual(first_model.calls, expected_first_calls)
        self.assertEqual(second_model.calls, [PlannerDraft])
        async with factory() as database:
            trip = (await database.scalars(trip_query)).one()
            self.assertEqual(await database.scalar(owner_trip_count), 1)
            self.assertEqual(
                (trip.trip_id, trip.title, trip.version, trip.state_json), before_replay
            )
            proposal_message = (await database.scalars(proposal_query)).one()
            self.assertEqual(proposal_message.metadata_json, proposal_metadata_before_replay)
