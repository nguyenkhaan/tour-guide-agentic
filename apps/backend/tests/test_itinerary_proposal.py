"""Unit tests for Task 4: ItineraryProposalService, atomic apply, and public projection."""

import unittest
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient

from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.agent_sessions import AgentSessionModel
from src.models.messages import MessageModel
from src.models.trip_states import TripStateModel
from src.modules.conversation.conversation_service import ConversationService
from src.modules.itinerary_proposal.itinerary_proposal_dto import (
    ITINERARY_PROPOSAL_STORAGE_KEY,
    ConfirmItineraryProposalRequest,
    compute_proposal_digest,
    project_public_proposal,
)
from src.modules.itinerary_proposal.itinerary_proposal_service import (
    PROPOSAL_TTL,
    ItineraryProposalService,
)
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
    trip_profile_digest,
)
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
from src.shared.memory_dto import MemoryItemResponse
from src.shared.review_dto import ReviewFindingResponse, ReviewReportResponse
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import TripState


def _make_user(user_id: str = "user-a", jti: str = "jti-a-1") -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )


def _make_profile(destination_id: str = "da-lat") -> TripProfile:
    return TripProfile(
        destination_id=destination_id,
        start_date=date(2026, 7, 10),
        end_date=date(2026, 7, 10),
        travelers=Travelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=3_000_000),
        pace="moderate",
        interests=["nature"],
        language="vi",
        route="plan",
    )


def _make_slot(
    *,
    slot_id: str = "day1-slot1",
    poi_id: str = "da-lat:poi:ho-xuan-huong",
    poi_name: str = "Hồ Xuân Hương",
    cost_vnd: int = 100_000,
    start_time: time = time(8, 30),
    end_time: time = time(10, 0),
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


def _make_itinerary(trip_id: UUID, slots: tuple[SlotDTO, ...] | None = None) -> ItineraryDTO:
    slot_tuple = slots or (_make_slot(),)
    return ItineraryDTO(
        trip_id=str(trip_id),
        destination_id="da-lat",
        days=(DayPlanDTO(day_number=1, date=date(2026, 7, 10), slots=slot_tuple),),
    )


def _make_validation(total_cost_vnd: int = 100_000) -> ValidationResult:
    return ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=total_cost_vnd,
            has_incomplete_budget=False,
            total_activity_minutes={1: 90},
            total_walking_distance_m={1: 500},
            unverified_walking_legs=0,
        ),
    )


def _make_candidate(
    *,
    session_id: UUID,
    operation: str = "create",
    target_trip_id: UUID | None = None,
    base_version: int | None = None,
    before_itinerary: ItineraryDTO | None = None,
    slots: tuple[SlotDTO, ...] | None = None,
    dependencies: tuple[CandidateDependency, ...] = (),
    has_high_findings: bool = False,
) -> ItineraryCandidate:
    candidate_id = uuid4()
    itinerary_trip_id = target_trip_id if operation == "update" and target_trip_id else candidate_id
    itinerary = _make_itinerary(itinerary_trip_id, slots=slots)
    total_cost = sum(s.cost_vnd or 0 for d in itinerary.days for s in d.slots)
    validation = _make_validation(total_cost_vnd=total_cost)
    diff = compute_itinerary_diff(before_itinerary, itinerary, validation)
    reports: tuple[ReviewReportResponse, ...] = ()
    if has_high_findings:
        reports = (
            ReviewReportResponse(
                reviewer="safety_reviewer",
                verdict="request_changes",
                findings=(
                    ReviewFindingResponse(
                        slot_ref=itinerary.days[0].slots[0].slot_id,
                        severity="high",
                        rule="outdoor_heavy_rain",
                        message="Heavy rain expected at outdoor stop.",
                        suggestion="Move to an indoor stop.",
                    ),
                ),
            ),
        )
    review = CandidateReviewSummary(
        review_round=1,
        review_complete=True,
        requires_user_attention=has_high_findings,
        has_high_findings=has_high_findings,
        reports=reports,
    )
    return ItineraryCandidate(
        candidate_id=candidate_id,
        run_id=uuid4(),
        session_id=session_id,
        destination_id="da-lat",
        operation=operation,  # type: ignore[arg-type]
        title="Đà Lạt 1 ngày",
        profile=_make_profile(),
        itinerary=itinerary,
        diff=diff,
        validation=validation,
        review=review,
        planner_rounds=1,
        target_trip_id=target_trip_id,
        base_version=base_version,
        dependencies=dependencies,
    )


class _InMemoryDB:
    """Lightweight transactional fake AsyncSession for offline unit tests."""

    def __init__(self) -> None:
        self.sessions: dict[UUID, AgentSessionModel] = {}
        self.messages: dict[UUID, MessageModel] = {}
        self.trips: dict[UUID, TripStateModel] = {}
        self.commits = 0
        self.rollbacks = 0
        self._pending: list[Any] = []
        self._fail_on_next_trip_flush = False

    def add(self, obj: Any) -> None:
        self._pending.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        self._pending.extend(objs)

    class _Nested:
        def __init__(self, db: "_InMemoryDB") -> None:
            self._db = db

        async def __aenter__(self) -> "_InMemoryDB._Nested":
            return self

        async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
            return None

    def begin_nested(self) -> "_InMemoryDB._Nested":
        return self._Nested(self)

    async def flush(self) -> None:
        for obj in list(self._pending):
            if isinstance(obj, TripStateModel):
                if self._fail_on_next_trip_flush:
                    self._fail_on_next_trip_flush = False
                    raise RuntimeError("Simulated DB flush failure")
                now = datetime.now(UTC)
                if obj.trip_id is None:
                    obj.trip_id = uuid4()
                if obj.created_at is None:
                    obj.created_at = now
                if obj.updated_at is None:
                    obj.updated_at = now
                if obj.expires_at is None:
                    obj.expires_at = now + timedelta(days=30)
                self.trips[obj.trip_id] = obj
            elif isinstance(obj, MessageModel):
                if obj.message_id is None:
                    obj.message_id = uuid4()
                if obj.created_at is None:
                    obj.created_at = datetime.now(UTC)
                self.messages[obj.message_id] = obj
            elif isinstance(obj, AgentSessionModel):
                self.sessions[obj.agent_session_id] = obj
        self._pending.clear()

    async def commit(self) -> None:
        await self.flush()
        self.commits += 1

    async def rollback(self) -> None:
        self._pending.clear()
        self.rollbacks += 1

    async def refresh(self, obj: Any) -> None:
        return None


class _FakeItineraryProposalService(ItineraryProposalService):
    """Subclasses row-lookup hooks to operate on _InMemoryDB without PostgreSQL SQL compilation."""

    def __init__(
        self,
        db: _InMemoryDB,
        *,
        memory_proposals: MemoryProposalService,
        trip_service: TripService | None = None,
        now_fn: Any = None,
    ) -> None:
        self._mem_db = db
        self._fake_trips = trip_service or _FakeTripService(db)
        super().__init__(
            db,  # type: ignore[arg-type]
            trip_service=self._fake_trips,
            memory_proposals=memory_proposals,
            now_fn=now_fn,
        )

    async def _lock_owned_session(self, session_id: UUID, user_id: str) -> AgentSessionModel:
        row = self._mem_db.sessions.get(session_id)
        if row is None or row.user_id != user_id:
            raise HTTPException(status_code=404, detail="Agent session not found")
        return row

    async def _get_owned_session(self, session_id: UUID, user_id: str) -> AgentSessionModel:
        return await self._lock_owned_session(session_id, user_id)

    async def _lock_proposal_message(
        self, session_id: UUID, proposal_id: UUID, user_id: str
    ) -> MessageModel:
        row = self._mem_db.messages.get(proposal_id)
        if (
            row is None
            or row.agent_session_id != session_id
            or row.user_id != user_id
            or row.role != "assistant"
        ):
            raise HTTPException(status_code=404, detail="Itinerary proposal not found")
        return row

    async def _get_proposal_message(
        self, session_id: UUID, proposal_id: UUID, user_id: str
    ) -> MessageModel:
        return await self._lock_proposal_message(session_id, proposal_id, user_id)

    async def _lock_session_proposal_messages(
        self, session_id: UUID, user_id: str
    ) -> list[MessageModel]:
        return sorted(
            [
                row
                for row in self._mem_db.messages.values()
                if row.agent_session_id == session_id
                and row.user_id == user_id
                and row.role == "assistant"
                and isinstance(row.metadata_json, dict)
                and ITINERARY_PROPOSAL_STORAGE_KEY in row.metadata_json
            ],
            key=lambda r: (r.created_at, r.message_id),
        )

    async def _lock_owned_trip(self, user_id: str, trip_id: UUID) -> TripStateModel | None:
        row = self._mem_db.trips.get(trip_id)
        if row is None or row.user_id != user_id or row.deleted_at is not None:
            return None
        return row

    async def _get_optional_owned_trip(self, user_id: str, trip_id: UUID) -> TripStateModel | None:
        return await self._lock_owned_trip(user_id, trip_id)

    async def _lock_memory_dependencies(self, user_id: str, memory_ids: tuple[UUID, ...]) -> None:
        return None


class _FakeTripService(TripService):
    def __init__(self, db: _InMemoryDB) -> None:
        super().__init__(db)  # type: ignore[arg-type]
        self._mem_db = db

    async def _lock_active_trip(self, user_id: str, trip_id: UUID) -> TripStateModel | None:
        row = self._mem_db.trips.get(trip_id)
        if row is None or row.user_id != user_id or row.deleted_at is not None:
            return None
        return row

    async def update_trip_state(
        self,
        user_id: str,
        trip_id: UUID,
        *,
        expected_version: int,
        state_json: Any,
        status: Any = None,
        title: str | None = None,
        destination_id: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        commit: bool = True,
    ) -> TripStateModel:
        row = self._mem_db.trips.get(trip_id)
        if row is None or row.user_id != user_id or row.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Trip not found")
        if row.version != expected_version:
            raise HTTPException(
                status_code=409, detail="Trip state has changed; reload it and try again"
            )
        if destination_id is not None and row.destination_id not in (None, destination_id):
            raise HTTPException(
                status_code=409, detail="Trip destination cannot be changed once it is set"
            )
        row.state_json = dict(state_json)
        row.version += 1
        row.updated_at = datetime.now(UTC)
        if status is not None:
            row.status = status
        if title is not None:
            row.title = title
        if destination_id is not None:
            row.destination_id = destination_id
        if start_date is not None:
            row.start_date = start_date
        if end_date is not None:
            row.end_date = end_date
        if commit:
            await self._mem_db.commit()
        return row


class ItineraryProposalUnitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.db = _InMemoryDB()
        self.user_a = _make_user("user-a", "jti-a-1")
        self.user_b = _make_user("user-b", "jti-b-1")
        self.session_id = uuid4()
        now = datetime.now(UTC)
        self.db.sessions[self.session_id] = AgentSessionModel(
            agent_session_id=self.session_id,
            user_id=self.user_a.user_id,
            destination_id=None,
            kind="assistant_chat",
            title="Hỏi kế hoạch",
            summary=None,
            status="active",
            created_at=now,
            updated_at=now,
            archived_at=None,
        )
        self.memory_store = MemoryProposalStore()
        self.memory_service = MagicMock(spec=MemoryService)
        self.memory_service.db = self.db
        self.memory_proposals = MemoryProposalService(self.memory_service, store=self.memory_store)
        self.current_now = now
        self.service = _FakeItineraryProposalService(
            self.db,
            memory_proposals=self.memory_proposals,
            now_fn=lambda: self.current_now,
        )

    async def test_confirm_applies_exact_preview_without_model(self) -> None:
        candidate = _make_candidate(session_id=self.session_id, operation="create")
        trips_before = len(self.db.trips)
        issued = await self.service.issue(self.user_a, self.session_id, candidate)

        self.assertEqual(issued.status, "awaiting_confirmation")
        self.assertEqual(issued.revision, 1)
        self.assertEqual(len(self.db.trips), trips_before)

        with patch(
            "src.modules.trip.trip_planning_service.create_planner_agent",
            side_effect=AssertionError("Planner must never run during proposal confirm"),
        ) as planner_mock:
            result = await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-create-001",
                ),
            )

        planner_mock.assert_not_called()
        self.assertEqual(result.proposal.status, "applied")
        self.assertEqual(result.proposal.result_trip_id, candidate.candidate_id)
        self.assertEqual(result.proposal.result_trip_version, 1)
        self.assertEqual(result.version, 1)
        self.assertIsNotNone(result.trip)
        assert result.trip is not None
        self.assertEqual(result.trip.trip_id, candidate.candidate_id)
        self.assertEqual(len(self.db.trips) - trips_before, 1)

        stored_trip = self.db.trips[candidate.candidate_id]
        stored_state = TripState.model_validate(stored_trip.state_json)
        self.assertEqual(stored_state.itinerary_confirmation, "confirmed")
        assert stored_state.itinerary is not None
        self.assertEqual(
            stored_state.itinerary["itinerary"],
            candidate.itinerary.model_dump(mode="json"),
        )

    async def test_stale_digest_or_version_is_conflict(self) -> None:
        # 1. Wrong digest / revision on create proposal -> 409
        candidate = _make_candidate(session_id=self.session_id, operation="create")
        issued = await self.service.issue(self.user_a, self.session_id, candidate)
        bad_digest = "0" * 64
        with self.assertRaises(HTTPException) as ctx_digest:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=bad_digest,
                    idempotency_key="confirm-key-bad-digest",
                ),
            )
        self.assertEqual(ctx_digest.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx_rev:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision + 1,
                    digest=issued.digest,
                    idempotency_key="confirm-key-bad-rev",
                ),
            )
        self.assertEqual(ctx_rev.exception.status_code, 409)

        # 2. Tampered stored digest in DB (server recomputes canonical digest, never trusts blind copy)
        msg = self.db.messages[issued.proposal_id]
        tampered = dict(msg.metadata_json[ITINERARY_PROPOSAL_STORAGE_KEY])
        tampered["digest"] = bad_digest
        msg.metadata_json = {**msg.metadata_json, ITINERARY_PROPOSAL_STORAGE_KEY: tampered}
        with self.assertRaises(HTTPException) as ctx_tampered:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=bad_digest,
                    idempotency_key="confirm-key-tampered",
                ),
            )
        self.assertEqual(ctx_tampered.exception.status_code, 409)
        self.assertEqual(len(self.db.trips), 0)

        # 3. Stale base_version on update proposal -> 409
        trip_id = uuid4()
        before = _make_itinerary(trip_id)
        now = datetime.now(UTC)
        self.db.trips[trip_id] = TripStateModel(
            trip_id=trip_id,
            user_id=self.user_a.user_id,
            destination_id="da-lat",
            title="Chuyến cũ",
            start_date=date(2026, 7, 10),
            end_date=date(2026, 7, 10),
            status="planned",
            version=3,  # Bumped past base_version=2
            state_json=TripState(
                profile=_make_profile(),
                itinerary={
                    "itinerary": before.model_dump(mode="json"),
                    "validation": _make_validation().model_dump(mode="json"),
                },
                itinerary_confirmation="confirmed",
            ).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )
        new_slot = _make_slot(
            slot_id="day1-slot2",
            poi_id="da-lat:poi:thung-lung-tinh-yeu",
            poi_name="Thung Lũng Tình Yêu",
            start_time=time(10, 30),
            end_time=time(12, 0),
        )
        update_candidate = _make_candidate(
            session_id=self.session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=2,
            before_itinerary=before,
            slots=(_make_slot(), new_slot),
        )
        issued_update = await self.service.issue(self.user_a, self.session_id, update_candidate)
        with self.assertRaises(HTTPException) as ctx_ver:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued_update.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued_update.revision,
                    digest=issued_update.digest,
                    idempotency_key="confirm-key-stale-version",
                ),
            )
        self.assertEqual(ctx_ver.exception.status_code, 409)
        self.assertEqual(self.db.trips[trip_id].version, 3)

    async def test_cross_owner_session_trip_and_proposal_are_rejected(self) -> None:
        candidate = _make_candidate(session_id=self.session_id, operation="create")
        issued = await self.service.issue(self.user_a, self.session_id, candidate)

        # User B cannot get, confirm, or cancel user A's proposal
        with self.assertRaises(HTTPException) as ctx_get:
            await self.service.get(self.user_b, self.session_id, issued.proposal_id)
        self.assertEqual(ctx_get.exception.status_code, 404)

        with self.assertRaises(HTTPException) as ctx_confirm:
            await self.service.confirm(
                self.user_b,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-cross-owner",
                ),
            )
        self.assertEqual(ctx_confirm.exception.status_code, 404)

        with self.assertRaises(HTTPException) as ctx_cancel:
            await self.service.cancel(self.user_b, self.session_id, issued.proposal_id)
        self.assertEqual(ctx_cancel.exception.status_code, 404)

        # Even if an update candidate references user B's trip inside user A's session, confirm rejects it
        foreign_trip_id = uuid4()
        now = datetime.now(UTC)
        self.db.trips[foreign_trip_id] = TripStateModel(
            trip_id=foreign_trip_id,
            user_id=self.user_b.user_id,
            destination_id="da-lat",
            title="Foreign trip",
            status="planned",
            version=1,
            state_json=TripState(profile=_make_profile()).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )
        foreign_candidate = _make_candidate(
            session_id=self.session_id,
            operation="update",
            target_trip_id=foreign_trip_id,
            base_version=1,
        )
        issued_foreign = await self.service.issue(self.user_a, self.session_id, foreign_candidate)
        with self.assertRaises(HTTPException) as ctx_trip:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued_foreign.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued_foreign.revision,
                    digest=issued_foreign.digest,
                    idempotency_key="confirm-key-foreign-trip",
                ),
            )
        self.assertIn(ctx_trip.exception.status_code, (404, 409))
        self.assertEqual(self.db.trips[foreign_trip_id].version, 1)

    async def test_dependency_revoked_before_confirm(self) -> None:
        mem_id = uuid4()
        now = self.current_now
        dep = CandidateDependency(
            kind="memory",
            ref_id=mem_id,
            revision=now.isoformat(),
            binding_digest="abc123",
        )
        candidate = _make_candidate(
            session_id=self.session_id,
            operation="create",
            dependencies=(dep,),
        )
        issued = await self.service.issue(self.user_a, self.session_id, candidate)

        # Case 1: Memory deleted before confirm -> 409
        self.memory_service.get = AsyncMock(
            side_effect=HTTPException(status_code=404, detail="Memory item not found")
        )
        with self.assertRaises(HTTPException) as ctx_mem:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-revoked-mem",
                ),
            )
        self.assertEqual(ctx_mem.exception.status_code, 409)
        self.assertEqual(len(self.db.trips), 0)

        # Case 2: Memory updated_at changed before confirm -> 409
        self.memory_service.get = AsyncMock(
            return_value=MemoryItemResponse(
                memory_id=mem_id,
                kind="food_preference",
                scope="global",
                destination_id=None,
                value={"cuisine_or_dish": "vegetarian", "preference": "like"},
                source="user_explicit",
                consent_at=now,
                expires_at=now + timedelta(days=30),
                created_at=now,
                updated_at=now + timedelta(seconds=5),
            )
        )
        with self.assertRaises(HTTPException) as ctx_changed:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-changed-mem",
                ),
            )
        self.assertEqual(ctx_changed.exception.status_code, 409)

        # Case 3: Trip-only RAM constraint expires (15m) before 30m itinerary expiry -> 409
        trip_id = uuid4()
        profile = _make_profile()
        self.db.trips[trip_id] = TripStateModel(
            trip_id=trip_id,
            user_id=self.user_a.user_id,
            destination_id="da-lat",
            title="Chuyến Đà Lạt",
            start_date=profile.start_date,
            end_date=profile.end_date,
            status="planned",
            version=1,
            state_json=TripState(profile=profile).model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            expires_at=now + timedelta(days=30),
        )
        constraint_id = uuid4()
        trip_only_dep = CandidateDependency(
            kind="trip_only_constraint",
            ref_id=constraint_id,
            trip_id=trip_id,
            destination_id="da-lat",
            binding_digest=trip_profile_digest(profile),
            expires_at=now + timedelta(minutes=15),
        )
        update_cand = _make_candidate(
            session_id=self.session_id,
            operation="update",
            target_trip_id=trip_id,
            base_version=1,
            dependencies=(trip_only_dep,),
        )
        issued_trip_only = await self.service.issue(self.user_a, self.session_id, update_cand)
        with self.assertRaises(HTTPException) as ctx_trip_only:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued_trip_only.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued_trip_only.revision,
                    digest=issued_trip_only.digest,
                    idempotency_key="confirm-key-trip-only-missing",
                ),
            )
        self.assertEqual(ctx_trip_only.exception.status_code, 409)
        self.assertEqual(self.db.trips[trip_id].version, 1)

    async def test_replay_returns_original_result(self) -> None:
        candidate = _make_candidate(session_id=self.session_id, operation="create")
        trips_before = len(self.db.trips)
        issued = await self.service.issue(self.user_a, self.session_id, candidate)

        request = ConfirmItineraryProposalRequest(
            revision=issued.revision,
            digest=issued.digest,
            idempotency_key="confirm-key-replay-001",
        )
        with patch(
            "src.modules.trip.trip_planning_service.create_planner_agent",
            side_effect=AssertionError("Planner must not run"),
        ) as planner:
            first = await self.service.confirm(
                self.user_a, self.session_id, issued.proposal_id, request
            )
            replay = await self.service.confirm(
                self.user_a, self.session_id, issued.proposal_id, request
            )

        trips_after = len(self.db.trips)
        self.assertEqual(first.proposal.result_trip_id, replay.proposal.result_trip_id)
        self.assertEqual(first.version, replay.version)
        self.assertEqual(trips_after - trips_before, 1)
        planner.assert_not_called()

        # Reusing same idempotency key with a different payload -> 409
        with self.assertRaises(HTTPException) as ctx_mismatch:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-replay-001",
                    acknowledge_high_findings=True,
                ),
            )
        self.assertEqual(ctx_mismatch.exception.status_code, 409)

        # Different idempotency key after already applied -> 409
        with self.assertRaises(HTTPException) as ctx_dup:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued.revision,
                    digest=issued.digest,
                    idempotency_key="confirm-key-replay-different",
                ),
            )
        self.assertEqual(ctx_dup.exception.status_code, 409)

    async def test_generic_message_history_never_exposes_proposal_storage(self) -> None:
        private_dependency_ref = uuid4()
        candidate = _make_candidate(
            session_id=self.session_id,
            operation="create",
            dependencies=(
                CandidateDependency(
                    kind="memory",
                    ref_id=private_dependency_ref,
                    revision=self.current_now.isoformat(),
                    binding_digest="secret-hash-1234",
                ),
            ),
        )
        issued = await self.service.issue(self.user_a, self.session_id, candidate)

        # Inject forged internal keys + check projection on valid v1 proposal
        msg = self.db.messages[issued.proposal_id]
        msg.metadata_json = {
            **dict(msg.metadata_json),
            "language": "vi",
            "dependency_refs": [str(private_dependency_ref)],
            "jwt": "secret.jwt.token",
            "internal_candidate": {"secret": True},
        }
        projected = ConversationService._to_message_response(msg)
        history_response_text = projected.model_dump_json()

        self.assertNotIn("dependency_refs", history_response_text)
        self.assertNotIn(str(private_dependency_ref), history_response_text)
        self.assertNotIn("secret-hash-1234", history_response_text)
        self.assertNotIn("secret.jwt.token", history_response_text)
        self.assertNotIn("internal_candidate", history_response_text)
        self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, history_response_text)
        # Safe legacy metadata is preserved
        self.assertEqual(projected.metadata_json.get("language"), "vi")
        # Public preview IS readable via projection
        self.assertIsNotNone(projected.itinerary_proposal)
        assert projected.itinerary_proposal is not None
        self.assertEqual(projected.itinerary_proposal.proposal_id, issued.proposal_id)
        self.assertEqual(projected.itinerary_proposal.digest, issued.digest)

        # Unsupported schema_version must yield itinerary_proposal=None and leak zero internal data
        unsupported_msg = MessageModel(
            message_id=uuid4(),
            agent_session_id=self.session_id,
            user_id=self.user_a.user_id,
            role="assistant",
            content="Old/future proposal",
            citations_json=[],
            metadata_json={
                "language": "vi",
                ITINERARY_PROPOSAL_STORAGE_KEY: {
                    "schema_version": 99,
                    "dependency_refs": [str(private_dependency_ref)],
                    "jwt": "forged-jwt",
                },
            },
            created_at=self.current_now,
        )
        unsupported_projected = ConversationService._to_message_response(unsupported_msg)
        self.assertIsNone(unsupported_projected.itinerary_proposal)
        unsupported_text = unsupported_projected.model_dump_json()
        self.assertNotIn("dependency_refs", unsupported_text)
        self.assertNotIn(str(private_dependency_ref), unsupported_text)
        self.assertNotIn("forged-jwt", unsupported_text)
        self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, unsupported_text)

        # Also verify list_messages, get_session_plan_state, and _hydrate_created_plans never leak storage
        class _FakeScalars:
            def __init__(self, rows: list[Any]) -> None:
                self._rows = rows

            def all(self) -> list[Any]:
                return list(self._rows)

            def __iter__(self) -> Any:
                return iter(self._rows)

        class _FakeExecResult:
            def __init__(self, rows: list[Any], scalar_one: Any = None) -> None:
                self._rows = rows
                self._scalar_one = scalar_one

            def scalar_one_or_none(self) -> Any:
                return self._scalar_one

            def scalars(self) -> _FakeScalars:
                return _FakeScalars(self._rows)

        conv_db = MagicMock()
        session_row = self.db.sessions[self.session_id]
        all_msgs = [msg, unsupported_msg]
        conv_db.execute = AsyncMock(
            side_effect=[
                _FakeExecResult([], scalar_one=session_row),
                _FakeExecResult(all_msgs),
                _FakeExecResult([], scalar_one=session_row),
                _FakeExecResult(all_msgs),
            ]
        )
        conv_db.scalars = AsyncMock(return_value=_FakeScalars([]))
        conv_service = ConversationService(conv_db)
        page = await conv_service.list_messages(self.session_id, self.user_a.user_id)
        page_text = page.model_dump_json()
        self.assertNotIn("dependency_refs", page_text)
        self.assertNotIn(str(private_dependency_ref), page_text)
        self.assertNotIn("secret.jwt.token", page_text)
        self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, page_text)
        self.assertEqual(len(page.items), 2)
        self.assertIsNotNone(page.items[0].itinerary_proposal)
        self.assertIsNone(page.items[1].itinerary_proposal)

        plan_state = await conv_service.get_session_plan_state(self.session_id, self.user_a.user_id)
        plan_state_text = plan_state.model_dump_json()
        self.assertNotIn("dependency_refs", plan_state_text)
        self.assertNotIn(str(private_dependency_ref), plan_state_text)
        self.assertNotIn("secret.jwt.token", plan_state_text)
        self.assertNotIn(ITINERARY_PROPOSAL_STORAGE_KEY, plan_state_text)

    async def test_expiry_high_findings_and_cancel_after_applied(self) -> None:
        # High findings require explicit acknowledgement
        cand_high = _make_candidate(
            session_id=self.session_id, operation="create", has_high_findings=True
        )
        issued_high = await self.service.issue(self.user_a, self.session_id, cand_high)
        with self.assertRaises(HTTPException) as ctx_high:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued_high.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued_high.revision,
                    digest=issued_high.digest,
                    idempotency_key="confirm-key-high-unack",
                    acknowledge_high_findings=False,
                ),
            )
        self.assertEqual(ctx_high.exception.status_code, 409)

        applied = await self.service.confirm(
            self.user_a,
            self.session_id,
            issued_high.proposal_id,
            ConfirmItineraryProposalRequest(
                revision=issued_high.revision,
                digest=issued_high.digest,
                idempotency_key="confirm-key-high-ack",
                acknowledge_high_findings=True,
            ),
        )
        self.assertEqual(applied.proposal.status, "applied")

        # Cancel after applied must return applied status, never overwrite to cancelled
        cancel_after = await self.service.cancel(
            self.user_a, self.session_id, issued_high.proposal_id
        )
        self.assertEqual(cancel_after.status, "applied")

        # Expiry after 30 minutes
        cand_exp = _make_candidate(session_id=self.session_id, operation="create")
        issued_exp = await self.service.issue(self.user_a, self.session_id, cand_exp)
        self.current_now = self.current_now + PROPOSAL_TTL + timedelta(seconds=1)
        got_expired = await self.service.get(self.user_a, self.session_id, issued_exp.proposal_id)
        self.assertEqual(got_expired.status, "expired")
        with self.assertRaises(HTTPException) as ctx_exp:
            await self.service.confirm(
                self.user_a,
                self.session_id,
                issued_exp.proposal_id,
                ConfirmItineraryProposalRequest(
                    revision=issued_exp.revision,
                    digest=issued_exp.digest,
                    idempotency_key="confirm-key-expired-001",
                ),
            )
        self.assertEqual(ctx_exp.exception.status_code, 409)

    def test_no_public_route_to_issue_proposal(self) -> None:
        client = TestClient(app)
        resp = client.post(
            f"/api/agent-sessions/{self.session_id}/itinerary-proposals",
            json={},
        )
        self.assertIn(resp.status_code, (404, 405))

    def test_compute_proposal_digest_changes_when_candidate_changes(self) -> None:
        cand_a = _make_candidate(session_id=self.session_id, operation="create")
        cand_b = cand_a.model_copy(update={"title": "Tiêu đề khác"})
        self.assertNotEqual(
            compute_proposal_digest(cand_a, revision=1),
            compute_proposal_digest(cand_b, revision=1),
        )
        self.assertNotEqual(
            compute_proposal_digest(cand_a, revision=1),
            compute_proposal_digest(cand_a, revision=2),
        )
        self.assertIsNone(project_public_proposal({"schema_version": 2}))


if __name__ == "__main__":
    unittest.main()
