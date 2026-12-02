import asyncio
import unittest
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.plan_chat.contract import ChatPlanState, PlanChatExtraction
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.narration import narration_service
from src.modules.narration.narration_dto import (
    NarrationRequest,
    NarrationResponse,
    NarrationRunResponse,
    PlanProgressDTO,
    PlanProposalDTO,
    PlanProposalSpecDTO,
)
from tests.narration_http_server import create_test_app
from tests.test_planner_graph import _agent, _draft, _valid_day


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

                async def narrate(service, _body, owner, *, on_progress, on_plan_progress):
                    await on_progress("resolving")
                    self.assertEqual((record.touched, record.ttl), (10.0, 900))
                    if planning:
                        clock.return_value = 15.0
                        await on_plan_progress(PlanProgressDTO(plan_index=1, plan_count=2))
                        self.assertEqual(record.touched, 15.0)
                        clock.return_value = 20.0
                        await service._create_chat_plans(
                            owner, proposal, "en", on_progress, on_plan_progress
                        )
                    self.assertEqual(record.ttl, 1200 if planning else 900)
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

                async def fail_at_planner(_owner, _profile, **kwargs):
                    self.assertEqual((record.touched, record.ttl), (20.0, 1200))
                    self.assertEqual(record.response.plan_progress.plan_index, 1)
                    self.assertIsNone(timeouts[0][1].when())
                    self.assertIsNotNone(timeouts[1][1].when())
                    clock.return_value = 30.0
                    await kwargs["on_review"]()
                    self.assertEqual(record.touched, 30.0)
                    raise ToolError("unavailable", "model", retryable=True)

                with (
                    patch.dict(narration_service.NARRATION_RUNS, {run_id: record}),
                    patch.object(narration_service, "monotonic", new=clock),
                    patch.object(narration_service, "get_sessionmaker", return_value=session),
                    patch.object(narration_service.asyncio, "timeout", side_effect=timeout),
                    patch.object(
                        narration_service.NarrationService, "_session", new_callable=AsyncMock
                    ),
                    patch.object(narration_service.NarrationService, "narrate", new=narrate),
                    patch.object(
                        narration_service.TripPlanningService,
                        "create_draft_plan_for_chat",
                        side_effect=fail_at_planner,
                    ),
                ):
                    await narration_service.NarrationService._execute_run(record, body)

                self.assertEqual(record.response.status, "completed")
                self.assertEqual(
                    [delay for delay, _scope in timeouts], [180, 600] if planning else [180]
                )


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
        now = datetime.now(UTC)
        plan_state = ChatPlanState(
            proposal=proposal,
            intake=PlanChatExtraction(intent="planning", plan_count=2),
            expires_at=now + timedelta(minutes=15),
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

        first_planner, _, _ = _agent([_draft(_valid_day())])
        second_planner, _, _ = _agent([ToolError("unavailable", "model", retryable=True)])
        request = NarrationRequest(
            destination_id="da-lat",
            agent_session_id=session_id,
            question="Approve two plans",
            language="en",
            intent="auto",
            action="approve_plan",
            proposal_id=proposal.proposal_id,
        ).model_dump(mode="json")
        with (
            patch(
                "src.modules.trip.trip_planning_service.create_agent_runtime",
                return_value=first_planner._runtime,
            ),
            patch(
                "src.modules.trip.trip_planning_service.create_planner_agent",
                side_effect=[first_planner, second_planner],
            ) as planner,
            patch(
                "src.modules.trip.trip_planning_service.create_planning_review_agent",
                return_value=SimpleNamespace(
                    coordinate=AsyncMock(
                        return_value=SimpleNamespace(
                            review_results=(),
                            review_rounds_completed=0,
                            requires_user_attention=False,
                            unresolved_high_findings=False,
                        )
                    ),
                ),
            ),
        ):
            started = await client.post("/api/narration/runs", json=request, headers=headers)
            self.assertEqual(started.status_code, 202)
            run_id = UUID(started.json()["run_id"])
            await narration_service.NARRATION_RUNS[run_id].task
            response = await client.get(
                f"/api/narration/runs/{run_id}?destination_id=da-lat", headers=headers
            )
            replay = await client.post("/api/narration", json=request, headers=headers)

        self.assertEqual(planner.call_count, 2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "completed")
        result = response.json()["result"]
        self.assertEqual(
            result["answer"], "Created 1/2 draft plans. The remaining plans could not be created."
        )
        self.assertEqual(result["plan_proposal"]["status"], "approved")
        self.assertEqual(len(result["created_plans"]), 1)
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json()["created_plans"], [])
        self.assertIn("no longer active", replay.json()["answer"])
        async with factory() as database:
            trips = list(
                await database.scalars(
                    select(TripStateModel).where(TripStateModel.user_id == owner)
                )
            )
            self.assertEqual(
                [(str(trip.trip_id), trip.status) for trip in trips],
                [
                    (result["created_plans"][0]["trip_id"], "draft"),
                ],
            )
            self.assertEqual(trips[0].state_json["itinerary_confirmation"], "draft")
            row = await database.get(MessageModel, message_id)
            self.assertEqual(row.metadata_json["plan_chat_state"]["proposal"]["status"], "approved")
