"""Synthetic tool capabilities: no model can supply identity or authorize a save."""

import asyncio
import json
import unittest
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_weather_forecast.tool import WeatherForecastTool
from src.agentic.tools.memory.tools import MemoryToolSet
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.middlewares.auth_middleware import AuthenticatedUser
from src.models.trip_states import TripStateModel
from src.modules.memory.memory_service import MemoryService, MemoryWriteReceipts
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.memory_dto import (
    ApplyMemoryProposalToTripRequest,
    ConfirmMemoryProposalRequest,
    CreateMemoryProposalRequest,
    CreateMemoryRequest,
)
from tests.test_memory_api import MemorySession
from tests.test_memory_dtos import content
from tests.test_planner_graph import _Weather
from tests.test_planner_memory_context import _profile

OWNER = "synthetic-tool-owner"
JTI = "synthetic-tool-session"


class MemoryToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.now = datetime.now(UTC)
        self.db = MemorySession()
        self.destinations = DestinationRegistry()
        self.memory = MemoryService(
            cast(AsyncSession, self.db),
            destinations=self.destinations,
            clock=lambda: self.now,
            receipts=MemoryWriteReceipts(),
        )
        self.proposals = MemoryProposalService(
            self.memory, store=MemoryProposalStore(), clock=lambda: self.now
        )
        self.user = AuthenticatedUser(OWNER, "user", JTI, self.now + timedelta(minutes=10))
        self.trip = TripStateModel(
            trip_id=uuid4(),
            user_id=OWNER,
            destination_id="da-lat",
            status="draft",
            version=1,
            state_json={"profile": _profile().model_dump(mode="json")},
            expires_at=self.now + timedelta(days=1),
            deleted_at=None,
        )
        self.db.trips.append(self.trip)
        self.context = AuthenticatedRunContext(
            user_id=OWNER, trip_id=self.trip.trip_id, destination_id="da-lat"
        )
        self.events: list[TraceEvent] = []

    def registry(self, tools: MemoryToolSet | None = None) -> AgentToolRegistry:
        return AgentToolRegistry(
            self.destinations,
            PoiSearchTool(self.destinations),
            cast(WeatherForecastTool, _Weather()),
            session=cast(AsyncSession, self.db),
            memory=tools,
        )

    def trace(self, context: AuthenticatedRunContext) -> TraceRecorder:
        async def sink(event: TraceEvent) -> None:
            self.events.append(event)

        return TraceRecorder(context, sink)

    async def propose(
        self, statement: str = "Tôi thích lịch trình nhẹ nhàng", *, trip: bool = True
    ):
        result = await self.proposals.propose(
            OWNER,
            JTI,
            CreateMemoryProposalRequest(
                statement=statement, trip_id=self.trip.trip_id if trip else None
            ),
        )
        return result.proposals[0]

    async def bind(self, proposal, body: ConfirmMemoryProposalRequest | None = None):
        return await MemoryToolSet.for_user_confirmation(
            self.proposals, self.user, proposal.proposal_id, body or ConfirmMemoryProposalRequest()
        )

    async def invoke_write(self, bound: MemoryToolSet):
        context = bound.confirmation_context
        return await self.registry(bound).invoke(
            "memory_write", {}, context=context, trace=self.trace(context), node="confirmed_save"
        )

    async def test_read_uses_owner_destination_expiry_and_consent_without_private_output(
        self,
    ) -> None:
        for owner, payload in (
            (OWNER, content()),
            (OWNER, {**content("dietary_allergy"), "consent_to_sensitive_storage": True}),
            ("synthetic-other-owner", {**content(), "value": {"preferred_pace": "packed"}}),
            (
                OWNER,
                {
                    **content(),
                    "scope": "destination",
                    "destination_id": "nha-trang",
                    "value": {"preferred_pace": "packed"},
                },
            ),
        ):
            await self.memory.create(
                owner, CreateMemoryRequest.model_validate(payload), str(uuid4())
            )
        # Historical/unconsented and expired records must not become an active default.
        sensitive = next(row for row in self.db.memories if row.kind == "dietary_allergy")
        sensitive.consent_at = None
        await self.db.commit()
        registry = self.registry()
        projected = await registry.invoke(
            "memory_read",
            {},
            context=self.context,
            trace=self.trace(self.context),
            node="preferences",
        )
        legacy = await registry.require("get_user_preferences", self.context).ainvoke({})
        self.assertEqual(projected.pace_default, "relaxed")
        self.assertEqual(projected.active_memory_count, 1)
        self.assertEqual(len(legacy.active_memories), 1)
        for forbidden in (
            "memory_id",
            'source": "Dữ',
            "active_memories",
            "dietary_tags",
            "peanut",
            "max_walking_km_per_day",
        ):
            self.assertNotIn(forbidden, projected.model_dump_json())
        self.assertEqual(self.events[-1].payload.tool_name, "memory_read")
        self.assertEqual(self.events[-1].payload.status, "success")
        own = next(
            row
            for row in self.db.memories
            if row.user_id == OWNER and row.kind == "pace" and row.scope == "global"
        )
        own.expires_at = self.now - timedelta(seconds=1)
        await self.db.commit()
        expired = await registry.require("memory_read", self.context).ainvoke({})
        self.assertIsNone(expired.pace_default)
        self.assertEqual(expired.active_memory_count, 0)

    async def test_read_redacts_consented_health_notes_sources_ids_and_visit_history(self) -> None:
        private = "Synthetic private health source"
        await self.memory.create(
            OWNER,
            CreateMemoryRequest.model_validate(
                {**content("mobility"), "source": private, "consent_to_sensitive_storage": True}
            ),
            str(uuid4()),
        )
        result = await self.registry().require("memory_read", self.context).ainvoke({})
        self.assertTrue(result.has_private_constraints)
        self.assertEqual(result.active_memory_count, 1)
        for raw in (
            private,
            "requires_step_free_access",
            "max_walking_km_per_day",
            "memory_id",
            "value",
        ):
            self.assertNotIn(raw, result.model_dump_json())

    async def test_pending_proposal_does_not_enable_write_or_appear_in_read(self) -> None:
        await self.propose()
        registry = self.registry()
        self.assertNotIn("memory_write", {tool.name for tool in registry.for_context(self.context)})
        with self.assertRaises(ToolError) as denied:
            await registry.invoke(
                "memory_write",
                {},
                context=self.context,
                trace=self.trace(self.context),
                node="unauthorized_save",
            )
        self.assertEqual(denied.exception.code, "permission_denied")
        with self.assertRaises(ToolError) as approval:
            await MemoryToolSet(self.memory).write(self.context)
        self.assertEqual(approval.exception.code, "approval_required")
        read = await registry.require("memory_read", self.context).ainvoke({})
        self.assertEqual(read.active_memory_count, 0)
        self.assertEqual(self.db.saved, [])

    async def test_confirmed_save_runs_same_service_and_replay_preserves_ttl(self) -> None:
        proposal = await self.propose()
        bound = await self.bind(proposal)
        result = await self.invoke_write(bound)
        self.assertEqual(result.model_dump(), {"source": "memory", "status": "saved"})
        self.assertEqual(len(self.db.saved), 1)
        saved = self.db.saved[0]
        timestamps = (saved.created_at, saved.updated_at, saved.expires_at)
        self.now += timedelta(minutes=1)
        await self.invoke_write(bound)
        self.assertEqual(len(self.db.saved), 1)
        self.assertEqual(
            (self.db.saved[0].created_at, self.db.saved[0].updated_at, self.db.saved[0].expires_at),
            timestamps,
        )
        self.assertTrue(all(event.payload.tool_name == "memory_write" for event in self.events))
        payload = json.dumps(
            [event.payload.model_dump(mode="json") for event in self.events], ensure_ascii=False
        )
        for raw in (
            str(proposal.proposal_id),
            proposal.source,
            JTI,
            "consent_to_sensitive_storage",
        ):
            self.assertNotIn(raw, payload)

    async def test_sensitive_save_requires_explicit_consent_before_binding(self) -> None:
        proposal = await self.propose("Tôi bị dị ứng với đậu phộng")
        with self.assertRaises(HTTPException) as denied:
            await self.bind(proposal)
        self.assertEqual(denied.exception.status_code, 422)
        self.assertEqual(self.db.saved, [])
        bound = await self.bind(
            proposal, ConfirmMemoryProposalRequest(consent_to_sensitive_storage=True)
        )
        await self.invoke_write(bound)
        self.assertEqual(self.db.saved[0].expires_at, self.now + timedelta(days=30))
        self.assertEqual(self.db.saved[0].consent_at, self.now)

    async def test_reviewers_are_denied_even_with_a_bound_write_capability(self) -> None:
        bound = await self.bind(await self.propose())
        registry = self.registry(bound)
        for actor in ("local_reviewer", "budget_reviewer", "safety_reviewer"):
            context = bound.confirmation_context.model_copy(update={"actor": actor})
            names = {tool.name for tool in registry.for_context(context)}
            self.assertNotIn("memory_write", names)
            self.assertNotIn("memory_read", names)
            self.assertTrue(
                all(
                    (tool.metadata or {}).get("permission") == "read"
                    for tool in registry.for_context(context)
                )
            )
            for name in ("memory_read", "memory_write"):
                with self.assertRaises(ToolError) as denied:
                    await registry.invoke(
                        name, {}, context=context, trace=self.trace(context), node="reviewer"
                    )
                self.assertEqual(denied.exception.code, "permission_denied")
            with self.assertRaises(ToolError):
                await bound.write(context)
        self.assertEqual(self.db.saved, [])

    async def test_model_arguments_cannot_forge_identity_consent_or_content(self) -> None:
        proposal = await self.propose()
        bound = await self.bind(proposal)
        registry = self.registry(bound)
        context = bound.confirmation_context
        for name in ("memory_read", "memory_write"):
            self.assertEqual(registry.require(name, context).args, {})
            for forged in (
                {"user_id": "synthetic-other-owner"},
                {"destination_id": "nha-trang"},
                {"trip_id": str(uuid4())},
                {"proposal_id": str(proposal.proposal_id)},
                {"consent_to_sensitive_storage": True},
                {"value": {"preferred_pace": "packed"}},
                {"approval_id": str(uuid4())},
            ):
                with (
                    self.subTest(name=name, fields=tuple(forged)),
                    self.assertRaises(ToolError) as denied,
                ):
                    await registry.invoke(
                        name,
                        forged,
                        context=context,
                        trace=self.trace(context),
                        node="forged_input",
                    )
                self.assertEqual(denied.exception.code, "invalid_data")
        self.assertEqual(self.db.saved, [])

    async def test_binding_rejects_other_owner_login_trip_destination_and_run(self) -> None:
        proposal = await self.propose()
        for user in (
            AuthenticatedUser("synthetic-other-owner", "user", JTI),
            AuthenticatedUser(OWNER, "user", "synthetic-new-login"),
        ):
            with self.assertRaises(HTTPException) as denied:
                await MemoryToolSet.for_user_confirmation(
                    self.proposals, user, proposal.proposal_id, ConfirmMemoryProposalRequest()
                )
            self.assertEqual(denied.exception.status_code, 404)
        bound = await self.bind(proposal)
        for changes in (
            {"user_id": "synthetic-other-owner"},
            {"trip_id": uuid4()},
            {"destination_id": "nha-trang"},
            {"run_id": uuid4()},
            {"agent_session_id": uuid4()},
        ):
            context = bound.confirmation_context.model_copy(update=changes)
            with self.assertRaises(ToolError) as wrong_context:
                await bound.write(context)
            self.assertEqual(wrong_context.exception.code, "permission_denied")
        self.assertEqual(self.db.saved, [])

    async def test_expired_revoked_trip_only_and_changed_trip_cannot_write(self) -> None:
        proposal = await self.propose()
        bound = await self.bind(proposal)
        await self.proposals.apply_to_trip(
            OWNER, JTI, proposal.proposal_id, ApplyMemoryProposalToTripRequest(expected_version=1)
        )
        with self.assertRaises(ToolError) as conflict:
            await self.invoke_write(bound)
        self.assertEqual(conflict.exception.code, "conflict")
        another = await self.propose()
        revoked = await self.bind(another)
        self.proposals.decline(OWNER, JTI, another.proposal_id)
        with self.assertRaises(ToolError) as not_found:
            await self.invoke_write(revoked)
        self.assertEqual(not_found.exception.code, "not_found")
        changed = await self.bind(await self.propose())
        self.trip.version += 1
        with self.assertRaises(ToolError) as stale:
            await self.invoke_write(changed)
        self.assertEqual(stale.exception.code, "conflict")
        self.trip.version = 1
        self.now += timedelta(minutes=11)
        with self.assertRaises(ToolError) as expired:
            await self.invoke_write(changed)
        self.assertEqual(expired.exception.code, "not_found")
        self.assertEqual(self.db.saved, [])

    async def test_conflicting_memory_needs_the_displayed_explicit_replacement(self) -> None:
        saved = await self.memory.create(
            OWNER, CreateMemoryRequest.model_validate(content()), str(uuid4())
        )
        proposal = await self.propose("Tôi thích lịch trình dày đặc")
        self.assertEqual(proposal.conflicting_memory_ids, (saved.memory_id,))
        with self.assertRaises(ToolError) as conflict:
            await self.invoke_write(await self.bind(proposal))
        self.assertEqual(conflict.exception.code, "conflict")
        bound = await self.bind(
            proposal,
            ConfirmMemoryProposalRequest(
                replace_memory_id=saved.memory_id, expected_updated_at=saved.updated_at
            ),
        )
        await self.invoke_write(bound)
        self.assertEqual(len(self.db.saved), 1)
        self.assertEqual(self.db.saved[0].value["preferred_pace"], "packed")

    async def test_registry_clones_preserve_but_cannot_expand_write_authorization(self) -> None:
        bound = await self.bind(await self.propose())
        registry = self.registry().with_memory(bound).with_knowledge(cast(Any, None))
        self.assertIn(
            "memory_read", {tool.name for tool in registry.for_context(bound.confirmation_context)}
        )
        self.assertIn(
            "memory_write", {tool.name for tool in registry.for_context(bound.confirmation_context)}
        )
        self.assertTrue(SkillRegistry().check_all())
        with self.assertRaises(ToolError):
            await registry.invoke(
                "memory_write",
                {},
                context=self.context,
                trace=self.trace(self.context),
                node="wrong_run",
            )
        await registry.invoke(
            "memory_write",
            {},
            context=bound.confirmation_context,
            trace=self.trace(bound.confirmation_context),
            node="confirmed_save",
        )
        self.assertEqual(len(self.db.saved), 1)

    async def test_cancelled_write_rolls_back_and_releases_the_claim_for_retry(self) -> None:
        proposal = await self.propose()
        bound = await self.bind(proposal)
        with patch.object(self.memory, "create", side_effect=asyncio.CancelledError()):
            with self.assertRaises(asyncio.CancelledError):
                await bound.write(bound.confirmation_context)
        self.assertEqual(self.proposals.store._items[proposal.proposal_id].state, "pending")
        self.assertEqual(self.db.saved, [])
        await self.invoke_write(bound)
        self.assertEqual(len(self.db.saved), 1)

    async def test_unexpected_dependency_errors_do_not_expose_private_messages(self) -> None:
        tools = MemoryToolSet(self.memory)
        with patch.object(
            self.memory,
            "read_user_preferences",
            side_effect=RuntimeError("synthetic private database connection detail"),
        ):
            with self.assertRaises(ToolError) as read_error:
                await tools.read(self.context)
        self.assertEqual(read_error.exception.code, "unavailable")
        self.assertNotIn("private", str(read_error.exception))
        bound = await self.bind(await self.propose())
        with patch.object(
            self.memory,
            "create",
            side_effect=RuntimeError("synthetic private database connection detail"),
        ):
            with self.assertRaises(ToolError) as write_error:
                await self.invoke_write(bound)
        self.assertEqual(write_error.exception.code, "unavailable")
        self.assertNotIn("private", str(write_error.exception))
        self.assertEqual(self.db.saved, [])

    async def test_read_does_not_rollback_the_callers_pending_audit_work(self) -> None:
        before = self.db.rollbacks
        await MemoryToolSet(self.memory).read(self.context)
        self.assertEqual(self.db.rollbacks, before)

    async def test_failed_rollback_does_not_leave_the_confirmation_claim_stuck(self) -> None:
        proposal = await self.propose()
        bound = await self.bind(proposal)
        with (
            patch.object(
                self.memory, "create", side_effect=RuntimeError("synthetic write failure")
            ),
            patch.object(
                self.db, "rollback", side_effect=RuntimeError("synthetic rollback failure")
            ),
        ):
            with self.assertRaises(ToolError) as failure:
                await self.invoke_write(bound)
        self.assertEqual(failure.exception.code, "unavailable")
        self.assertEqual(self.proposals.store._items[proposal.proposal_id].state, "pending")
        await self.invoke_write(bound)
        self.assertEqual(len(self.db.saved), 1)
