"""PostgreSQL integration tests for Task 4: ItineraryProposal API, row locking, and atomicity.

Runs against the isolated ``integration_test`` schema via ``IsolatedSupabaseIntegrationTestCase``.
Never runs DDL or modifies public schema.
"""

import asyncio
import unittest
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from sqlalchemy import func, select

from src.app import app
from src.core.setting import get_settings
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.itinerary_proposal.itinerary_proposal_dto import (
    ITINERARY_PROPOSAL_STORAGE_KEY,
    ConfirmItineraryProposalRequest,
)
from src.modules.itinerary_proposal.itinerary_proposal_service import ItineraryProposalService
from src.modules.trip.trip_dto import (
    CandidateDependency,
    CandidateReviewSummary,
    ItineraryCandidate,
    compute_itinerary_diff,
)
from src.modules.trip.trip_service import TripService
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import TripState
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_access_token,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase


def _profile() -> TripProfile:
    return TripProfile(
        destination_id="da-lat",
        start_date=date(2026, 8, 15),
        end_date=date(2026, 8, 15),
        travelers=Travelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=3_000_000),
        pace="moderate",
        interests=["nature"],
        language="vi",
        route="plan",
    )


def _slot(
    *,
    slot_id: str = "day1-slot1",
    poi_id: str = "da-lat:poi:ho-xuan-huong",
    poi_name: str = "Hồ Xuân Hương",
    cost_vnd: int = 120_000,
    start_time: time = time(9, 0),
    end_time: time = time(10, 30),
) -> SlotDTO:
    return SlotDTO(
        slot_id=slot_id,
        poi_id=poi_id,
        poi_name=poi_name,
        destination_id="da-lat",
        start_time=start_time,
        end_time=end_time,
        cost_vnd=cost_vnd,
        price_status="verified",
        cost_source="poi_catalog",
        travel_minutes_from_prev=0,
        travel_status="verified",
        is_outdoor=True,
    )


def _itinerary(trip_id: UUID, slots: tuple[SlotDTO, ...] | None = None) -> ItineraryDTO:
    return ItineraryDTO(
        trip_id=str(trip_id),
        destination_id="da-lat",
        days=(DayPlanDTO(day_number=1, date=date(2026, 8, 15), slots=slots or (_slot(),)),),
    )


def _validation(total_cost_vnd: int = 120_000) -> ValidationResult:
    return ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=total_cost_vnd,
            has_incomplete_budget=False,
            total_activity_minutes={1: 90},
            total_walking_distance_m={1: 400},
            unverified_walking_legs=0,
        ),
    )


def _candidate(
    *,
    session_id: UUID,
    operation: str = "create",
    target_trip_id: UUID | None = None,
    base_version: int | None = None,
    before_itinerary: ItineraryDTO | None = None,
    slots: tuple[SlotDTO, ...] | None = None,
    dependencies: tuple[CandidateDependency, ...] = (),
) -> ItineraryCandidate:
    candidate_id = uuid4()
    effective_trip_id = target_trip_id if operation == "update" and target_trip_id else candidate_id
    itin = _itinerary(effective_trip_id, slots=slots)
    total_cost = sum(s.cost_vnd or 0 for d in itin.days for s in d.slots)
    val = _validation(total_cost_vnd=total_cost)
    diff = compute_itinerary_diff(before_itinerary, itin, val)
    return ItineraryCandidate(
        candidate_id=candidate_id,
        run_id=uuid4(),
        session_id=session_id,
        destination_id="da-lat",
        operation=operation,  # type: ignore[arg-type]
        title="Đà Lạt cuối tuần",
        profile=_profile(),
        itinerary=itin,
        diff=diff,
        validation=val,
        review=CandidateReviewSummary(
            review_round=1,
            review_complete=True,
            requires_user_attention=False,
            has_high_findings=False,
            reports=(),
        ),
        planner_rounds=1,
        target_trip_id=target_trip_id,
        base_version=base_version,
        dependencies=dependencies,
    )


class ItineraryProposalIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.user_a = f"prop-a-{uuid.uuid4().hex[:8]}"
        self.user_b = f"prop-b-{uuid.uuid4().hex[:8]}"
        await self.create_test_users(self.user_a, self.user_b)

        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
        )
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.middleware_settings_patch = patch("src.app.get_settings", return_value=settings)
        self.middleware_settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.middleware_settings_patch.stop()
        self.settings_patch.stop()
        await super().asyncTearDown()

    def headers(self, subject: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_access_token(subject, 'user')}"}

    def auth_user(self, subject: str) -> AuthenticatedUser:
        return AuthenticatedUser(
            user_id=subject,
            role="user",
            jti=f"jti-{subject}",
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

    async def _create_assistant_session(self, subject: str) -> UUID:
        resp = await self.client.post(
            "/api/assistant-chat/sessions",
            headers=self.headers(subject),
            json={"title": "Lập lịch Đà Lạt"},
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        return UUID(resp.json()["agent_session_id"])

    async def _issue_proposal(
        self, subject: str, session_id: UUID, candidate: ItineraryCandidate
    ) -> dict[str, Any]:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            service = ItineraryProposalService(db)
            proposal = await service.issue(self.auth_user(subject), session_id, candidate)
            return proposal.model_dump(mode="json")

    async def _count_trips(self, subject: str) -> int:
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            count = await db.scalar(
                select(func.count())
                .select_from(TripStateModel)
                .where(
                    TripStateModel.user_id == subject,
                    TripStateModel.deleted_at.is_(None),
                )
            )
            return int(count or 0)

    async def test_two_confirms_commit_once(self) -> None:
        session_id = await self._create_assistant_session(self.user_a)
        candidate = _candidate(session_id=session_id, operation="create")
        proposal = await self._issue_proposal(self.user_a, session_id, candidate)
        proposal_id = proposal["proposal_id"]

        # Preview must NOT have created any trip row
        self.assertEqual(await self._count_trips(self.user_a), 0)

        # Public history exposes preview without internal storage key
        hist = await self.client.get(
            f"/api/agent-sessions/{session_id}/messages",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(hist.status_code, 200, hist.text)
        self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, hist.text)
        self.assertEqual(hist.json()["items"][0]["itinerary_proposal"]["proposal_id"], proposal_id)

        # Two concurrent confirms with DIFFERENT idempotency keys: exactly one succeeds (200),
        # the other gets 409, and exactly 1 trip row is persisted.
        async def post_confirm(idem_key: str) -> httpx.Response:
            return await self.client.post(
                f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
                headers=self.headers(self.user_a),
                json={
                    "revision": proposal["revision"],
                    "digest": proposal["digest"],
                    "idempotency_key": idem_key,
                },
            )

        r1, r2 = await asyncio.gather(
            post_confirm("concurrent-confirm-key-1"),
            post_confirm("concurrent-confirm-key-2"),
        )
        statuses = sorted([r1.status_code, r2.status_code])
        self.assertEqual(statuses, [200, 409], f"Unexpected statuses: {r1.text} | {r2.text}")
        self.assertEqual(await self._count_trips(self.user_a), 1)

        winner = r1 if r1.status_code == 200 else r2
        self.assertEqual(winner.json()["proposal"]["status"], "applied")
        self.assertEqual(winner.json()["proposal"]["result_trip_id"], str(candidate.candidate_id))
        self.assertEqual(winner.json()["version"], 1)

        # Also verify concurrent confirms on an UPDATE proposal increment version exactly once
        trip_id = UUID(winner.json()["proposal"]["result_trip_id"])
        second_slot = _slot(
            slot_id="day1-slot2",
            poi_id="da-lat:poi:thung-lung-tinh-yeu",
            poi_name="Thung Lũng Tình Yêu",
            start_time=time(11, 0),
            end_time=time(12, 30),
        )
        update_cand = _candidate(
            session_id=session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=1,
            before_itinerary=candidate.itinerary,
            slots=(_slot(), second_slot),
        )
        update_prop = await self._issue_proposal(self.user_a, session_id, update_cand)
        up_id = update_prop["proposal_id"]

        async def post_update(idem_key: str) -> httpx.Response:
            return await self.client.post(
                f"/api/agent-sessions/{session_id}/itinerary-proposals/{up_id}/confirm",
                headers=self.headers(self.user_a),
                json={
                    "revision": update_prop["revision"],
                    "digest": update_prop["digest"],
                    "idempotency_key": idem_key,
                },
            )

        u1, u2 = await asyncio.gather(
            post_update("update-same-key-001"),
            post_update("update-same-key-001"),
        )
        self.assertEqual(u1.status_code, 200, u1.text)
        self.assertEqual(u2.status_code, 200, u2.text)
        self.assertEqual(u1.json()["version"], 2)
        self.assertEqual(u2.json()["version"], 2)
        self.assertEqual(await self._count_trips(self.user_a), 1)

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            trip_row = await TripService(db).get_trip(self.user_a, trip_id)
            self.assertEqual(trip_row.version, 2)

    async def test_disconnect_after_commit_replay(self) -> None:
        session_id = await self._create_assistant_session(self.user_a)
        candidate = _candidate(session_id=session_id, operation="create")
        proposal = await self._issue_proposal(self.user_a, session_id, candidate)
        proposal_id = proposal["proposal_id"]

        payload = {
            "revision": proposal["revision"],
            "digest": proposal["digest"],
            "idempotency_key": "disconnect-replay-key-001",
        }
        first = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
            headers=self.headers(self.user_a),
            json=payload,
        )
        self.assertEqual(first.status_code, 200, first.text)

        # Client simulates lost response and retries exact confirm payload
        replay = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
            headers=self.headers(self.user_a),
            json=payload,
        )
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(
            first.json()["proposal"]["result_trip_id"],
            replay.json()["proposal"]["result_trip_id"],
        )
        self.assertEqual(first.json()["version"], replay.json()["version"])
        self.assertEqual(await self._count_trips(self.user_a), 1)

        # Reusing the same idempotency_key with a different payload must return 409
        mismatched = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
            headers=self.headers(self.user_a),
            json={**payload, "acknowledge_high_findings": True},
        )
        self.assertEqual(mismatched.status_code, 409, mismatched.text)
        self.assertEqual(await self._count_trips(self.user_a), 1)

    async def test_cancel_confirm_race(self) -> None:
        session_id = await self._create_assistant_session(self.user_a)
        candidate = _candidate(session_id=session_id, operation="create")
        proposal = await self._issue_proposal(self.user_a, session_id, candidate)
        proposal_id = proposal["proposal_id"]

        confirm_req = self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/confirm",
            headers=self.headers(self.user_a),
            json={
                "revision": proposal["revision"],
                "digest": proposal["digest"],
                "idempotency_key": "race-confirm-key-001",
            },
        )
        cancel_req = self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}/cancel",
            headers=self.headers(self.user_a),
        )
        confirm_resp, cancel_resp = await asyncio.gather(confirm_req, cancel_req)
        self.assertEqual(cancel_resp.status_code, 200, cancel_resp.text)

        trip_count = await self._count_trips(self.user_a)
        final_get = await self.client.get(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{proposal_id}",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(final_get.status_code, 200, final_get.text)
        final_status = final_get.json()["status"]

        if confirm_resp.status_code == 200:
            # Confirm won: cancel MUST report applied (never cancelled) and exactly 1 trip exists
            self.assertEqual(cancel_resp.json()["status"], "applied")
            self.assertEqual(final_status, "applied")
            self.assertEqual(trip_count, 1)
        else:
            # Cancel won: confirm MUST fail with 409 and zero trips exist
            self.assertEqual(confirm_resp.status_code, 409, confirm_resp.text)
            self.assertEqual(cancel_resp.json()["status"], "cancelled")
            self.assertEqual(final_status, "cancelled")
            self.assertEqual(trip_count, 0)

    async def test_trip_deleted_or_changed(self) -> None:
        session_id = await self._create_assistant_session(self.user_a)
        # Create an initial trip in PostgreSQL
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            trip_row = await TripService(db).create_trip(
                self.user_a,
                destination_id="da-lat",
                title="Chuyến gốc",
                start_date=date(2026, 8, 15),
                end_date=date(2026, 8, 15),
                status="planned",
                state_json=TripState(profile=_profile()).model_dump(mode="json"),
            )
            trip_id = trip_row.trip_id

        # 1. Version bumped before confirm -> 409
        cand_v1 = _candidate(
            session_id=session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=1,
        )
        prop_v1 = await self._issue_proposal(self.user_a, session_id, cand_v1)

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            await TripService(db).update_trip_title(
                self.user_a, trip_id, expected_version=1, title="Đã đổi tiêu đề"
            )

        conflict_changed = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{prop_v1['proposal_id']}/confirm",
            headers=self.headers(self.user_a),
            json={
                "revision": prop_v1["revision"],
                "digest": prop_v1["digest"],
                "idempotency_key": "confirm-after-version-bump",
            },
        )
        self.assertEqual(conflict_changed.status_code, 409, conflict_changed.text)

        # 2. Trip soft-deleted before confirm -> 409
        cand_v2 = _candidate(
            session_id=session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=2,
        )
        prop_v2 = await self._issue_proposal(self.user_a, session_id, cand_v2)

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            await TripService(db).delete_trip(self.user_a, trip_id)

        conflict_deleted = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{prop_v2['proposal_id']}/confirm",
            headers=self.headers(self.user_a),
            json={
                "revision": prop_v2["revision"],
                "digest": prop_v2["digest"],
                "idempotency_key": "confirm-after-trip-delete",
            },
        )
        self.assertEqual(conflict_deleted.status_code, 409, conflict_deleted.text)
        self.assertEqual(await self._count_trips(self.user_a), 0)

        # Proposal status must still be awaiting_confirmation (never falsely marked applied)
        still_waiting = await self.client.get(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{prop_v2['proposal_id']}",
            headers=self.headers(self.user_a),
        )
        self.assertEqual(still_waiting.status_code, 200)
        self.assertEqual(still_waiting.json()["status"], "awaiting_confirmation")

    async def test_failure_rolls_back_trip_and_marker(self) -> None:
        session_id = await self._create_assistant_session(self.user_a)
        candidate = _candidate(session_id=session_id, operation="create")
        proposal = await self._issue_proposal(self.user_a, session_id, candidate)
        proposal_id = UUID(proposal["proposal_id"])

        # Trigger a failure right AFTER TripService.apply_itinerary_candidate flushes the new trip
        # row into the active PostgreSQL transaction, before commit().
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            orig_commit = db.commit

            async def failing_commit() -> None:
                raise RuntimeError("Simulated commit failure after trip flush")

            db.commit = failing_commit  # type: ignore[method-assign]
            service = ItineraryProposalService(db)
            with self.assertRaises(RuntimeError):
                await service.confirm(
                    self.auth_user(self.user_a),
                    session_id,
                    proposal_id,
                    ConfirmItineraryProposalRequest(
                        revision=proposal["revision"],
                        digest=proposal["digest"],
                        idempotency_key="confirm-rollback-key-001",
                    ),
                )
            db.commit = orig_commit  # type: ignore[method-assign]

        # Verify BOTH trip_states INSERT and message applied marker were rolled back in PostgreSQL!
        self.assertEqual(await self._count_trips(self.user_a), 0)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            msg = await db.scalar(
                select(MessageModel).where(MessageModel.message_id == proposal_id)
            )
            self.assertIsNotNone(msg)
            assert msg is not None
            storage = msg.metadata_json[ITINERARY_PROPOSAL_STORAGE_KEY]
            self.assertEqual(storage["status"], "awaiting_confirmation")
            self.assertIsNone(storage["result_trip_id"])
            self.assertIsNone(storage["confirm_receipt"])

    async def test_chat_update_preview_supersedes_old_content_without_trip_write(self):
        from unittest.mock import AsyncMock

        from src.modules.trip.trip_dto import CandidatePreparationResult, ItineraryUpdateIntent

        session_id = await self._create_assistant_session(self.user_a)
        trip_id = uuid4()
        before = _itinerary(trip_id)
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as db:
            db.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=self.user_a,
                    destination_id="da-lat",
                    status="planned",
                    version=1,
                    state_json=TripState(
                        profile=_profile(), itinerary={"itinerary": before.model_dump(mode="json")}
                    ).model_dump(mode="json"),
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=10),
                )
            )
            await db.commit()
        candidate = _candidate(
            session_id=session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=1,
            before_itinerary=before,
            slots=(_slot(start_time=time(10), end_time=time(11)),),
        )
        first = await self._issue_proposal(self.user_a, session_id, candidate)
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(
                return_value=CandidatePreparationResult(status="ready", candidate=candidate)
            )
            async with self.test_sessionmaker() as db:
                _, second = await ItineraryProposalService(db).prepare_chat_update(
                    self.auth_user(self.user_a),
                    session_id,
                    trip_id=trip_id,
                    base_version=1,
                    destination_id="da-lat",
                    content="Đổi giờ ngày 1",
                    intent=ItineraryUpdateIntent(target_days=(1,)),
                    language="vi",
                )
            self.assertEqual(second.revision, first["revision"] + 1)
            async with self.test_sessionmaker() as db:
                row = await TripService(db).get_trip(self.user_a, trip_id)
                self.assertEqual(row.version, 1)
                self.assertEqual(
                    row.state_json["itinerary"]["itinerary"], before.model_dump(mode="json")
                )
        old = await self.client.post(
            f"/api/agent-sessions/{session_id}/itinerary-proposals/{first['proposal_id']}/confirm",
            headers=self.headers(self.user_a),
            json={
                "revision": first["revision"],
                "digest": first["digest"],
                "idempotency_key": "old-preview-denied-001",
            },
        )
        self.assertEqual(old.status_code, 409, old.text)

    async def test_companion_update_preview_is_bound_to_route_and_survives_history(self):
        from contextlib import asynccontextmanager
        from typing import Annotated
        from unittest.mock import AsyncMock

        from fastapi import Depends
        from sqlalchemy.ext.asyncio import AsyncSession

        from src.agentic.workflows.trip_companion.graph import CompanionOutput
        from src.db import get_db
        from src.middlewares.auth_middleware import CurrentUser
        from src.modules.trip.trip_dto import CandidatePreparationResult, ItineraryUpdateIntent
        from src.modules.trip_companion import companion_runs
        from src.modules.trip_companion.companion_router import get_trip_companion_service
        from src.modules.trip_companion.companion_service import TripCompanionService

        self.addCleanup(companion_runs.COMPANION_RUNS.clear)
        self.addCleanup(companion_runs.RESERVED.clear)
        trip_id = uuid4()
        before = _itinerary(trip_id)
        now = datetime.now(UTC)
        async with self.test_sessionmaker() as db:
            db.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=self.user_a,
                    destination_id="da-lat",
                    status="planned",
                    version=1,
                    created_at=now,
                    updated_at=now,
                    expires_at=now + timedelta(days=10),
                    state_json=TripState(
                        profile=_profile(), itinerary={"itinerary": before.model_dump(mode="json")}
                    ).model_dump(mode="json"),
                )
            )
            await db.commit()

        class Graph:
            async def run(self, data, on_stage):
                return CompanionOutput(
                    status="completed",
                    answer="Preparing",
                    update_intent=ItineraryUpdateIntent(target_days=(1,)),
                )

        @asynccontextmanager
        async def graph_factory(*args):
            yield Graph()

        @asynccontextmanager
        async def sessions():
            async with self.test_sessionmaker() as db:
                yield db

        async def override(db: Annotated[AsyncSession, Depends(get_db)], user: CurrentUser):
            return TripCompanionService(
                db,
                user=user,
                session_factory=sessions,
                graph_factory=graph_factory,
                runtime_factory=lambda **kwargs: object(),
            )

        app.dependency_overrides[get_trip_companion_service] = override
        self.addCleanup(app.dependency_overrides.pop, get_trip_companion_service, None)
        prepared_candidates = []

        async def prepare(user, request, *, session_id):
            self.assertEqual(user.user_id, self.user_a)
            self.assertEqual(
                (request.target_trip_id, request.base_version, request.target_days),
                (trip_id, 1, (1,)),
            )
            candidate = _candidate(
                session_id=session_id,
                operation="update",
                target_trip_id=trip_id,
                base_version=1,
                before_itinerary=before,
                slots=(_slot(start_time=time(10), end_time=time(11)),),
            )
            prepared_candidates.append(candidate)
            return CandidatePreparationResult(status="ready", candidate=candidate)

        base = f"/api/trips/{trip_id}/companion"
        with patch("src.modules.trip.trip_planning_service.TripPlanningService") as planner:
            planner.return_value.prepare_candidate = AsyncMock(side_effect=prepare)
            start = await self.client.post(
                base + "/runs",
                headers=self.headers(self.user_a),
                json={"content": "Dời giờ ngày 1", "client_turn_id": "companion-update-001"},
            )
            self.assertEqual(start.status_code, 202, start.text)
            run_id = UUID(start.json()["run_id"])
            await asyncio.wait_for(companion_runs.COMPANION_RUNS[run_id].task, timeout=30)
            poll = await self.client.get(
                base + f"/runs/{run_id}", headers=self.headers(self.user_a)
            )
            self.assertEqual(poll.json()["status"], "completed", poll.text)
            proposal = poll.json()["assistant_message"]["itinerary_proposal"]
            self.assertEqual(proposal["target_trip_id"], str(trip_id))
            self.assertEqual(proposal["operation"], "update")
            async with self.test_sessionmaker() as db:
                row = await TripService(db).get_trip(self.user_a, trip_id)
                self.assertEqual(row.version, 1)
                self.assertEqual(
                    row.state_json["itinerary"]["itinerary"], before.model_dump(mode="json")
                )
            history = await self.client.get(base + "/messages", headers=self.headers(self.user_a))
            replies = [m for m in history.json()["items"] if m["role"] == "assistant"]
            self.assertEqual(len(replies), 1)
            self.assertEqual(
                replies[0]["itinerary_proposal"]["proposal_id"], proposal["proposal_id"]
            )
            self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, history.text)
            denied = await self.client.get(
                base + f"/runs/{run_id}", headers=self.headers(self.user_b)
            )
            self.assertEqual(denied.status_code, 404)
            companion_runs.COMPANION_RUNS.clear()
            replay = await self.client.post(
                base + "/runs",
                headers=self.headers(self.user_a),
                json={"content": "Dời giờ ngày 1", "client_turn_id": "companion-update-001"},
            )
            self.assertEqual(
                replay.json()["assistant_message"]["itinerary_proposal"]["proposal_id"],
                proposal["proposal_id"],
            )
            planner.return_value.prepare_candidate.assert_awaited_once()
            saved = await self.client.post(
                f"/api/agent-sessions/{proposal['session_id']}/itinerary-proposals/{proposal['proposal_id']}/confirm",
                headers=self.headers(self.user_a),
                json={
                    "revision": proposal["revision"],
                    "digest": proposal["digest"],
                    "idempotency_key": "companion-save-001",
                },
            )
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["version"], 2)


if __name__ == "__main__":
    unittest.main()
