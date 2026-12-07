import asyncio
import json
import os
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from sqlalchemy import select

from src.agentic.tools.shared.http_client import ProviderHttpClient
from src.agentic.workflows.plan_chat.contract import (
    ChatPlanState,
    PlanChatDecision,
    PlanChatExtraction,
)
from src.agentic.workflows.planning.contract import PlannerDraft
from src.app import app as production_app
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.narration import narration_service
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.shared.review_dto import REVIEWER_NAMES, ReviewReportResponse
from tests.integration.test_rc_linked_api import ControlledPlanningModel, unavailable_provider
from tests.narration_http_server import create_test_app

SYNC = "/api/narration"
RUNS = f"{SYNC}/runs"
JOBS = f"{SYNC}/plan-jobs"
DESTINATION = "da-lat"
CONFIRMATION = "\u0110\u1ed3ng \u00fd, t\u1ea1o \u0111i"


class BackgroundJobContractTests(unittest.TestCase):
    def test_job_endpoint_methods_are_exposed(self) -> None:
        paths = production_app.openapi()["paths"]
        for path, method in (
            (f"{SYNC}/sessions/{{agent_session_id}}/plan-jobs", "get"),
            (f"{JOBS}/{{job_id}}", "get"),
            (f"{JOBS}/{{job_id}}/cancel", "post"),
        ):
            with self.subTest(path=path, method=method):
                self.assertIn(method, paths.get(path, {}), f"Missing {method.upper()} {path}")

    def test_foreground_and_poll_responses_declare_the_job(self) -> None:
        schemas = production_app.openapi()["components"]["schemas"]
        for model in ("NarrationResponse", "NarrationRunResponse"):
            with self.subTest(model=model):
                self.assertIn("plan_job", schemas[model]["properties"])


class BackgroundJobApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.app = create_test_app(live=False)
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        )
        integration = self.app.state.integration_state
        self.factory = integration["factory"]
        self.owner_id = integration["owner_ids"][0]
        self.other_headers = await self.login("other@example.test")
        self.client.headers.update(await self.login("traveler@example.test"))
        self.session_id = await self.new_session()
        self.start = datetime.now(UTC).date() + timedelta(days=14)

        self.planners = {}
        self.reviews = {}
        self.plan_gates = {}
        self.review_gates = {}
        self.reviewers = {}
        self.sessions = {}
        self.failed_lanes = set()
        self.exited_planners = {}
        fixture_runtime = narration_service.create_agent_runtime

        def narration_runtime(*, context, session, trace_sink):
            runtime = fixture_runtime(context=context, session=session, trace_sink=trace_sink)

            class Classifier:
                def structured(self, schema):
                    if schema is not PlanChatDecision:
                        return runtime.model.structured(schema)

                    def classify(messages):
                        question = json.loads(messages[1].content)["message"]
                        decision = PlanChatDecision(
                            intent="planning" if question == CONFIRMATION else "knowledge",
                            proposal_action="approve" if question == CONFIRMATION else "other",
                        )
                        return {
                            "raw": AIMessage(content=""),
                            "parsed": decision,
                            "parsing_error": None,
                        }

                    return RunnableLambda(classify)

            return replace(runtime, model=Classifier())

        suite = self

        class PlanningModel(ControlledPlanningModel):
            def __init__(self, destination_id, lane):
                super().__init__(destination_id)
                self.lane = lane

            def structured(self, schema):
                model = super().structured(schema)

                async def invoke(messages):
                    if schema is PlannerDraft:
                        suite.event(suite.planners, self.lane).set()
                        try:
                            await suite.event(suite.plan_gates, self.lane).wait()
                        finally:
                            suite.event(suite.exited_planners, self.lane).set()
                    elif schema is ReviewReportResponse:
                        suite.event(suite.reviews, self.lane).set()
                        await suite.event(suite.review_gates, self.lane).wait()
                    result = await model.ainvoke(messages)
                    if schema is PlannerDraft and self.lane in suite.failed_lanes:
                        draft = result["parsed"]
                        draft.days[0].stops[0].poi_id = f"{self.destination_id}:poi:missing"
                    return result

                return RunnableLambda(invoke)

        def planning_runtime(*, context, session, trace_sink, purpose="planning"):
            index = 1 + sum(lane[0] == context.destination_id for lane in self.sessions)
            lane = (context.destination_id, index)
            self.sessions[lane] = session
            model = PlanningModel(context.destination_id, lane)
            self.reviewers[lane] = model.reviewers
            return model.runtime(context=context, session=session, trace_sink=trace_sink)

        self.enterContext(
            patch.object(narration_service, "create_agent_runtime", narration_runtime)
        )
        self.enterContext(
            patch("src.modules.trip.trip_planning_service.create_agent_runtime", planning_runtime)
        )
        self.enterContext(patch.object(ProviderHttpClient, "request", unavailable_provider))
        self.enterContext(patch.dict(os.environ, {"GEMINI_API_KEY": ""}))
        self.addCleanup(self.release_all)

    @staticmethod
    def event(events, lane):
        return events.setdefault(lane, asyncio.Event())

    def release(self, lane):
        self.event(self.plan_gates, lane).set()
        self.event(self.review_gates, lane).set()

    def release_all(self):
        for destination in ("da-lat", "nha-trang"):
            for index in range(1, 5):
                self.release((destination, index))

    async def login(self, email):
        response = await self.client.post(
            "/api/auth/login", json={"email": email, "password": "synthetic-password-123"}
        )
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    async def new_session(self):
        response = await self.client.post(
            "/api/agent-sessions", json={"destination_id": DESTINATION}
        )
        self.assertEqual(response.status_code, 201)
        return response.json()["agent_session_id"]

    async def seed_proposal(self, destinations=(DESTINATION,), *, session=None, expires_in=900):
        session = session or self.session_id
        names = {"da-lat": "Da Lat", "nha-trang": "Nha Trang"}
        proposal = PlanProposalDTO(
            proposal_id=uuid4(),
            status="awaiting_approval",
            plan_count=len(destinations),
            plans=tuple(
                PlanProposalSpecDTO(
                    plan_index=index,
                    destination_id=destination,
                    destination_name=names[destination],
                    start_date=self.start,
                    end_date=self.start,
                    adults=2,
                    budget_total_vnd=5_000_000,
                    lodging_mode="none",
                    transport="motorbike",
                    title=f"Synthetic plan {index}",
                )
                for index, destination in enumerate(destinations, start=1)
            ),
        )
        now = datetime.now(UTC)
        state = ChatPlanState(
            proposal=proposal,
            intake=PlanChatExtraction(intent="planning", plan_count=len(destinations)),
            expires_at=now + timedelta(seconds=expires_in),
        )
        async with self.factory() as db:
            db.add(
                MessageModel(
                    message_id=proposal.proposal_id,
                    agent_session_id=UUID(session),
                    user_id=self.owner_id,
                    role="assistant",
                    content="Synthetic proposal",
                    created_at=now,
                    metadata_json={"plan_chat_state": state.model_dump(mode="json")},
                )
            )
            await db.commit()
        return proposal

    async def wait_for(self, predicate, *, seconds=10):
        async with asyncio.timeout(seconds):
            while True:
                result = await predicate()
                if result:
                    return result
                await asyncio.sleep(0.02)

    async def await_gate(self, events, lane):
        async with asyncio.timeout(10):
            await self.event(events, lane).wait()

    async def submit(self, path, question, *, session=None, **fields):
        return await self.client.post(
            path,
            json={
                "agent_session_id": session or self.session_id,
                "destination_id": DESTINATION,
                "intent": "auto",
                "language": "en",
                "question": question,
                **fields,
            },
        )

    async def approve(self, proposal, *, path=RUNS, natural=False, session=None):
        fields = (
            {} if natural else {"action": "approve_plan", "proposal_id": str(proposal.proposal_id)}
        )
        if path == SYNC:
            try:
                async with asyncio.timeout(5):
                    response = await self.submit(path, CONFIRMATION, session=session, **fields)
            except TimeoutError:
                self.fail("Sync approval waited for the blocked planner instead of acknowledging")
            self.assertEqual(response.status_code, 200, response.text)
            return response.json()
        started = await self.submit(path, CONFIRMATION, session=session, **fields)
        self.assertEqual(started.status_code, 202, started.text)

        async def poll():
            response = await self.client.get(
                f"{RUNS}/{started.json()['run_id']}", params={"destination_id": DESTINATION}
            )
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            return body if body["status"] != "running" else None

        try:
            result = await self.wait_for(poll, seconds=5)
        except TimeoutError:
            self.fail("Foreground narration run stayed busy while the planner was blocked")
        if result["status"] == "completed" and result["result"].get("plan_job") is not None:
            self.assertEqual(result.get("plan_job"), result["result"]["plan_job"])
        return result.get("result") or result

    def acknowledged_job(self, result, proposal):
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["plan_proposal"]["status"], "approved")
        self.assertFalse(result.get("created_plans"))
        job = result.get("plan_job")
        self.assertIsNotNone(job, "Approval did not return a background job")
        self.assertEqual(job["proposal_id"], str(proposal.proposal_id))
        self.assertEqual(job["status"], "running")
        return job

    async def get_job(self, job):
        response = await self.client.get(f"{JOBS}/{job['job_id']}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    async def terminal(self, job):
        async def poll():
            current = await self.get_job(job)
            return current if current["status"] != "running" else None

        return await self.wait_for(poll, seconds=15)

    async def approval_unlocks(self, path, *, natural):
        proposal = await self.seed_proposal()
        job = self.acknowledged_job(
            await self.approve(proposal, path=path, natural=natural), proposal
        )
        await self.await_gate(self.planners, (DESTINATION, 1))
        self.assertEqual((await self.get_job(job))["status"], "running")
        next_turn = await self.submit(
            RUNS, "When was Ga Da Lat completed?", intent="knowledge", poi_id="da-lat:poi:002"
        )
        self.assertEqual(next_turn.status_code, 202, next_turn.text)
        async with self.factory() as db:
            row = await db.get(MessageModel, proposal.proposal_id)
            self.assertEqual(row.metadata_json["plan_chat_state"]["proposal"]["status"], "approved")
            acknowledgements = (
                await db.scalars(
                    select(MessageModel).where(
                        MessageModel.agent_session_id == UUID(self.session_id),
                        MessageModel.user_id == self.owner_id,
                        MessageModel.role == "assistant",
                    )
                )
            ).all()
            self.assertEqual(
                sum(
                    row.metadata_json.get("plan_job_id") == job["job_id"]
                    for row in acknowledgements
                ),
                1,
            )
        await self.client.post(f"{JOBS}/{job['job_id']}/cancel")

    async def test_sync_button_approval_does_not_wait_for_plan(self):
        await self.approval_unlocks(SYNC, natural=False)

    async def test_sync_natural_approval_does_not_wait_for_plan(self):
        await self.approval_unlocks(SYNC, natural=True)

    async def test_run_button_approval_does_not_wait_for_plan(self):
        await self.approval_unlocks(RUNS, natural=False)

    async def test_run_natural_approval_does_not_wait_for_plan(self):
        await self.approval_unlocks(RUNS, natural=True)

    async def test_foreign_jobs_are_hidden_but_owners_can_list_poll_and_cancel(self):
        proposal = await self.seed_proposal()
        job = self.acknowledged_job(await self.approve(proposal), proposal)
        listing = f"{SYNC}/sessions/{self.session_id}/plan-jobs"
        poll = f"{JOBS}/{job['job_id']}"
        cancel = f"{poll}/cancel"
        found = await self.client.get(listing)
        self.assertEqual(found.status_code, 200, found.text)
        self.assertEqual([item["job_id"] for item in found.json()["items"]], [job["job_id"]])
        for method, path in (("GET", listing), ("GET", poll), ("POST", cancel)):
            with self.subTest(method=method, path=path):
                denied = await self.client.request(method, path, headers=self.other_headers)
                self.assertEqual(denied.status_code, 404, denied.text)
                self.assertEqual(denied.json()["path"], path)
                self.assertIn("timestamp", denied.json())
                self.assertIn("detail", denied.json())
        self.assertEqual((await self.get_job(job))["status"], "running")
        stopped = await self.client.post(cancel)
        self.assertEqual(stopped.status_code, 200, stopped.text)
        self.assertEqual((await self.terminal(job))["status"], "cancelled")
        repeated = await self.client.post(cancel)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(repeated.json()["status"], "cancelled")

    async def test_session_capacity_leaves_fresh_proposal_usable(self):
        first = await self.seed_proposal()
        job = self.acknowledged_job(await self.approve(first), first)
        second = await self.seed_proposal()
        rejected = await self.submit(
            SYNC, CONFIRMATION, action="approve_plan", proposal_id=str(second.proposal_id)
        )
        self.assertEqual(rejected.status_code, 409, rejected.text)
        async with self.factory() as db:
            row = await db.get(MessageModel, second.proposal_id)
            self.assertEqual(
                row.metadata_json["plan_chat_state"]["proposal"]["status"], "awaiting_approval"
            )
        await self.client.post(f"{JOBS}/{job['job_id']}/cancel")
        self.assertEqual((await self.terminal(job))["status"], "cancelled")
        accepted = self.acknowledged_job(await self.approve(second, natural=True), second)
        self.assertNotEqual(accepted["job_id"], job["job_id"])
        await self.client.post(f"{JOBS}/{accepted['job_id']}/cancel")

    async def test_user_capacity_counts_separate_sessions_without_consuming_proposal(self):
        another_session = await self.new_session()
        third_session = await self.new_session()
        first = await self.seed_proposal()
        second = await self.seed_proposal(session=another_session)
        third = await self.seed_proposal(session=third_session)
        first_job = self.acknowledged_job(await self.approve(first), first)
        second_job = self.acknowledged_job(
            await self.approve(second, session=another_session), second
        )
        rejected = await self.submit(
            SYNC,
            CONFIRMATION,
            session=third_session,
            action="approve_plan",
            proposal_id=str(third.proposal_id),
        )
        self.assertEqual(rejected.status_code, 409, rejected.text)
        async with self.factory() as db:
            row = await db.get(MessageModel, third.proposal_id)
            self.assertEqual(
                row.metadata_json["plan_chat_state"]["proposal"]["status"], "awaiting_approval"
            )
        for job in (first_job, second_job):
            await self.client.post(f"{JOBS}/{job['job_id']}/cancel")

    async def test_concurrent_approvals_consume_proposal_and_launch_only_once(self):
        proposal = await self.seed_proposal()
        fields = {"action": "approve_plan", "proposal_id": str(proposal.proposal_id)}
        try:
            async with asyncio.timeout(5):
                responses = await asyncio.gather(
                    *(self.submit(SYNC, CONFIRMATION, **fields) for attempt in range(2))
                )
        except TimeoutError:
            self.fail("Concurrent approval requests waited for the blocked planner")
        jobs = [
            response.json()["plan_job"]
            for response in responses
            if response.status_code == 200 and response.json().get("plan_job")
        ]
        self.assertEqual(len(jobs), 1)
        listing = await self.client.get(f"{SYNC}/sessions/{self.session_id}/plan-jobs")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual([item["job_id"] for item in listing.json()["items"]], [jobs[0]["job_id"]])
        await self.client.post(f"{JOBS}/{jobs[0]['job_id']}/cancel")

    async def test_same_destination_waits_for_its_prior_plan_but_other_lane_starts(self):
        first, second, other = (DESTINATION, 1), (DESTINATION, 2), ("nha-trang", 1)
        proposal = await self.seed_proposal((DESTINATION, DESTINATION, "nha-trang"))
        job = self.acknowledged_job(await self.approve(proposal), proposal)
        await self.await_gate(self.planners, first)
        await self.await_gate(self.planners, other)
        self.assertNotIn(second, self.sessions)
        started = await self.get_job(job)
        self.assertEqual(
            [item["status"] for item in started["items"]],
            ["planning_itinerary", "queued", "planning_itinerary"],
        )
        self.event(self.plan_gates, first).set()
        await self.await_gate(self.reviews, first)
        self.assertNotIn(second, self.sessions)
        self.assertEqual((await self.get_job(job))["items"][0]["status"], "reviewing_itinerary")
        self.event(self.review_gates, first).set()
        await self.await_gate(self.planners, second)
        self.assertEqual(self.reviewers[first], set(REVIEWER_NAMES))
        self.assertEqual(len({id(self.sessions[lane]) for lane in (first, second, other)}), 3)
        await self.client.post(f"{JOBS}/{job['job_id']}/cancel")

    async def test_invalid_plan_does_not_stop_successful_lane(self):
        invalid, valid = (DESTINATION, 1), ("nha-trang", 1)
        self.failed_lanes.add(invalid)
        proposal = await self.seed_proposal((DESTINATION, "nha-trang"))
        job = self.acknowledged_job(await self.approve(proposal), proposal)
        self.release(invalid)
        self.release(valid)
        completed = await self.terminal(job)
        self.assertEqual(completed["status"], "completed")
        self.assertEqual((completed["completed_count"], completed["failed_count"]), (1, 1))
        failed, successful = completed["items"]
        self.assertEqual(failed["status"], "failed")
        self.assertIsNone(failed.get("card"))
        self.assertTrue(failed["error_message"])
        self.assertEqual(successful["status"], "completed")
        self.assertIn(successful["card"]["validation_status"], {"valid", "warning"})
        self.assertEqual(self.reviewers[valid], set(REVIEWER_NAMES))
        self.assertRegex(completed["summary_answer"], r"\b1/2\b")
        await self.assert_persisted_delivery(completed, [successful["card"]["trip_id"]])

    async def test_result_delivery_does_not_break_natural_approval_of_new_proposal(self):
        proposal = await self.seed_proposal()
        job = self.acknowledged_job(await self.approve(proposal), proposal)
        later = await self.seed_proposal()
        self.release((DESTINATION, 1))
        delivered = await self.terminal(job)
        self.assertEqual(delivered["status"], "completed")
        await self.assert_persisted_delivery(delivered, [delivered["created_plans"][0]["trip_id"]])
        next_job = self.acknowledged_job(await self.approve(later, natural=True), later)
        self.assertNotEqual(next_job["job_id"], job["job_id"])
        await self.client.post(f"{JOBS}/{next_job['job_id']}/cancel")

    async def test_production_lifespan_cancels_blocked_plan(self):
        lane = (DESTINATION, 1)
        async with production_app.router.lifespan_context(self.app):
            proposal = await self.seed_proposal()
            job = self.acknowledged_job(await self.approve(proposal), proposal)
            await self.await_gate(self.planners, lane)
            self.assertFalse(self.event(self.exited_planners, lane).is_set())
        self.assertTrue(self.event(self.exited_planners, lane).is_set())
        self.assertEqual((await self.terminal(job))["status"], "cancelled")

    async def test_cancel_preserves_committed_card_and_persists_one_terminal_message(self):
        proposal = await self.seed_proposal(("da-lat", "nha-trang"))
        ready = ("nha-trang", 1)
        self.release(ready)
        job = self.acknowledged_job(await self.approve(proposal), proposal)
        await self.await_gate(self.planners, ("da-lat", 1))
        await self.await_gate(self.planners, ready)
        self.assertIsNot(self.sessions[("da-lat", 1)], self.sessions[ready])

        async def partial():
            status = await self.get_job(job)
            return status if status["completed_count"] == 1 else None

        running = await self.wait_for(partial)
        self.assertEqual(running["status"], "running")
        self.assertEqual(running["items"][0]["status"], "planning_itinerary")
        ready_card = running["items"][1]["card"]
        self.assertEqual(running["created_plans"], [ready_card])
        response = await self.client.post(f"{JOBS}/{job['job_id']}/cancel")
        self.assertEqual(response.status_code, 200, response.text)
        cancelled = await self.terminal(job)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(
            [item["status"] for item in cancelled["items"]], ["cancelled", "completed"]
        )
        self.assertEqual(cancelled["created_plans"], [ready_card])
        self.assertEqual(self.reviewers[ready], set(REVIEWER_NAMES))
        await self.assert_persisted_delivery(cancelled, [ready_card["trip_id"]])

    async def assert_persisted_delivery(self, job, expected_trips):
        async with self.factory() as db:
            messages = (
                await db.scalars(
                    select(MessageModel).where(
                        MessageModel.agent_session_id == UUID(self.session_id),
                        MessageModel.user_id == self.owner_id,
                        MessageModel.role == "assistant",
                    )
                )
            ).all()
            deliveries = [
                row
                for row in messages
                if row.metadata_json.get("background_plan_delivery") is True
                and row.metadata_json.get("plan_job_id") == job["job_id"]
            ]
            self.assertEqual(len(deliveries), 1)
            message = deliveries[0]
            self.assertEqual(str(message.message_id), job["result_message_id"])
            self.assertNotIn("plan_chat_state", message.metadata_json)
            self.assertEqual(
                [card["trip_id"] for card in message.metadata_json["created_plans"]], expected_trips
            )
            trips = (
                await db.scalars(
                    select(TripStateModel).where(TripStateModel.user_id == self.owner_id)
                )
            ).all()
            self.assertTrue(
                set(expected_trips).issubset(
                    str(row.trip_id) for row in trips if row.status == "draft"
                )
            )
        history = await self.client.get(
            f"/api/agent-sessions/{self.session_id}/messages",
            params={"destination_id": DESTINATION},
        )
        self.assertEqual(history.status_code, 200, history.text)
        delivered = [
            row for row in history.json()["items"] if row["message_id"] == job["result_message_id"]
        ]
        self.assertEqual(len(delivered), 1)
        self.assertEqual(
            [card["trip_id"] for card in delivered[0]["created_plans"]], expected_trips
        )
