"""Real PostgreSQL checks, confined to the existing integration_test schema."""

import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.agentic.memory.planning import PlannerMemoryPolicy
from src.agentic.memory.reader import MemoryReader
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.trace.database_sink import DatabaseTraceSink
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.workflows.planning.contract import PlanningResult
from src.agentic.workflows.planning.graph import PlannerAgent
from src.agentic.workflows.planning_review.graph import PlanningReviewResult
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.auth.auth_service import decode_access_token
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.services.destination_registry import DestinationRegistry
from src.services.retention_service import purge_expired_records
from src.shared.memory_dto import (
    ConfirmMemoryProposalRequest,
    CreateMemoryProposalRequest,
    CreateMemoryRequest,
)
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_memory_dtos import content
from tests.test_planner_graph import _Weather
from tests.test_planner_memory_context import _itinerary, _PaceModel, _poi, _profile, _validation


class MemoryIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def test_unclassified_health_cannot_bypass_consent_or_enter_chat(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"privacy-owner-{uuid4().hex}"
        await self.create_test_users(owner)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        disclosure = "Tôi mắc vảy nến"
        normal = content()
        intake = AsyncMock(return_value=(_profile(), (), []))
        service_path = "src.modules.trip_profile.trip_profile_service.TripProfileService"
        runtime_path = "src.modules.conversation.conversation_service.create_agent_runtime"
        with TestClient(app) as client, patch(f"{service_path}._intake", intake):
            saved = client.post(
                "/api/memory", json=normal, headers={**headers, "Idempotency-Key": str(uuid4())}
            )
            self.assertEqual(saved.status_code, 201, saved.text)
            row = saved.json()
            for payload in (
                {**normal, "source": disclosure},
                {**normal, "source": "Vảy nến"},
                {**content("general_note"), "value": {"note": "Vảy nến"}},
            ):
                result = client.post(
                    "/api/memory",
                    json=payload,
                    headers={**headers, "Idempotency-Key": str(uuid4())},
                )
                self.assertEqual(result.status_code, 422, result.text)
            replaced = client.put(
                f"/api/memory/{row['memory_id']}",
                json={**normal, "source": disclosure, "expected_updated_at": row["updated_at"]},
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(replaced.status_code, 422, replaced.text)

            created = client.post(
                "/api/trips",
                json={"destination_id": "da-lat", "request_text": "Lập chuyến Đà Lạt"},
                headers=headers,
            )
            self.assertEqual(created.status_code, 201, created.text)
            trip_id = created.json()["trip_id"]
            session = client.post(
                f"/api/trips/{trip_id}/assistant/sessions", json={}, headers=headers
            )
            self.assertEqual(session.status_code, 201, session.text)
            sid = session.json()["agent_session_id"]
            generic = client.post(
                f"/api/agent-sessions/{sid}/messages", json={"content": disclosure}, headers=headers
            )
            self.assertEqual(generic.status_code, 201, generic.text)
            self.assertEqual(generic.json()["memory_suggestion"]["status"], "needs_clarification")
            self.assertNotIn(disclosure, generic.json()["content"])
            with patch(runtime_path) as runtime:
                assistant = client.post(
                    f"/api/trips/{trip_id}/assistant/sessions/{sid}/messages",
                    json={"content": disclosure},
                    headers=headers,
                )
            runtime.assert_not_called()
            self.assertEqual(assistant.status_code, 201, assistant.text)
            self.assertEqual(assistant.json()["memory_suggestion"]["status"], "needs_clarification")

        async with self.test_sessionmaker() as db:
            memories = await db.execute(
                text(
                    "SELECT source, sensitivity, consent_at FROM memory_items WHERE user_id=:owner"
                ),
                {"owner": owner},
            )
            self.assertEqual(memories.all(), [(normal["source"], "normal", None)])
            messages = await db.execute(
                text("SELECT content FROM messages WHERE user_id=:owner AND role='user'"),
                {"owner": owner},
            )
            contents = messages.scalars().all()
            self.assertEqual(len(contents), 2)
            self.assertTrue(all(disclosure not in message for message in contents))

    async def test_preference_only_patch_applies_explicit_dates_to_persisted_profile(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"dates-owner-{uuid4().hex}"
        await self.create_test_users(owner)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        current_start, current_end = date(2026, 12, 8), date(2026, 12, 9)
        start, end = date(2026, 12, 12), date(2026, 12, 14)
        intake = AsyncMock(
            return_value=(
                _profile(pace="moderate", start_date=current_start, end_date=current_end),
                (),
                [],
            )
        )
        service_path = "src.modules.trip_profile.trip_profile_service.TripProfileService"
        with TestClient(app) as client, patch(f"{service_path}._intake", intake):
            created = client.post(
                "/api/trips",
                json={"destination_id": "da-lat", "request_text": "Lập chuyến Đà Lạt"},
                headers=headers,
            )
            self.assertEqual(created.status_code, 201, created.text)
            trip = created.json()
            path = f"/api/trips/{trip['trip_id']}/profile"
            change = {
                "destination_id": "da-lat",
                "expected_version": trip["version"],
                "request_text": "Tôi thích đi chậm",
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            }
            invalid = client.patch(path, json={**change, "end_date": None}, headers=headers)
            self.assertEqual(invalid.status_code, 422, invalid.text)
            updated = client.patch(path, json=change, headers=headers)
            self.assertEqual(updated.status_code, 200, updated.text)
            persisted = updated.json()
            self.assertEqual(persisted["version"], trip["version"] + 1)
            self.assertEqual(persisted["profile"]["pace"], "relaxed")
            self.assertEqual(persisted["profile"]["start_date"], start.isoformat())
            self.assertEqual(persisted["profile"]["end_date"], end.isoformat())
            self.assertEqual(persisted["memory_suggestion"]["status"], "proposed")
            intake.assert_awaited_once()

        async with self.test_sessionmaker() as db:
            row = await db.get(TripStateModel, UUID(trip["trip_id"]))
            self.assertIsNotNone(row)
            assert row is not None
            self.assertEqual((row.start_date, row.end_date), (start, end))
            self.assertEqual(row.state_json["profile"]["start_date"], start.isoformat())
            self.assertEqual(row.state_json["profile"]["end_date"], end.isoformat())
            self.assertEqual(row.state_json["profile"]["pace"], "relaxed")

    async def test_intake_and_chat_offer_proposals_without_persisting_private_input(self) -> None:
        assert self.test_sessionmaker is not None
        owner, other = f"flow-owner-{uuid4().hex}", f"flow-other-{uuid4().hex}"
        await self.create_test_users(owner, other)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        foreign = {"Authorization": f"Bearer {self.create_test_jwt(other)}"}
        health = "Tôi bị dị ứng với đậu phộng"
        service_path = "src.modules.trip_profile.trip_profile_service.TripProfileService"
        intake = AsyncMock(return_value=(_profile(), (), []))
        with TestClient(app) as client, patch(f"{service_path}._intake", intake):
            created = client.post(
                "/api/trips",
                json={
                    "destination_id": "da-lat",
                    "request_text": f"Lập chuyến Đà Lạt cho tôi. {health}",
                },
                headers=headers,
            )
            self.assertEqual(created.status_code, 201, created.text)
            trip = created.json()
            trip_id = trip["trip_id"]
            self.assertNotIn(health, str(intake.call_args))
            self.assertIn("Lập chuyến Đà Lạt", intake.call_args.args[1])
            suggestion = trip["memory_suggestion"]
            self.assertEqual(suggestion["status"], "proposed")
            proposal = suggestion["proposals"][0]
            self.assertEqual(set(proposal["available_actions"]), {"save", "trip_only", "discard"})
            proposal_path = f"/api/memory/proposals/{proposal['proposal_id']}"
            retrieved = client.get(proposal_path, headers=headers)
            self.assertEqual(retrieved.status_code, 200, retrieved.text)
            self.assertEqual(retrieved.json(), proposal)
            self.assertEqual(client.get("/api/memory", headers=headers).json()["items"], [])
            self.assertEqual(client.get(proposal_path).status_code, 401)
            self.assertEqual(client.get(proposal_path, headers=foreign).status_code, 404)
            self.assertEqual(client.delete(proposal_path, headers=headers).status_code, 204)

            updated = client.patch(
                f"/api/trips/{trip_id}/profile",
                json={
                    "destination_id": "da-lat",
                    "expected_version": trip["version"],
                    "request_text": "Tôi cần lối đi không có bậc thang",
                },
                headers=headers,
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            intake.assert_awaited_once()  # Pure private preference does not call the model.
            self.assertEqual(updated.json()["memory_suggestion"]["status"], "proposed")
            self.assertIsNone(updated.json()["profile"]["travelers"]["mobility_notes"])

            session_result = client.post(
                f"/api/trips/{trip_id}/assistant/sessions", json={}, headers=headers
            )
            self.assertEqual(session_result.status_code, 201, session_result.text)
            session_id = session_result.json()["agent_session_id"]
            path = f"/api/trips/{trip_id}/assistant/sessions/{session_id}/messages"
            with patch(
                "src.modules.conversation.conversation_service.create_agent_runtime",
                side_effect=AssertionError("private input must not reach model"),
            ):
                reply = client.post(path, json={"content": health}, headers=headers)
            self.assertEqual(reply.status_code, 201, reply.text)
            self.assertEqual(reply.json()["memory_suggestion"]["status"], "proposed")
            self.assertNotIn(health, reply.json()["user_message"]["content"])
            self.assertEqual(
                client.post(path, json={"content": health}, headers=foreign).status_code, 404
            )
            history = client.get(path, headers=headers)
            self.assertEqual(history.status_code, 200, history.text)
            self.assertNotIn(health, history.text)
            self.assertTrue(
                all(item["memory_suggestion"] is None for item in history.json()["items"])
            )

            generic = client.post(
                f"/api/agent-sessions/{session_id}/messages",
                json={"role": "user", "content": health},
                headers=headers,
            )
            self.assertEqual(generic.status_code, 201, generic.text)
            self.assertEqual(generic.json()["memory_suggestion"]["status"], "proposed")
            self.assertNotIn(health, generic.json()["content"])
            # Only the explicit save decision may create a durable memory.
            pending = generic.json()["memory_suggestion"]["proposals"][0]
            confirm_path = f"/api/memory/proposals/{pending['proposal_id']}/confirm"
            self.assertEqual(client.get("/api/memory", headers=headers).json()["items"], [])
            saved = client.post(
                confirm_path, json={"consent_to_sensitive_storage": True}, headers=headers
            )
            self.assertEqual(saved.status_code, 201, saved.text)
            self.assertEqual(len(client.get("/api/memory", headers=headers).json()["items"]), 1)

        async with self.test_sessionmaker() as session:
            for table, column in (
                ("trip_states", "state_json"),
                ("messages", "content"),
                ("trace_events", "payload"),
            ):
                values = (
                    (
                        await session.execute(
                            text(f"SELECT {column} FROM {table} WHERE user_id=:owner"),
                            {"owner": owner},
                        )
                    )
                    .scalars()
                    .all()
                )
                self.assertNotIn(health, json.dumps(values, ensure_ascii=False))
                self.assertNotIn("bậc thang", json.dumps(values, ensure_ascii=False))

    async def test_memory_tools_use_confirmed_owner_scoped_writes_and_redacted_trace(self) -> None:
        assert self.test_sessionmaker is not None
        owner, other = f"tool-owner-{uuid4().hex}", f"tool-other-{uuid4().hex}"
        await self.create_test_users(owner, other)
        trip_id = uuid4()
        now = datetime.now(UTC)
        claims = decode_access_token(self.create_test_jwt(owner))
        user = AuthenticatedUser(
            claims.user_id, claims.role or "user", claims.jti, claims.expires_at
        )
        async with self.test_sessionmaker() as session:
            session.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=owner,
                    destination_id="da-lat",
                    version=1,
                    status="draft",
                    state_json={"profile": _profile().model_dump(mode="json")},
                    expires_at=now + timedelta(days=1),
                )
            )
            await session.commit()
            memory = MemoryService(session, receipts=MemoryWriteReceipts())
            proposals = MemoryProposalService(memory, store=MemoryProposalStore())
            proposed = await proposals.propose(
                user.user_id,
                user.jti,
                CreateMemoryProposalRequest(
                    statement="Tôi bị dị ứng với đậu phộng", trip_id=trip_id
                ),
                session_expires_at=user.expires_at,
            )
            proposal = proposed.proposals[0]
            bound = await MemoryToolSet.for_user_confirmation(
                proposals,
                user,
                proposal.proposal_id,
                ConfirmMemoryProposalRequest(consent_to_sensitive_storage=True),
            )
            context = bound.confirmation_context
            destinations = DestinationRegistry()
            registry = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                cast(WeatherForecastTool, _Weather()),
                session=session,
                memory=bound,
            )
            trace = TraceRecorder(context, DatabaseTraceSink(session, owner))
            written = await registry.invoke(
                "memory_write", {}, context=context, trace=trace, node="confirmed_memory_save"
            )
            self.assertEqual(written.status, "saved")
            await session.commit()
            read = await registry.invoke(
                "memory_read", {}, context=context, trace=trace, node="memory_context"
            )
            self.assertTrue(read.has_private_constraints)
            self.assertEqual(read.active_memory_count, 1)
            self.assertNotIn(proposal.source, read.model_dump_json())
            await session.commit()
            foreign_claims = decode_access_token(self.create_test_jwt(other))
            foreign_context = context.model_copy(
                update={"user_id": foreign_claims.user_id, "run_id": uuid4()}
            )
            foreign = await registry.require("memory_read", foreign_context).ainvoke({})
            self.assertEqual(foreign.active_memory_count, 0)
            payloads = (
                (
                    await session.execute(
                        text(
                            "SELECT payload FROM trace_events WHERE trip_id=:tid AND user_id=:uid AND destination_id=:dest"
                        ),
                        {"tid": trip_id, "uid": owner, "dest": "da-lat"},
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(payloads), 2)
            for payload in payloads:
                encoded = json.dumps(payload, ensure_ascii=False)
                self.assertNotIn(proposal.source, encoded)
                self.assertNotIn(str(proposal.proposal_id), encoded)
                self.assertNotIn(user.jti, encoded)

    async def test_trip_only_api_planning_never_persists_sensitive_content(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"trip-only-{uuid4().hex}"
        await self.create_test_users(owner)
        trip_id = uuid4()
        profile = _profile()
        async with self.test_sessionmaker() as session:
            session.add(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=owner,
                    destination_id="da-lat",
                    status="draft",
                    version=1,
                    state_json={"profile": profile.model_dump(mode="json")},
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                )
            )
            await session.commit()
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        statement = "Tôi cần lối đi không có bậc thang"

        class MemoryAwarePlanner(PlannerAgent):
            async def plan(self, profile, *, trip_id, user_preferences=None, **kwargs):
                policy = PlannerMemoryPolicy(profile, user_preferences)
                policy.rank_candidates((_poi(1, "stairs-required"), _poi(2)))
                itinerary = _itinerary("da-lat:poi:002")
                return PlanningResult(
                    itinerary=itinerary,
                    validation=policy.validate(itinerary, _validation()),
                    planner_rounds=1,
                    weather_status={},
                    skill_version="1.2.0",
                    memory_context=policy.summary,
                )

        def runtime_factory(*, context, trace_sink=None, **kwargs):
            return AgentRuntime(
                context=context,
                model=_PaceModel(),
                trace=TraceRecorder(context, trace_sink or AsyncMock()),
                model_provider="fake",
                model_name="synthetic",
            )

        def review_factory(runtime, adapter, **_kwargs):
            async def coordinate(draft):
                return PlanningReviewResult(
                    draft=draft,
                    validation=_validation(),
                    review_results=(),
                    review_rounds_completed=0,
                    requires_user_attention=True,
                    unresolved_high_findings=False,
                )

            return SimpleNamespace(coordinate=coordinate)

        with TestClient(app) as client:
            proposal_result = client.post(
                "/api/memory/proposals",
                json={"statement": statement, "trip_id": str(trip_id)},
                headers=headers,
            )
            self.assertEqual(proposal_result.status_code, 200, proposal_result.text)
            proposal_id = proposal_result.json()["proposals"][0]["proposal_id"]
            decision_path = f"/api/memory/proposals/{proposal_id}"
            decision = client.post(
                decision_path + "/apply-to-trip", json={"expected_version": 1}, headers=headers
            )
            self.assertEqual(decision.status_code, 200, decision.text)
            with (
                patch(
                    "src.modules.trip.trip_planning_service.create_agent_runtime",
                    side_effect=runtime_factory,
                ),
                patch(
                    "src.modules.trip.trip_planning_service.create_planner_agent",
                    side_effect=lambda runtime, **kwargs: MemoryAwarePlanner(None, runtime),
                ),
                patch(
                    "src.modules.trip.trip_planning_service.create_planning_review_agent",
                    side_effect=review_factory,
                ),
                patch(
                    "src.modules.trip.trip_planning_service.get_sessionmaker",
                    return_value=self.test_sessionmaker,
                ),
            ):
                result = client.post(
                    f"/api/trips/{trip_id}/itinerary",
                    json={"expected_version": 1, "session_constraint_ids": [proposal_id]},
                    headers=headers,
                )
                self.assertEqual(result.status_code, 200, result.text)
                started = client.post(
                    f"/api/trips/{trip_id}/itinerary/runs",
                    json={"expected_version": 2, "session_constraint_ids": [proposal_id]},
                    headers=headers,
                )
                self.assertEqual(started.status_code, 202, started.text)
                run_id = started.json()["run_id"]
                polled = started.json()
                for _ in range(200):
                    polled = client.get(
                        f"/api/trips/{trip_id}/itinerary/runs/{run_id}", headers=headers
                    ).json()
                    if polled["status"] != "running":
                        break
                    await asyncio.sleep(0.05)
                self.assertEqual(polled["status"], "completed", polled.get("error_detail"))
                self.assertEqual(polled["result"]["memory_context"]["session_constraint_count"], 1)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["memory_context"]["session_constraint_count"], 1)
            self.assertEqual(result.json()["memory_context"]["excluded_candidate_count"], 1)
            saved = client.get(f"/api/trips/{trip_id}", headers=headers)
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["planning_profile"], polled["result"]["planning_profile"])
            self.assertEqual(saved.json()["planning_profile"]["lodging"]["mode"], "none")
            self.assertEqual(saved.json()["memory_context"]["session_constraint_count"], 0)
            self.assertEqual(client.get("/api/memory", headers=headers).json()["items"], [])
            self.assertEqual(client.delete(decision_path, headers=headers).status_code, 204)
            missing = client.post(
                f"/api/trips/{trip_id}/itinerary",
                json={"expected_version": 3, "session_constraint_ids": [proposal_id]},
                headers=headers,
            )
            self.assertEqual(missing.status_code, 404, missing.text)

        async with self.test_sessionmaker() as session:
            row = (
                await session.execute(
                    text(
                        "SELECT state_json, version FROM trip_states WHERE trip_id=:tid AND user_id=:uid AND destination_id=:dest"
                    ),
                    {"tid": trip_id, "uid": owner, "dest": "da-lat"},
                )
            ).one()
            self.assertEqual(row.version, 3)
            stored = json.dumps(row.state_json, ensure_ascii=False)
            self.assertNotIn(statement, stored)
            self.assertNotIn("trip_only_constraints", stored)
            self.assertNotIn(proposal_id, stored)
            payloads = (
                (
                    await session.execute(
                        text(
                            "SELECT payload FROM trace_events WHERE trip_id=:tid AND user_id=:uid AND destination_id=:dest"
                        ),
                        {"tid": trip_id, "uid": owner, "dest": "da-lat"},
                    )
                )
                .scalars()
                .all()
            )
            for payload in payloads:
                self.assertNotIn(statement, json.dumps(payload, ensure_ascii=False))
                self.assertNotIn(proposal_id, json.dumps(payload))

    async def test_api_updated_memory_changes_next_planner_context(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"memory-planner-{uuid4().hex}"
        await self.create_test_users(owner)
        headers = {
            "Authorization": f"Bearer {self.create_test_jwt(owner)}",
            "Idempotency-Key": str(uuid4()),
        }
        context = AuthenticatedRunContext(user_id=owner, destination_id="da-lat", trip_id=None)
        with TestClient(app) as client:
            body = {**content(), "value": {"preferred_pace": "packed"}}
            created = client.post("/api/memory", json=body, headers=headers)
            self.assertEqual(created.status_code, 201, created.text)
            row = created.json()
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            self.assertEqual(
                PlannerMemoryPolicy(_profile(), snapshot).summary.max_activity_minutes_per_day, 600
            )
            changed = client.put(
                f"/api/memory/{row['memory_id']}",
                json={
                    **body,
                    "value": {"preferred_pace": "relaxed"},
                    "expected_updated_at": row["updated_at"],
                },
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(changed.status_code, 200, changed.text)
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            policy = PlannerMemoryPolicy(_profile(), snapshot)
            self.assertEqual(policy.summary.effective_pace, "relaxed")
            self.assertEqual(policy.summary.max_activity_minutes_per_day, 360)
            self.assertEqual(
                client.delete(f"/api/memory/{row['memory_id']}", headers=headers).status_code, 204
            )
            async with self.test_sessionmaker() as session:
                snapshot = await MemoryReader(session).read_user_preferences(context)
            self.assertIsNone(PlannerMemoryPolicy(_profile(), snapshot).summary.effective_pace)

    async def test_pending_sensitive_proposal_does_not_persist_until_confirmed(self) -> None:
        assert self.test_sessionmaker is not None
        owner, foreign = f"proposal-a-{uuid4().hex}", f"proposal-b-{uuid4().hex}"
        await self.create_test_users(owner, foreign)
        headers = {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}
        other = {"Authorization": f"Bearer {self.create_test_jwt(foreign)}"}
        with TestClient(app) as client:
            response = client.post(
                "/api/memory/proposals",
                json={"statement": "Tôi bị dị ứng với đậu phộng"},
                headers=headers,
            )
            self.assertEqual(response.status_code, 200, response.text)
            proposal = response.json()["proposals"][0]
            path = f"/api/memory/proposals/{proposal['proposal_id']}"
            self.assertEqual(
                client.post(f"{path}/confirm", json={}, headers=headers).status_code, 422
            )
            self.assertEqual(
                client.post(
                    f"{path}/confirm", json={"consent_to_sensitive_storage": True}, headers=other
                ).status_code,
                404,
            )
            async with self.test_sessionmaker() as session:
                count = (
                    await session.execute(
                        text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"),
                        {"uid": owner},
                    )
                ).scalar_one()
                self.assertEqual(count, 0)
            self.assertEqual(client.delete(path, headers=headers).status_code, 204)
            self.assertEqual(
                client.post(
                    f"{path}/confirm", json={"consent_to_sensitive_storage": True}, headers=headers
                ).status_code,
                404,
            )
            response = client.post(
                "/api/memory/proposals",
                json={"statement": "Tôi bị dị ứng với đậu phộng"},
                headers=headers,
            )
            proposal = response.json()["proposals"][0]
            path = f"/api/memory/proposals/{proposal['proposal_id']}/confirm"
            result = client.post(path, json={"consent_to_sensitive_storage": True}, headers=headers)
            self.assertEqual(result.status_code, 201, result.text)
            row = result.json()
            self.assertEqual(
                datetime.fromisoformat(row["expires_at"])
                - datetime.fromisoformat(row["consent_at"]),
                timedelta(days=30),
            )
            replay = client.post(path, json={"consent_to_sensitive_storage": True}, headers=headers)
            self.assertEqual(replay.status_code, 201, replay.text)
            self.assertEqual(replay.json(), row)
            async with self.test_sessionmaker() as session:
                count = (
                    await session.execute(
                        text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"),
                        {"uid": owner},
                    )
                ).scalar_one()
                self.assertEqual(count, 1)

    async def test_api_crud_is_owner_scoped_and_version_guarded_in_postgres(self) -> None:
        owner, foreign = f"memory-a-{uuid4().hex}", f"memory-b-{uuid4().hex}"
        await self.create_test_users(owner, foreign)
        headers = {
            "Authorization": f"Bearer {self.create_test_jwt(owner)}",
            "Idempotency-Key": str(uuid4()),
        }
        other = {
            "Authorization": f"Bearer {self.create_test_jwt(foreign)}",
            "Idempotency-Key": str(uuid4()),
        }
        with TestClient(app) as client:
            result = client.post("/api/memory", json=content(), headers=headers)
            self.assertEqual(result.status_code, 201, result.text)
            row = result.json()
            path = f"/api/memory/{row['memory_id']}"
            partial_body = {**content(), "value": {"preferred_pace": "relaxed"}}
            partial = client.post(
                "/api/memory",
                json=partial_body,
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(partial.status_code, 201, partial.text)
            self.assertEqual(partial.json(), row)
            self.assertEqual(client.get(path, headers=other).status_code, 404)
            self.assertEqual(client.get("/api/memory", headers=other).json()["items"], [])
            payload = {
                **content(),
                "expected_updated_at": row["updated_at"],
                "value": {"preferred_pace": "packed"},
            }
            self.assertEqual(client.put(path, json=payload, headers=other).status_code, 404)
            self.assertEqual(client.delete(path, headers=other).status_code, 404)
            update_headers = {**headers, "Idempotency-Key": str(uuid4())}
            updated = client.put(path, json=payload, headers=update_headers)
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(
                client.put(
                    path, json=payload, headers={**headers, "Idempotency-Key": str(uuid4())}
                ).status_code,
                409,
            )
            self.assertEqual(client.delete(path, headers=headers).status_code, 204)
            self.assertEqual(client.get(path, headers=headers).status_code, 404)
            recreated = client.post(
                "/api/memory",
                json=partial_body,
                headers={**headers, "Idempotency-Key": str(uuid4())},
            )
            self.assertEqual(recreated.status_code, 201, recreated.text)
            self.assertNotEqual(recreated.json()["memory_id"], row["memory_id"])
            self.assertEqual(
                client.delete(
                    f"/api/memory/{recreated.json()['memory_id']}", headers=headers
                ).status_code,
                204,
            )

    async def test_concurrent_workers_deduplicate_and_retention_uses_fixed_clock(self) -> None:
        assert self.test_sessionmaker is not None
        owner = f"memory-{uuid4().hex}"
        await self.create_test_users(owner)
        now = datetime(2030, 1, 1, tzinfo=UTC)
        key = str(uuid4())

        async def save() -> str:
            assert self.test_sessionmaker is not None
            async with self.test_sessionmaker() as session:
                service = MemoryService(session, clock=lambda: now, receipts=MemoryWriteReceipts())
                result = await service.create(
                    owner, CreateMemoryRequest.model_validate(content()), key
                )
                return str(result.memory_id)

        first, second = await asyncio.gather(save(), save())
        self.assertEqual(first, second)
        async with self.test_sessionmaker() as session:
            service = MemoryService(session, clock=lambda: now, receipts=MemoryWriteReceipts())
            sensitive = await service.create(
                owner,
                CreateMemoryRequest.model_validate(
                    {**content("dietary_allergy"), "consent_to_sensitive_storage": True}
                ),
                str(uuid4()),
            )
            self.assertEqual(sensitive.expires_at, now + timedelta(days=30))
            service = MemoryService(session, clock=lambda: now + timedelta(days=31))
            with self.assertRaises(HTTPException) as raised:
                await service.get(owner, sensitive.memory_id)
            self.assertEqual(raised.exception.status_code, 404)
            summary = await purge_expired_records(session, now=now + timedelta(days=31))
            await session.commit()
            self.assertEqual(summary.purged_memories, 1)
            remaining = (
                await session.execute(
                    text("SELECT COUNT(*) FROM memory_items WHERE user_id = :uid"), {"uid": owner}
                )
            ).scalar_one()
            self.assertEqual(remaining, 1)
            summary = await purge_expired_records(session, now=now + timedelta(days=91))
            await session.commit()
            self.assertEqual(summary.purged_memories, 1)
