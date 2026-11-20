"""Explicit trip-only decisions, isolated sessions and provider-free planning evidence."""

import asyncio
import json
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.memory.planning import PlannerMemoryPolicy, planning_memory_policy
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.tool import TravelTimeTool
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import PlanningFacts
from src.agentic.workflows.planning.graph import PlannerAgent, build_planner_agent
from src.app import app
from src.db import get_db
from src.models.trip_states import TripStateModel
from src.modules.auth.auth_service import decode_access_token
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.modules.memory_proposal.memory_proposal_dependency import get_memory_proposal_service
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.modules.trip.trip_planning_service import TripPlanningService, _bound_trip_only_planning
from src.services.destination_registry import DestinationRegistry
from src.services.itinerary_validator import ItineraryValidator
from src.shared.itinerary_dto import CreateItineraryRequest
from src.shared.memory_dto import CreateMemoryProposalRequest
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_memory_api import MemorySession
from tests.test_planner_graph import _Travel, _Weather
from tests.test_planner_memory_context import _PaceModel, _poi, _profile

OWNER = "synthetic-trip-only-owner"
SERVICE = "src.modules.trip.trip_planning_service"


class TripOnlyMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.now = datetime.now(UTC)
        self.db = MemorySession()
        self.store = MemoryProposalStore()
        self.memory = MemoryService(
            cast(AsyncSession, self.db), clock=lambda: self.now, receipts=MemoryWriteReceipts()
        )
        self.service = MemoryProposalService(self.memory, store=self.store, clock=lambda: self.now)
        self.headers = bearer_headers(OWNER)
        self.claims = decode_access_token(self.headers["Authorization"].removeprefix("Bearer "))
        self.profile = _profile()
        self.trip = TripStateModel(
            trip_id=uuid4(),
            user_id=OWNER,
            destination_id="da-lat",
            status="draft",
            version=1,
            state_json={"profile": self.profile.model_dump(mode="json")},
            expires_at=self.now + timedelta(days=1),
            deleted_at=None,
        )
        self.db.trips.append(self.trip)

        async def override_db() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, self.db)

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_memory_proposal_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_db, None)
        self.addCleanup(app.dependency_overrides.pop, get_memory_proposal_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def propose(
        self, *, trip: bool = True, statement: str = "Tôi cần lối đi không có bậc thang"
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"statement": statement}
        if trip:
            body["trip_id"] = str(self.trip.trip_id)
        response = self.client.post("/api/memory/proposals", json=body, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["proposals"][0]

    def apply(
        self, proposal: dict[str, Any], *, headers: dict[str, str] | None = None, version: int = 1
    ):
        return self.client.post(
            f"/api/memory/proposals/{proposal['proposal_id']}/apply-to-trip",
            json={"expected_version": version},
            headers=headers or self.headers,
        )

    def resolve(self, proposal: dict[str, Any], **changes: Any) -> UserPreferenceSnapshot:
        args: dict[str, Any] = {
            "owner": OWNER,
            "jti": self.claims.jti,
            "trip_id": self.trip.trip_id,
            "profile": self.profile,
            "ids": (UUID(proposal["proposal_id"]),),
            "snapshot": UserPreferenceSnapshot(),
        }
        args.update(changes)
        return self.store.resolve_constraints(**args)

    def test_three_choices_apply_only_after_confirmation_and_never_write_memory(self) -> None:
        proposal = self.propose()
        self.assertEqual(proposal["available_actions"], ["save", "trip_only", "discard"])
        with self.assertRaises(HTTPException) as caught:
            self.resolve(proposal)
        self.assertEqual(caught.exception.status_code, 404)
        response = self.apply(proposal)
        self.assertEqual(response.status_code, 200, response.text)
        receipt = response.json()
        self.assertEqual(receipt["storage"], "session_only")
        self.assertNotIn("value", receipt)
        self.assertNotIn("source", receipt)
        entry = self.store._items[UUID(proposal["proposal_id"])]
        self.assertIsNone(entry.proposal)
        self.assertEqual(entry.dependencies, ())
        self.assertEqual(self.db.saved, [])
        self.assertEqual(self.client.get("/api/memory", headers=self.headers).json()["items"], [])
        self.assertEqual(self.apply(proposal).json(), receipt)
        self.assertEqual(len(self.resolve(proposal).trip_only_constraints), 1)
        self.assertEqual(self.resolve(proposal).active_memories, ())

    def test_other_owner_or_new_jwt_cannot_apply_or_resolve(self) -> None:
        proposal = self.propose()
        self.assertEqual(
            self.apply(proposal, headers=bearer_headers("synthetic-foreign-owner")).status_code, 404
        )
        self.assertEqual(self.apply(proposal, headers=bearer_headers(OWNER)).status_code, 404)
        self.assertEqual(self.apply(proposal).status_code, 200)
        for changes in (
            {"owner": "synthetic-foreign-owner"},
            {"jti": "different-synthetic-jti"},
            {"trip_id": uuid4()},
            {"profile": _profile(destination_id="nha-trang")},
        ):
            with self.subTest(changes=tuple(changes)), self.assertRaises(HTTPException) as caught:
                self.resolve(proposal, **changes)
            self.assertEqual(caught.exception.status_code, 404)

    def test_trip_binding_stale_version_changed_profile_and_version_only_update(self) -> None:
        unbound = self.propose(trip=False)
        self.assertEqual(unbound["available_actions"], ["save", "discard"])
        self.assertEqual(self.apply(unbound).status_code, 422)
        proposal = self.propose()
        self.assertEqual(self.apply(proposal, version=2).status_code, 409)
        self.assertEqual(self.apply(proposal).status_code, 200)
        self.trip.version = 2
        self.assertEqual(self.apply(proposal, version=2).status_code, 200)
        with self.assertRaises(HTTPException) as caught:
            self.resolve(proposal, profile=_profile(pace="packed"))
        self.assertEqual(caught.exception.status_code, 409)

    def test_trip_context_cannot_become_storage_consent_and_can_be_removed(self) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        snapshot = self.resolve(proposal)
        self.assertTrue(snapshot.session_is_active())
        path = f"/api/memory/proposals/{proposal['proposal_id']}"
        self.assertEqual(
            self.client.post(
                path + "/confirm", json={"consent_to_sensitive_storage": True}, headers=self.headers
            ).status_code,
            409,
        )
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertFalse(snapshot.session_is_active())
        with self.assertRaises(ToolError):
            PlannerMemoryPolicy(self.profile, snapshot)
        with self.assertRaises(HTTPException):
            self.resolve(proposal)
        self.assertEqual(self.db.saved, [])

    def test_discard_pending_never_activates_and_no_storage_consent_still_rejected(self) -> None:
        proposal = self.propose()
        path = f"/api/memory/proposals/{proposal['proposal_id']}"
        self.assertEqual(
            self.client.post(path + "/confirm", json={}, headers=self.headers).status_code, 422
        )
        self.assertEqual(self.client.delete(path, headers=self.headers).status_code, 204)
        self.assertEqual(self.apply(proposal).status_code, 404)
        self.assertEqual(self.db.saved, [])

    def test_expiry_and_access_token_deadline_are_bounded_and_not_extended(self) -> None:
        proposal = asyncio.run(
            self.service.propose(
                OWNER,
                self.claims.jti,
                CreateMemoryProposalRequest(
                    statement="Tôi bị dị ứng với đậu phộng", trip_id=self.trip.trip_id
                ),
                session_expires_at=self.now + timedelta(seconds=2),
            )
        ).proposals[0]
        data = proposal.model_dump(mode="json")
        self.assertEqual(proposal.confirmation_expires_at, self.now + timedelta(seconds=2))
        receipt = self.apply(data).json()
        self.assertEqual(receipt["expires_at"], data["confirmation_expires_at"])
        snapshot = self.resolve(data)
        self.now += timedelta(seconds=3)
        self.assertEqual(self.apply(data).status_code, 404)
        self.assertFalse(snapshot.session_is_active())

    def test_api_rejects_owner_consent_content_injection_and_missing_auth(self) -> None:
        proposal = self.propose()
        path = f"/api/memory/proposals/{proposal['proposal_id']}/apply-to-trip"
        self.assertEqual(self.client.post(path, json={"expected_version": 1}).status_code, 401)
        for extra in (
            {"user_id": OWNER},
            {"consent_to_sensitive_storage": True},
            {"value": {"note": "forged"}},
            {"trip_id": str(uuid4())},
        ):
            self.assertEqual(
                self.client.post(
                    path, json={"expected_version": 1, **extra}, headers=self.headers
                ).status_code,
                422,
            )
        self.assertEqual(self.db.saved, [])

    def test_real_planner_filters_trip_only_constraint_and_never_sends_private_content(
        self,
    ) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        snapshot = self.resolve(proposal)
        model = _PaceModel()
        events: list[Any] = []

        async def sink(event):
            events.append(event)

        context = AuthenticatedRunContext(
            user_id=OWNER, trip_id=self.trip.trip_id, destination_id="da-lat"
        )
        runtime = AgentRuntime(
            context=context,
            model=model,
            trace=TraceRecorder(context, sink),
            model_provider="fake",
            model_name="synthetic",
        )
        destinations = DestinationRegistry()
        tools = AgentToolRegistry(
            destinations,
            PoiSearchTool(destinations),
            cast(WeatherForecastTool, _Weather()),
            travel=cast(TravelTimeTool, _Travel()),
        )
        planner = build_planner_agent(runtime, tools, SkillRegistry(), destinations)
        assert self.profile.start_date is not None
        facts = PlanningFacts(
            candidates=(_poi(1, "stairs-required"), _poi(3), _poi(4)),
            weather_status={self.profile.start_date: "unavailable"},
            skill_version="1.2.0",
        )
        with patch(
            "src.agentic.workflows.planning.nodes.validate_draft.ItineraryValidator",
            side_effect=lambda **kwargs: ItineraryValidator(),
        ):
            result = asyncio.run(
                planner.plan(
                    self.profile, trip_id=self.trip.trip_id, facts=facts, user_preferences=snapshot
                )
            )
        self.assertNotIn(
            "da-lat:poi:001", [slot.poi_id for day in result.itinerary.days for slot in day.slots]
        )
        assert result.memory_context is not None
        self.assertEqual(result.memory_context.session_constraint_count, 1)
        self.assertEqual(result.memory_context.applied_memory_count, 0)
        self.assertTrue(result.memory_context.has_unverified_constraints)
        for output in (
            json.dumps(model.payloads, ensure_ascii=False),
            result.model_dump_json(),
            "".join(event.model_dump_json() for event in events),
        ):
            self.assertNotIn(proposal["source"], output)
            self.assertNotIn(proposal["proposal_id"], output)

    def test_service_merges_only_requested_constraints_and_checks_revocation_before_save(
        self,
    ) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        reader = SimpleNamespace(
            read_user_preferences=AsyncMock(return_value=UserPreferenceSnapshot())
        )
        service = TripPlanningService(
            cast(AsyncSession, self.db),
            memory_reader=cast(MemoryReader, reader),
            session_jti=self.claims.jti,
            constraint_store=self.store,
        )
        context = AuthenticatedRunContext(
            user_id=OWNER, trip_id=self.trip.trip_id, destination_id="da-lat"
        )
        baseline = asyncio.run(service._read_user_preferences(context))
        assert baseline is not None
        self.assertEqual(baseline.trip_only_constraints, ())
        snapshot = asyncio.run(
            service._read_user_preferences(
                context,
                session_constraint_ids=(UUID(proposal["proposal_id"]),),
                profile=self.profile,
            )
        )
        assert snapshot is not None
        self.assertEqual(len(snapshot.trip_only_constraints), 1)
        self.service.decline(OWNER, self.claims.jti, UUID(proposal["proposal_id"]))
        with self.assertRaises(HTTPException) as caught:
            service._check_session_constraints(snapshot)
        self.assertEqual(caught.exception.status_code, 409)

    def test_session_expiry_cancels_in_flight_planner_and_restores_context(self) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        snapshot = self.resolve(proposal).model_copy(
            update={"session_expires_at": datetime.now(UTC) + timedelta(milliseconds=30)}
        )

        async def hang(state):
            await asyncio.sleep(10)

        graph = AsyncMock()
        graph.ainvoke.side_effect = hang
        context = AuthenticatedRunContext(
            user_id=OWNER, trip_id=self.trip.trip_id, destination_id="da-lat"
        )
        runtime = AgentRuntime(
            context=context,
            model=_PaceModel(),
            trace=TraceRecorder(context, AsyncMock()),
            model_provider="fake",
            model_name="synthetic",
        )
        planner = PlannerAgent(graph, runtime)
        with self.assertRaises(ToolError) as caught:
            asyncio.run(
                planner.plan(self.profile, trip_id=self.trip.trip_id, user_preferences=snapshot)
            )
        self.assertEqual(
            (caught.exception.code, caught.exception.source), ("conflict", "session_constraints")
        )
        self.assertIsNone(planning_memory_policy.get())

    def test_deadline_bounds_the_whole_workflow_including_review(self) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        key = UUID(proposal["proposal_id"])
        self.store._items[key].expires_at = datetime.now(UTC) + timedelta(milliseconds=30)

        async def workflow(service, owner, trip_id, body):
            await asyncio.sleep(10)

        service = SimpleNamespace(_session_jti=self.claims.jti, _constraint_store=self.store)
        operation = _bound_trip_only_planning(workflow)
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(
                operation(
                    service,
                    OWNER,
                    self.trip.trip_id,
                    CreateItineraryRequest(expected_version=1, session_constraint_ids=(key,)),
                )
            )
        self.assertEqual(caught.exception.status_code, 409)

    def test_revocation_before_commit_rolls_back_the_uncommitted_trip(self) -> None:
        proposal = self.propose()
        self.assertEqual(self.apply(proposal).status_code, 200)
        snapshot = self.resolve(proposal)
        self.service.decline(OWNER, self.claims.jti, UUID(proposal["proposal_id"]))
        db = AsyncMock()
        service = TripPlanningService(db)
        with self.assertRaises(HTTPException):
            asyncio.run(
                service._write_trace_to_session(
                    db,
                    [],
                    OWNER,
                    suppress_errors=False,
                    preserve_transaction=True,
                    session_preferences=snapshot,
                )
            )
        db.commit.assert_not_awaited()
        db.rollback.assert_awaited_once()

    def test_replan_accepts_session_constraints_as_the_only_change(self) -> None:
        request = ReplanItineraryRequest(expected_version=1, session_constraint_ids=(uuid4(),))
        self.assertEqual(len(request.session_constraint_ids), 1)
