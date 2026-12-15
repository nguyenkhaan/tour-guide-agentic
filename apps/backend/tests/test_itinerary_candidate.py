"""Offline unit tests for Task 3: non-persisting itinerary candidates and dependency revalidation."""

import unittest
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceMemoryItem, UserPreferenceSnapshot
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlanningResult
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.memory.memory_service import MemoryService
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
    trip_profile_digest,
)
from src.modules.trip.trip_dto import (
    CandidateDependency,
    CandidatePreparationResult,
    PrepareItineraryRequest,
)
from src.modules.trip.trip_planning_service import TripPlanningService
from src.shared.itinerary_dto import (
    DayPlanDTO,
    ItineraryDTO,
    PlannerMemoryContext,
    SlotDTO,
    ValidationResult,
    ValidationSummary,
)
from src.shared.memory_dto import (
    ApplyMemoryProposalToTripRequest,
    CreateMemoryProposalRequest,
    MemoryItemResponse,
)
from src.shared.review_dto import ItineraryReviewReportResponse
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import PendingDecision, TripState

PLANNING_MOD = "src.modules.trip.trip_planning_service"


def _auth_user(
    user_id: str = "user-a",
    *,
    jti: str = "synthetic-jti-1",
    expires_at: datetime | None = None,
) -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=user_id,
        role="user",
        jti=jti,
        expires_at=expires_at or (datetime.now(UTC) + timedelta(minutes=15)),
    )


def _profile(
    *,
    destination_id: str = "da-lat",
    start: date = date(2026, 12, 20),
    end: date = date(2026, 12, 20),
) -> TripProfile:
    return TripProfile(
        destination_id=destination_id,
        start_date=start,
        end_date=end,
        travelers=Travelers(adults=2, children=[]),
        budget_vnd=BudgetVnd(total=3_000_000),
        interests=["nature", "food"],
        pace="moderate",
        language="vi",
        route="plan",
    )


def _slot(
    slot_id: str,
    poi_id: str,
    start: time,
    end: time,
    *,
    cost_vnd: int | None = 50_000,
    price_status: str = "verified",
    slot_role: str = "activity",
) -> SlotDTO:
    return SlotDTO(
        slot_id=slot_id,
        poi_id=poi_id,
        destination_id="da-lat",
        poi_name="Địa điểm mẫu",
        slot_role=slot_role,  # type: ignore[arg-type]
        start_time=start,
        end_time=end,
        cost_vnd=cost_vnd,
        price_status=price_status,  # type: ignore[arg-type]
        opening_hours_status="verified",
        travel_status="verified",
        travel_minutes_from_prev=10,
        travel_distance_m_from_prev=1_000,
    )


def _planning_result(
    trip_id: UUID,
    slots: tuple[SlotDTO, ...],
    *,
    destination_id: str = "da-lat",
    day_date: date = date(2026, 12, 20),
    planner_rounds: int = 2,
    memory_context: PlannerMemoryContext | None = None,
) -> PlanningResult:
    itinerary = ItineraryDTO(
        trip_id=str(trip_id),
        destination_id=destination_id,
        days=(
            DayPlanDTO(
                day_number=1,
                date=day_date,
                slots=slots,
            ),
        ),
    )
    total_cost = sum(slot.cost_vnd or 0 for slot in slots)
    has_incomplete = any(slot.cost_vnd is None or slot.price_status != "verified" for slot in slots)
    validation = ValidationResult(
        is_valid=True,
        status="valid",
        violations=(),
        summary=ValidationSummary(
            total_cost_vnd=total_cost,
            has_incomplete_budget=has_incomplete,
            total_activity_minutes={1: 180},
            total_walking_distance_m={1: 1_000},
            unverified_walking_legs=0,
        ),
    )
    return PlanningResult(
        itinerary=itinerary,
        validation=validation,
        planner_rounds=planner_rounds,
        weather_status={day_date: "available"},
        skill_version="1.2.0",
        memory_context=memory_context,
    )


def _review_result(*, rounds: int = 1) -> Any:
    reports = tuple(
        ItineraryReviewReportResponse(reviewer=name, verdict="approve", findings=())
        for name in ("local_expert", "budget_checker", "safety_reviewer")
    )
    step = SimpleNamespace(reports=reports, missing_reviewers=())
    return SimpleNamespace(
        review_rounds_completed=rounds,
        review_results=(step,),
        requires_user_attention=False,
        unresolved_high_findings=False,
    )


class _NoWriteAsyncSession:
    """Fake AsyncSession that fails immediately if any TripStateModel is inserted."""

    def __init__(self) -> None:
        self.added: list[object] = []
        self.rollback_calls = 0
        self.commit_calls = 0

    def add(self, instance: object) -> None:
        if isinstance(instance, TripStateModel):
            raise AssertionError("prepare_candidate must never INSERT TripStateModel")
        self.added.append(instance)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commit_calls += 1

    async def rollback(self) -> None:
        self.rollback_calls += 1


class ItineraryCandidateTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepare_new_trip_does_not_persist(self) -> None:
        db = _NoWriteAsyncSession()
        trip_write = AsyncMock(side_effect=AssertionError("trip write must not be called"))
        trip_service = MagicMock()
        trip_service.create_trip = trip_write
        trip_service.update_trip_state = trip_write
        memory_reader = AsyncMock()
        memory_reader.read_user_preferences = AsyncMock(return_value=UserPreferenceSnapshot())

        service = TripPlanningService(
            cast(AsyncSession, db),
            trip_service=trip_service,
            memory_reader=memory_reader,
        )
        profile = _profile()
        session_id = uuid4()
        user = _auth_user("user-a")

        created_slots = (
            _slot("day1-slot1", "da-lat:poi:001", time(9, 0), time(10, 30)),
            _slot("day1-slot2", "da-lat:poi:002", time(11, 0), time(12, 30)),
        )

        async def fake_plan(prof: TripProfile, *, trip_id: UUID, **_kwargs: Any) -> PlanningResult:
            return _planning_result(trip_id, created_slots, planner_rounds=2)

        planner_agent = MagicMock()
        planner_agent.plan = AsyncMock(side_effect=fake_plan)
        review_agent = MagicMock()
        review_agent.coordinate = AsyncMock(return_value=_review_result(rounds=1))
        recorded_events: list[TraceEvent] = []

        async def capture_trace(events: list[TraceEvent], user_id: str, **_kwargs: Any) -> None:
            recorded_events.extend(events)

        with (
            patch(f"{PLANNING_MOD}.create_agent_runtime", return_value=MagicMock()),
            patch(f"{PLANNING_MOD}.create_planner_agent", return_value=planner_agent),
            patch(f"{PLANNING_MOD}.create_planning_review_agent", return_value=review_agent),
            patch.object(service, "_persist_trace", side_effect=capture_trace),
        ):
            prepared = await service.prepare_candidate(
                user,
                PrepareItineraryRequest(
                    operation="create",
                    profile=profile,
                    title="Đà Lạt 1 ngày",
                ),
                session_id=session_id,
            )

        self.assertEqual(prepared.status, "ready")
        self.assertIsNotNone(prepared.candidate)
        assert prepared.candidate is not None
        self.assertEqual(prepared.candidate.operation, "create")
        self.assertEqual(prepared.candidate.destination_id, "da-lat")
        self.assertIsNone(prepared.candidate.target_trip_id)
        self.assertIsNone(prepared.candidate.base_version)
        self.assertLessEqual(prepared.candidate.planner_rounds, 4)
        self.assertLessEqual(prepared.candidate.review.review_round, 2)
        self.assertTrue(prepared.candidate.diff.has_changes)
        self.assertEqual(prepared.candidate.diff.added_count, 2)
        trip_write.assert_not_called()

        # Invariant: CandidatePreparationResult requires candidate iff status == "ready".
        with self.assertRaises(ValidationError):
            CandidatePreparationResult(status="ready", candidate=None)
        with self.assertRaises(ValidationError):
            CandidatePreparationResult(
                status="no_change",
                candidate=prepared.candidate,
                reason="no_change",
                message="Không có thay đổi",
            )

    async def test_update_preview_preserves_completed_and_booked_slots(self) -> None:
        db = _NoWriteAsyncSession()
        trip_id = uuid4()
        profile = _profile()
        completed_slot = _slot("day1-slot1", "da-lat:poi:001", time(8, 30), time(10, 0))
        booked_slot = _slot("day1-slot2", "da-lat:poi:002", time(10, 30), time(12, 0))
        editable_slot = _slot("day1-slot3", "da-lat:poi:003", time(14, 0), time(15, 30))
        replaced_slot = _slot("day1-slot3", "da-lat:poi:004", time(14, 0), time(15, 30))

        saved_itinerary = ItineraryDTO(
            trip_id=str(trip_id),
            destination_id="da-lat",
            days=(
                DayPlanDTO(
                    day_number=1,
                    date=date(2026, 12, 20),
                    slots=(completed_slot, booked_slot, editable_slot),
                ),
            ),
        )
        saved_state = TripState(
            profile=profile,
            itinerary={"itinerary": saved_itinerary.model_dump(mode="json")},
            completed_slot_ids=["day1-slot1"],
            bookings=[
                {
                    "booking_id": "bk-1",
                    "status": "confirmed",
                    "slot_id": "day1-slot2",
                    "poi_id": "da-lat:poi:002",
                }
            ],
        )
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            title="Đà Lạt hiện tại",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 20),
            status="planned",
            version=3,
            state_json=saved_state.model_dump(mode="json"),
        )
        trip_write = AsyncMock(side_effect=AssertionError("trip write must not be called"))
        trip_service = MagicMock()
        trip_service.get_trip = AsyncMock(return_value=trip_row)
        trip_service.update_trip_state = trip_write
        trip_service.create_trip = trip_write
        memory_reader = AsyncMock()
        memory_reader.read_user_preferences = AsyncMock(return_value=UserPreferenceSnapshot())

        service = TripPlanningService(
            cast(AsyncSession, db),
            trip_service=trip_service,
            memory_reader=memory_reader,
        )
        user = _auth_user("user-a")
        captured_locked: dict[int, tuple[SlotDTO, ...]] = {}

        async def fake_plan(
            prof: TripProfile,
            *,
            trip_id: UUID,
            locked_slots: dict[int, tuple[SlotDTO, ...]] | None = None,
            **_kwargs: Any,
        ) -> PlanningResult:
            if locked_slots:
                captured_locked.update(locked_slots)
            # Simulate planner trying to alter booked_slot's note; _restore_preserved_state restores it.
            tampered_booked = booked_slot.model_copy(update={"note": "planner-tampered"})
            return _planning_result(
                trip_id, (completed_slot, tampered_booked, replaced_slot), planner_rounds=1
            )

        planner_agent = MagicMock()
        planner_agent.plan = AsyncMock(side_effect=fake_plan)
        review_agent = MagicMock()
        review_agent.coordinate = AsyncMock(return_value=_review_result(rounds=1))

        with (
            patch(f"{PLANNING_MOD}.create_agent_runtime", return_value=MagicMock()),
            patch(f"{PLANNING_MOD}.create_planner_agent", return_value=planner_agent),
            patch(f"{PLANNING_MOD}.create_planning_review_agent", return_value=review_agent),
            patch.object(service, "_persist_trace", new=AsyncMock()),
        ):
            prepared = await service.prepare_candidate(
                user,
                PrepareItineraryRequest(
                    operation="update",
                    target_trip_id=trip_id,
                    base_version=3,
                    instruction="Đổi điểm chiều sang địa điểm khác",
                    target_days=(1,),
                ),
                session_id=uuid4(),
            )

        self.assertEqual(prepared.status, "ready")
        assert prepared.candidate is not None
        locked_ids = {slot.slot_id for slots in captured_locked.values() for slot in slots}
        self.assertIn("day1-slot1", locked_ids)
        self.assertIn("day1-slot2", locked_ids)
        day1_slots = prepared.candidate.itinerary.days[0].slots
        self.assertEqual(day1_slots[0], completed_slot)
        self.assertEqual(day1_slots[1], booked_slot)
        self.assertEqual(day1_slots[2].poi_id, "da-lat:poi:004")
        self.assertTrue(prepared.candidate.diff.has_changes)
        self.assertEqual(prepared.candidate.diff.modified_count, 1)
        trip_write.assert_not_called()

        # No-op update returns status="no_change" with candidate=None.
        planner_agent.plan = AsyncMock(
            return_value=_planning_result(trip_id, (completed_slot, booked_slot, editable_slot))
        )
        with (
            patch(f"{PLANNING_MOD}.create_agent_runtime", return_value=MagicMock()),
            patch(f"{PLANNING_MOD}.create_planner_agent", return_value=planner_agent),
            patch(f"{PLANNING_MOD}.create_planning_review_agent", return_value=review_agent),
            patch.object(service, "_persist_trace", new=AsyncMock()),
        ):
            noop = await service.prepare_candidate(
                user,
                PrepareItineraryRequest(
                    operation="update",
                    target_trip_id=trip_id,
                    base_version=3,
                    instruction="Giữ nguyên lịch trình",
                    target_days=(1,),
                ),
                session_id=uuid4(),
            )
        self.assertEqual(noop.status, "no_change")
        self.assertIsNone(noop.candidate)
        self.assertEqual(noop.reason, "no_change")

        # Unsupported duration change returns needs_clarification without running planner.
        planner_agent.plan.reset_mock()
        unsupported_duration = await service.prepare_candidate(
            user,
            PrepareItineraryRequest(
                operation="update",
                target_trip_id=trip_id,
                base_version=3,
                instruction="Kéo dài chuyến đi thành 3 ngày",
                requested_duration_days=3,
            ),
            session_id=uuid4(),
        )
        self.assertEqual(unsupported_duration.status, "needs_clarification")
        self.assertIsNone(unsupported_duration.candidate)
        self.assertEqual(unsupported_duration.reason, "unsupported_duration_change")
        planner_agent.plan.assert_not_called()

        # Pending incident decision blocks update with HTTP 409.
        pending_trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            title="Đà Lạt hiện tại",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 20),
            status="planned",
            version=3,
            state_json=saved_state.model_copy(
                update={
                    "pending_decision": PendingDecision(
                        decision_id="inc-1",
                        kind="incident",
                        incident_type="heavy_rain",
                        options=[{"option_id": "opt-1"}],
                        created_at=datetime.now(UTC),
                    )
                }
            ).model_dump(mode="json"),
        )
        trip_service.get_trip = AsyncMock(return_value=pending_trip_row)
        with self.assertRaises(HTTPException) as conflict:
            await service.prepare_candidate(
                user,
                PrepareItineraryRequest(
                    operation="update",
                    target_trip_id=trip_id,
                    base_version=3,
                    instruction="Đổi điểm chiều",
                    target_days=(1,),
                ),
                session_id=uuid4(),
            )
        self.assertEqual(conflict.exception.status_code, 409)

    async def test_preview_trace_has_no_unpersisted_trip_fk(self) -> None:
        db = _NoWriteAsyncSession()
        trip_service = MagicMock()
        trip_service.create_trip = AsyncMock(side_effect=AssertionError("must not write"))
        trip_service.update_trip_state = AsyncMock(side_effect=AssertionError("must not write"))
        memory_reader = AsyncMock()
        memory_reader.read_user_preferences = AsyncMock(return_value=UserPreferenceSnapshot())

        service = TripPlanningService(
            cast(AsyncSession, db),
            trip_service=trip_service,
            memory_reader=memory_reader,
        )
        create_preview_events: list[TraceEvent] = []
        captured_runtime_contexts: list[Any] = []

        def fake_runtime(*, context: Any, session: Any, trace_sink: Any, purpose: str) -> Any:
            captured_runtime_contexts.append(context)
            return MagicMock(context=context, trace_sink=trace_sink)

        async def fake_plan(prof: TripProfile, *, trip_id: UUID, **_kwargs: Any) -> PlanningResult:
            return _planning_result(
                trip_id,
                (_slot("day1-slot1", "da-lat:poi:001", time(9, 0), time(10, 30)),),
            )

        async def capture_trace(events: list[TraceEvent], user_id: str, **_kwargs: Any) -> None:
            create_preview_events.extend(events)

        planner_agent = MagicMock()
        planner_agent.plan = AsyncMock(side_effect=fake_plan)
        review_agent = MagicMock()
        review_agent.coordinate = AsyncMock(return_value=_review_result(rounds=1))

        with (
            patch(f"{PLANNING_MOD}.create_agent_runtime", side_effect=fake_runtime),
            patch(f"{PLANNING_MOD}.create_planner_agent", return_value=planner_agent),
            patch(f"{PLANNING_MOD}.create_planning_review_agent", return_value=review_agent),
            patch.object(service, "_persist_trace", side_effect=capture_trace),
        ):
            prepared = await service.prepare_candidate(
                _auth_user("user-a"),
                PrepareItineraryRequest(operation="create", profile=_profile()),
                session_id=uuid4(),
            )

        self.assertEqual(prepared.status, "ready")
        assert prepared.candidate is not None
        self.assertEqual(len(captured_runtime_contexts), 1)
        self.assertIsNone(captured_runtime_contexts[0].trip_id)
        self.assertEqual(captured_runtime_contexts[0].destination_id, "da-lat")
        self.assertGreater(len(create_preview_events), 0)
        self.assertTrue(all(event.trip_id is None for event in create_preview_events))
        self.assertTrue(all(event.destination_id == "da-lat" for event in create_preview_events))
        self.assertNotIn(
            str(prepared.candidate.candidate_id),
            [str(ev.trip_id) for ev in create_preview_events if ev.trip_id is not None],
        )

    async def test_sensitive_dependencies_do_not_enter_prompt_or_metadata(self) -> None:
        db = _NoWriteAsyncSession()
        trip_service = MagicMock()
        trip_service.create_trip = AsyncMock(side_effect=AssertionError("must not write"))
        trip_service.update_trip_state = AsyncMock(side_effect=AssertionError("must not write"))

        secret_allergy = "synthetic-severe-peanut-allergy-diagnosis"
        now = datetime.now(UTC)
        mem_id = uuid4()
        sensitive_item = UserPreferenceMemoryItem(
            memory_id=mem_id,
            kind="dietary_allergy",
            scope="global",
            destination_id=None,
            sensitivity="sensitive",
            value={"item": secret_allergy, "label_vi": secret_allergy},
            source=f"Tôi bị dị ứng {secret_allergy}",
            updated_at=now,
        )
        memory_reader = AsyncMock()
        memory_reader.read_user_preferences = AsyncMock(
            return_value=UserPreferenceSnapshot(active_memories=(sensitive_item,))
        )

        service = TripPlanningService(
            cast(AsyncSession, db),
            trip_service=trip_service,
            memory_reader=memory_reader,
        )
        captured_events: list[TraceEvent] = []

        async def capture_trace(events: list[TraceEvent], user_id: str, **_kwargs: Any) -> None:
            captured_events.extend(events)

        async def fake_plan(prof: TripProfile, *, trip_id: UUID, **_kwargs: Any) -> PlanningResult:
            return _planning_result(
                trip_id,
                (_slot("day1-slot1", "da-lat:poi:001", time(9, 0), time(10, 30)),),
            )

        planner_agent = MagicMock()
        planner_agent.plan = AsyncMock(side_effect=fake_plan)
        review_agent = MagicMock()
        review_agent.coordinate = AsyncMock(return_value=_review_result(rounds=1))

        with (
            patch(f"{PLANNING_MOD}.create_agent_runtime", return_value=MagicMock()),
            patch(f"{PLANNING_MOD}.create_planner_agent", return_value=planner_agent),
            patch(f"{PLANNING_MOD}.create_planning_review_agent", return_value=review_agent),
            patch.object(service, "_persist_trace", side_effect=capture_trace),
        ):
            prepared = await service.prepare_candidate(
                _auth_user("user-a"),
                PrepareItineraryRequest(operation="create", profile=_profile()),
                session_id=uuid4(),
            )

        self.assertEqual(prepared.status, "ready")
        assert prepared.candidate is not None
        candidate_json = prepared.candidate.model_dump_json()
        self.assertNotIn(secret_allergy, candidate_json)
        for ev in captured_events:
            self.assertNotIn(secret_allergy, ev.model_dump_json())

        # Dependency uses opaque ref_id + updated_at revision only.
        self.assertEqual(len(prepared.candidate.dependencies), 1)
        dep = prepared.candidate.dependencies[0]
        self.assertEqual(dep.kind, "memory")
        self.assertEqual(dep.ref_id, mem_id)
        self.assertEqual(dep.revision, now.isoformat())

        # Create candidate with trip-only constraint IDs or unresolved sensitive input must NOT
        # create a stub trip or silently drop constraints.
        stub_refused = await service.prepare_candidate(
            _auth_user("user-a"),
            PrepareItineraryRequest(
                operation="create",
                profile=_profile(),
                session_constraint_ids=(uuid4(),),
            ),
            session_id=uuid4(),
        )
        self.assertEqual(stub_refused.status, "needs_clarification")
        self.assertIsNone(stub_refused.candidate)
        self.assertEqual(stub_refused.reason, "sensitive_input_requires_consent")
        self.assertEqual(db.added, [])

        unresolved_sensitive = await service.prepare_candidate(
            _auth_user("user-a"),
            PrepareItineraryRequest(
                operation="create",
                profile=_profile(),
                has_unresolved_sensitive_input=True,
            ),
            session_id=uuid4(),
        )
        self.assertEqual(unresolved_sensitive.status, "needs_clarification")
        self.assertIsNone(unresolved_sensitive.candidate)
        self.assertEqual(unresolved_sensitive.reason, "sensitive_input_requires_consent")

    async def test_validate_itinerary_dependencies_clock_15m_vs_30m_and_jwt_change(self) -> None:
        base_now = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
        current_now = [base_now]
        store = MemoryProposalStore(auto_cleanup=False)
        trip_id = uuid4()
        profile = _profile()
        mem_id = uuid4()
        mem_updated = base_now - timedelta(hours=1)
        mem_expires = mem_updated + timedelta(days=30)

        saved_memory = MemoryItemResponse(
            memory_id=mem_id,
            scope="global",
            destination_id=None,
            kind="dietary_allergy",
            sensitivity="sensitive",
            value={"item": "đậu phộng", "label_vi": "đậu phộng"},
            source="Tôi bị dị ứng đậu phộng",
            consent_at=mem_updated,
            created_at=mem_updated,
            updated_at=mem_updated,
            expires_at=mem_expires,
        )
        fake_memory_service = MagicMock(spec=MemoryService)
        fake_memory_service.db = _NoWriteAsyncSession()
        fake_memory_service._destination = MagicMock()
        fake_memory_service.preview = AsyncMock(return_value=((), ()))
        fake_memory_service.get = AsyncMock(return_value=saved_memory)

        proposal_service = MemoryProposalService(
            fake_memory_service,
            store=store,
            clock=lambda: current_now[0],
        )

        # Issue and apply a trip-only sensitive constraint with 15-min TTL.
        trip_row = TripStateModel(
            trip_id=trip_id,
            user_id="user-a",
            destination_id="da-lat",
            title="Đà Lạt",
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 20),
            status="planned",
            version=2,
            state_json=TripState(profile=profile).model_dump(mode="json"),
            expires_at=base_now + timedelta(days=30),
        )
        with patch.object(proposal_service, "_trip", new=AsyncMock(return_value=trip_row)):
            proposed = await proposal_service.propose(
                "user-a",
                "jti-original",
                CreateMemoryProposalRequest(
                    statement="Tôi bị dị ứng hải sản",
                    trip_id=trip_id,
                ),
                session_expires_at=base_now + timedelta(minutes=30),
            )
            self.assertEqual(proposed.status, "proposed")
            constraint_proposal_id = proposed.proposals[0].proposal_id
            applied = await proposal_service.apply_to_trip(
                "user-a",
                "jti-original",
                constraint_proposal_id,
                ApplyMemoryProposalToTripRequest(expected_version=2),
                session_expires_at=base_now + timedelta(minutes=30),
            )

        # Trip-only expires at base_now + 15 minutes (NOT extended to 30m).
        self.assertEqual(applied.expires_at, base_now + timedelta(minutes=15))

        candidate = SimpleNamespace(
            destination_id="da-lat",
            target_trip_id=trip_id,
            profile=profile,
            dependencies=(
                CandidateDependency(
                    kind="memory",
                    ref_id=mem_id,
                    revision=mem_updated.isoformat(),
                    expires_at=mem_expires,
                ),
                CandidateDependency(
                    kind="trip_only_constraint",
                    ref_id=applied.constraint_id,
                    binding_digest=trip_profile_digest(profile),
                    expires_at=applied.expires_at,
                    trip_id=trip_id,
                    destination_id="da-lat",
                ),
            ),
        )

        user_orig = _auth_user(
            "user-a", jti="jti-original", expires_at=base_now + timedelta(minutes=30)
        )
        # Valid at t = +5m.
        current_now[0] = base_now + timedelta(minutes=5)
        await proposal_service.validate_itinerary_dependencies(user_orig, candidate)  # type: ignore[arg-type]

        # JWT changed at t = +5m -> 409 conflict.
        user_new_jwt = _auth_user(
            "user-a", jti="jti-refreshed", expires_at=base_now + timedelta(minutes=30)
        )
        with self.assertRaises(HTTPException) as jwt_err:
            await proposal_service.validate_itinerary_dependencies(user_new_jwt, candidate)  # type: ignore[arg-type]
        self.assertEqual(jwt_err.exception.status_code, 409)

        # Saved memory modified -> 409 conflict.
        fake_memory_service.get = AsyncMock(
            return_value=saved_memory.model_copy(
                update={"updated_at": base_now + timedelta(minutes=2)}
            )
        )
        with self.assertRaises(HTTPException) as mod_err:
            await proposal_service.validate_itinerary_dependencies(user_orig, candidate)  # type: ignore[arg-type]
        self.assertEqual(mod_err.exception.status_code, 409)

        # Saved memory deleted (404) -> 409 conflict.
        fake_memory_service.get = AsyncMock(side_effect=HTTPException(404, "Memory not found"))
        with self.assertRaises(HTTPException) as del_err:
            await proposal_service.validate_itinerary_dependencies(user_orig, candidate)  # type: ignore[arg-type]
        self.assertEqual(del_err.exception.status_code, 409)

        # Restore saved memory, then advance clock to t = +16m (> 15m trip-only TTL, < 30m proposal TTL).
        fake_memory_service.get = AsyncMock(return_value=saved_memory)
        current_now[0] = base_now + timedelta(minutes=16)
        with self.assertRaises(HTTPException) as exp_err:
            await proposal_service.validate_itinerary_dependencies(user_orig, candidate)  # type: ignore[arg-type]
        self.assertEqual(exp_err.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
