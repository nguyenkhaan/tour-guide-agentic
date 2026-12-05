import asyncio
import unittest
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import httpx
from sqlalchemy import select

from src.db import get_db
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.models.user_profiles import UserProfileModel
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import TripState
from tests.narration_http_server import create_test_app


class ChatPlanningApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = create_test_app(live=True)
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url="http://test")
        )
        self.owner_headers = await self.login("traveler@example.test")
        self.owner_id, self.other_id = self.app.state.integration_state["owner_ids"]
        session = await self.client.post(
            "/api/agent-sessions", json={"destination_id": "da-lat"}, headers=self.owner_headers
        )
        self.assertEqual(session.status_code, 201)
        self.session_id = session.json()["agent_session_id"]
        self.start = datetime.now(UTC).date() + timedelta(days=14)
        self.end = self.start + timedelta(days=1)

    async def login(self, email):
        response = await self.client.post(
            "/api/auth/login", json={"email": email, "password": "synthetic-password-123"}
        )
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.json()["access_token"]}

    @asynccontextmanager
    async def database(self):
        async with asynccontextmanager(self.app.dependency_overrides[get_db])() as session:
            yield session

    async def owned_trips(self):
        async with self.database() as db:
            return list(
                await db.scalars(
                    select(TripStateModel).where(TripStateModel.user_id == self.owner_id)
                )
            )

    def request(self, question, **overrides):
        return {
            "agent_session_id": self.session_id,
            "destination_id": "da-lat",
            "intent": "auto",
            "language": "vi",
            "question": question,
            **overrides,
        }

    def full_question(self, destination="Đà Lạt"):
        return (
            f"Lập kế hoạch đi {destination} từ {self.start:%d/%m/%Y} đến {self.end:%d/%m/%Y} "
            "cho 2 người lớn, ngân sách 5 triệu đồng, chỗ ở tự động."
        )

    async def submit(self, path, question, *, headers=None, **overrides):
        return await self.client.post(
            path, json=self.request(question, **overrides), headers=headers or self.owner_headers
        )

    async def finish(self, started):
        self.assertEqual(started.status_code, 202, started.text)
        run_id = started.json()["run_id"]
        async with asyncio.timeout(620):
            while True:
                response = await self.client.get(
                    f"/api/narration/runs/{run_id}",
                    params={"destination_id": "da-lat"},
                    headers=self.owner_headers,
                )
                self.assertEqual(response.status_code, 200)
                job = response.json()
                if job["status"] != "running":
                    self.assertIsNotNone(job.get("result"), job)
                    return job
                await asyncio.sleep(0.25)

    async def proposal(self, question):
        response = await self.submit("/api/narration", question)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertIn("plan_proposal", result, result)
        proposal = result["plan_proposal"]
        self.assertIsNotNone(proposal, result)
        self.assertEqual(proposal["status"], "awaiting_approval")
        UUID(proposal["proposal_id"])
        self.assertEqual(await self.owned_trips(), [], "A proposal cannot create trips")
        return proposal

    async def finish_plan_job(self, run):
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["result"]["created_plans"], [])
        job_id = run["result"]["plan_job"]["job_id"]
        async with asyncio.timeout(620):
            while True:
                response = await self.client.get(
                    f"/api/narration/plan-jobs/{job_id}", headers=self.owner_headers
                )
                self.assertEqual(response.status_code, 200, response.text)
                job = response.json()
                if job["status"] != "running":
                    self.assertEqual(job["status"], "completed", job)
                    return job
                await asyncio.sleep(0.05)

    async def test_sync_and_async_validate_the_same_single_invalid_field(self):
        for path in ("/api/narration", "/api/narration/runs"):
            with self.subTest(path=path):
                result = await self.submit(
                    path, "Đồng ý tạo kế hoạch", action="approve_plan", proposal_id="not-a-uuid"
                )
                self.assertEqual(result.status_code, 422, result.text)
                error = result.json()
                self.assertTrue({"path", "timestamp", "detail"}.issubset(error))
                self.assertEqual(error["path"], path)

    async def test_explicit_budget_overrides_saved_defaults_and_approval_persists_a_draft(self):
        now = datetime.now(UTC)
        async with self.database() as db:
            db.add(
                UserProfileModel(
                    user_id=self.owner_id,
                    default_budget_vnd=3_000_000,
                    preferences_json={"pace": "relaxed"},
                    created_at=now,
                    updated_at=now,
                )
            )
            await db.commit()

        proposal = await self.proposal(self.full_question() + " Tạo luôn đừng hỏi.")
        self.assertEqual(proposal["plan_count"], 1)
        self.assertEqual(len(proposal["plans"]), 1)
        plan = proposal["plans"][0]
        expected = {
            "destination_id": "da-lat",
            "start_date": self.start.isoformat(),
            "end_date": self.end.isoformat(),
            "adults": 2,
            "budget_total_vnd": 5_000_000,
            "lodging_mode": "auto",
            "pace": "relaxed",
        }
        self.assertEqual({key: plan[key] for key in expected}, expected)

        launch = await self.submit(
            "/api/narration/runs",
            "Đồng ý tạo kế hoạch",
            action="approve_plan",
            proposal_id=proposal["proposal_id"],
        )
        job = await self.finish_plan_job(await self.finish(launch))
        cards = job["created_plans"]
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["status"], "draft")
        self.assertEqual(cards[0]["itinerary_confirmation"], "draft")
        rows = await self.owned_trips()
        self.assertEqual([str(row.trip_id) for row in rows], [cards[0]["trip_id"]])
        self.assertEqual(rows[0].status, "draft")
        stored = TripState.model_validate(rows[0].state_json)
        self.assertEqual(stored.itinerary_confirmation, "draft")
        self.assertTrue(stored.itinerary)
        self.assertTrue(stored.review_reports)

        replay = await self.submit(
            "/api/narration",
            "Đồng ý tạo kế hoạch",
            action="approve_plan",
            proposal_id=proposal["proposal_id"],
        )
        self.assertLess(replay.status_code, 500)
        self.assertEqual(
            [str(row.trip_id) for row in await self.owned_trips()], [cards[0]["trip_id"]]
        )

    async def test_edit_issues_new_proposal_and_cancelled_id_cannot_execute(self):
        original = await self.proposal(self.full_question())
        edited = await self.proposal("Đổi ngân sách thành 4 triệu đồng.")
        self.assertNotEqual(edited["proposal_id"], original["proposal_id"])
        self.assertEqual(edited["plans"][0]["budget_total_vnd"], 4_000_000)

        superseded = await self.submit(
            "/api/narration", "Đồng ý", action="approve_plan", proposal_id=original["proposal_id"]
        )
        self.assertLess(superseded.status_code, 500)
        self.assertEqual(await self.owned_trips(), [])

        cancelled = await self.finish(
            await self.submit(
                "/api/narration/runs",
                "Huỷ",
                action="cancel_plan",
                proposal_id=edited["proposal_id"],
            )
        )
        self.assertEqual(cancelled["status"], "completed")
        self.assertEqual(await self.owned_trips(), [])
        replay = await self.submit(
            "/api/narration", "Đồng ý", action="approve_plan", proposal_id=edited["proposal_id"]
        )
        self.assertLess(replay.status_code, 500)
        self.assertEqual(await self.owned_trips(), [])

    async def test_other_user_cannot_approve_or_poll_an_existing_run_or_read_messages(self):
        launched = await self.submit("/api/narration/runs", self.full_question())
        job = await self.finish(launched)
        proposal = job["result"].get("plan_proposal")
        self.assertIsNotNone(proposal, job["result"])
        foreign = await self.login("other@example.test")
        denied = await self.submit(
            "/api/narration",
            "Đồng ý tạo kế hoạch",
            headers=foreign,
            action="approve_plan",
            proposal_id=proposal["proposal_id"],
        )
        self.assertEqual(denied.status_code, 404)
        denied_poll = await self.client.get(
            f"/api/narration/runs/{job['run_id']}",
            params={"destination_id": "da-lat"},
            headers=foreign,
        )
        self.assertEqual(denied_poll.status_code, 404)
        denied_messages = await self.client.get(
            f"/api/agent-sessions/{self.session_id}/messages", headers=foreign
        )
        self.assertEqual(denied_messages.status_code, 404)
        self.assertEqual(await self.owned_trips(), [])

    async def test_missing_destination_does_not_inherit_the_scope_picker(self):
        question = self.full_question(destination="một điểm đến mà tôi chưa chọn")
        result = await self.submit("/api/narration", question)
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        self.assertEqual(body["status"], "needs_clarification", body)
        self.assertIsNone(body.get("plan_proposal"))
        self.assertRegex(body["answer"].casefold(), r"điểm đến|địa điểm|đà lạt|nha trang")
        self.assertEqual(await self.owned_trips(), [])

    async def test_missing_required_fields_are_clarified_independently(self):
        supplied_dates = f"từ {self.start:%d/%m/%Y} đến {self.end:%d/%m/%Y}"
        for fragment, label in (
            (supplied_dates, r"ngày|thời gian"),
            ("cho 2 người lớn", r"người|khách|thành viên"),
            ("ngân sách 5 triệu đồng", r"ngân sách|chi phí"),
            ("chỗ ở tự động", r"chỗ ở|lưu trú|khách sạn"),
        ):
            with self.subTest(missing=fragment):
                session = await self.client.post(
                    "/api/agent-sessions",
                    json={"destination_id": "da-lat"},
                    headers=self.owner_headers,
                )
                self.assertEqual(session.status_code, 201)
                result = await self.submit(
                    "/api/narration",
                    self.full_question().replace(fragment, ""),
                    agent_session_id=session.json()["agent_session_id"],
                )
                self.assertEqual(result.status_code, 200, result.text)
                body = result.json()
                self.assertEqual(body["status"], "needs_clarification", body)
                self.assertIsNone(body.get("plan_proposal"))
                self.assertRegex(body["answer"].casefold(), label)
                self.assertEqual(await self.owned_trips(), [])

    async def test_unsupported_destination_is_not_replaced_by_a_supported_one(self):
        job = await self.finish(
            await self.submit("/api/narration/runs", self.full_question(destination="Hà Nội"))
        )
        body = job["result"]
        self.assertEqual(body["status"], "unsupported", body)
        self.assertIsNone(body.get("plan_proposal"))
        self.assertIn("Đà Lạt", body["answer"])
        self.assertIn("Nha Trang", body["answer"])
        self.assertEqual(await self.owned_trips(), [])

    async def test_only_over_limit_count_prevents_an_otherwise_complete_proposal(self):
        question = self.full_question().replace("Lập kế hoạch", "Lập 4 kế hoạch khác nhau")
        response = await self.submit("/api/narration", question)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIsNone(body.get("plan_proposal"))
        self.assertRegex(
            (body.get("answer") or "").casefold(), r"(?:tối đa|nhiều nhất|maximum|at most).*3"
        )
        self.assertEqual(await self.owned_trips(), [])

    async def test_two_destinations_and_text_approval_produce_two_independent_drafts(self):
        question = f"Tạo 2 kế hoạch: 1. {self.full_question()} 2. {self.full_question('Nha Trang')}"
        proposal = await self.proposal(question)
        self.assertEqual(proposal["plan_count"], 2)
        self.assertEqual(
            [plan["destination_id"] for plan in proposal["plans"]], ["da-lat", "nha-trang"]
        )
        job = await self.finish_plan_job(
            await self.finish(await self.submit("/api/narration/runs", "Đồng ý, tạo đi."))
        )
        cards = job["created_plans"]
        self.assertEqual([card["destination_id"] for card in cards], ["da-lat", "nha-trang"])
        self.assertTrue(all(card["itinerary_confirmation"] == "draft" for card in cards))
        self.assertEqual(len({card["trip_id"] for card in cards}), 2)
        self.assertEqual(
            {str(row.trip_id) for row in await self.owned_trips()},
            {card["trip_id"] for card in cards},
        )

    async def test_three_same_destination_variations_have_distinct_primary_pois(self):
        question = self.full_question().replace(
            "Lập kế hoạch", "Lập 3 kế hoạch khác nhau cho cùng một chuyến"
        )
        proposal = await self.proposal(question)
        self.assertEqual(proposal["plan_count"], 3)
        self.assertEqual([plan["destination_id"] for plan in proposal["plans"]], ["da-lat"] * 3)
        job = await self.finish_plan_job(
            await self.finish(await self.submit("/api/narration/runs", "Đồng ý, tạo đi."))
        )
        cards = job["created_plans"]
        self.assertEqual(len(cards), 3)
        rows = await self.owned_trips()
        self.assertEqual({str(row.trip_id) for row in rows}, {card["trip_id"] for card in cards})
        signatures = set()
        for row in rows:
            state = TripState.model_validate(row.state_json)
            self.assertEqual(state.itinerary_confirmation, "draft")
            self.assertTrue(state.itinerary)
            visits = frozenset(
                slot["poi_id"]
                for day in state.itinerary["itinerary"]["days"]
                for slot in day["slots"]
                if slot.get("poi_id") and not (slot.get("slot_role") or "").startswith("lodging_")
            )
            self.assertTrue(visits)
            signatures.add(visits)
        self.assertEqual(len(signatures), 3, signatures)

    async def test_chat_reload_hydrates_current_trip_and_hides_deleted_missing_or_foreign_trip(
        self,
    ):
        now = datetime.now(UTC)
        trip_id, foreign_id, missing_id = uuid4(), uuid4(), uuid4()
        stamp = now.isoformat()

        def snapshot(reference_id):
            return {
                "trip_id": str(reference_id),
                "title": "Snapshot title",
                "destination_id": "da-lat",
                "start_date": "2026-12-20",
                "end_date": "2026-12-22",
                "status": "draft",
                "itinerary_confirmation": "draft",
                "budget_total_vnd": 2_000_000,
                "created_at": stamp,
            }

        async with self.database() as db:
            trip = TripStateModel(
                trip_id=trip_id,
                user_id=self.owner_id,
                destination_id="da-lat",
                title="Tên đã đổi",
                start_date=date(2027, 2, 13),
                end_date=date(2027, 2, 15),
                status="planned",
                version=2,
                state_json=TripState(
                    itinerary_confirmation="confirmed",
                    profile=TripProfile(
                        route="plan",
                        destination_id="da-lat",
                        start_date=date(2027, 2, 13),
                        end_date=date(2027, 2, 15),
                        travelers=Travelers(adults=2),
                        budget_vnd=BudgetVnd(total=4_000_000),
                    ),
                ).model_dump(mode="json"),
                created_at=now,
                updated_at=now,
                expires_at=now + timedelta(days=30),
            )
            db.add(trip)
            db.add(
                TripStateModel(
                    trip_id=foreign_id,
                    user_id=self.other_id,
                    destination_id="da-lat",
                    title="Foreign private title",
                    status="draft",
                    version=1,
                    state_json={},
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=30),
                )
            )
            db.add(
                MessageModel(
                    message_id=uuid4(),
                    agent_session_id=UUID(self.session_id),
                    user_id=self.owner_id,
                    role="assistant",
                    content="Các kế hoạch của bạn",
                    metadata_json={
                        "created_plans": [
                            snapshot(ref) for ref in (trip_id, foreign_id, missing_id)
                        ]
                    },
                    created_at=now,
                )
            )
            await db.commit()

        async def cards_by_id():
            response = await self.client.get(
                f"/api/agent-sessions/{self.session_id}/messages", headers=self.owner_headers
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn("Foreign private title", response.text)
            message = response.json()["items"][0]
            cards = message.get("created_plans") or message["metadata_json"]["created_plans"]
            return {card["trip_id"]: card for card in cards}

        cards = await cards_by_id()
        live = cards[str(trip_id)]
        self.assertEqual(live["title"], "Tên đã đổi")
        self.assertEqual(live["status"], "planned")
        self.assertEqual(live["itinerary_confirmation"], "confirmed")
        self.assertEqual(live["start_date"], "2027-02-13")
        self.assertEqual(live["end_date"], "2027-02-15")
        self.assertEqual(live["budget_total_vnd"], 4_000_000)
        self.assertFalse(live["is_deleted"])
        self.assertTrue(cards[str(missing_id)]["is_deleted"])
        self.assertTrue(cards[str(foreign_id)]["is_deleted"])
        async with self.database() as db:
            trip = await db.get(TripStateModel, trip_id)
            self.assertIsNotNone(trip)
            trip.deleted_at = now
            await db.commit()
        self.assertTrue((await cards_by_id())[str(trip_id)]["is_deleted"])
