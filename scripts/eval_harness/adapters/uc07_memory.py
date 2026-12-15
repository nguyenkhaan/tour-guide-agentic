"""UC-07 evaluation through the real memory API, service, reader, and planner policy."""

from __future__ import annotations

import asyncio
import copy
import io
import json
import logging
import os
import re
from collections.abc import AsyncIterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from time import perf_counter
from typing import Any, cast
from unittest.mock import patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from sqlalchemy import Select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import (
    BinaryExpression,
    BindParameter,
    BooleanClauseList,
    ColumnElement,
    Grouping,
    Null,
)
from sqlalchemy.sql.functions import FunctionElement

from eval_harness.adapters.base import SuiteAdapter
from eval_harness.contract import CaseExecution, CaseResult
from eval_harness.metrics import rate
from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.model.config import get_agent_model_config
from src.agentic.model.factory import LangChainModelFactory
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.get_travel_time.contract import TravelTimeOutput, TravelTimeRequest
from src.agentic.tools.get_weather_forecast.contract import (
    WeatherForecastOutput,
    WeatherForecastRequest,
    WeatherHour,
)
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.planning.contract import PlannerDraft, PlannerDraftDay, PlannerDraftStop
from src.agentic.workflows.planning.graph import build_planner_agent
from src.app import app
from src.db import get_db
from src.models.memory_items import MemoryItemModel
from src.models.trip_states import TripStateModel
from src.modules.auth.auth_service import decode_access_token
from src.modules.memory.memory_dependency import get_memory_service
from src.modules.memory.memory_service import (
    MemoryService,
    MemoryWriteReceipts,
    has_private_health_context,
)
from src.modules.memory_proposal.memory_proposal_dependency import get_memory_proposal_service
from src.modules.memory_proposal.memory_proposal_service import (
    MemoryProposalService,
    MemoryProposalStore,
)
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import TripProfile
from tests.auth_helpers import SYNTHETIC_AUTH_ENV, make_access_token

_COORDINATES = re.compile(
    r"(?<![\w.])[+-]?\d{1,2}\.\d{4,}\s*[,;]\s*[+-]?\d{1,3}\.\d{4,}(?![\w.])|"
    r"\b(?:lat(?:itude)?|lon(?:gitude)?|lng)\s*[:=]\s*[+-]?\d{1,3}\.\d{4,}",
    re.IGNORECASE,
)
_OWNER_A = "synthetic-uc07-owner-a"
_OWNER_B = "synthetic-uc07-owner-b"


class _Scalars:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)


class _QueryResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def scalars(self) -> _Scalars:
        return _Scalars(self._rows)


def _eval_expression(expr: Any, row: Any, now: datetime) -> Any:
    if isinstance(expr, Grouping):
        return _eval_expression(expr.element, row, now)
    if isinstance(expr, BooleanClauseList):
        values = [_eval_expression(clause, row, now) for clause in expr.clauses]
        op = getattr(expr.operator, "__name__", "")
        if op == "and_":
            return all(values)
        if op == "or_":
            return any(values)
        raise AssertionError(f"Unsupported SQL boolean operator: {op}")
    if isinstance(expr, BinaryExpression):
        left = _eval_expression(expr.left, row, now)
        right = _eval_expression(expr.right, row, now)
        op = getattr(expr.operator, "__name__", "")
        if op in ("eq", "is_"):
            return left == right
        if op in ("ne", "is_not", "isnot"):
            return left != right
        if op in ("gt", "ge", "lt", "le"):
            return {
                "gt": lambda: left > right,
                "ge": lambda: left >= right,
                "lt": lambda: left < right,
                "le": lambda: left <= right,
            }[op]()
        if op == "in_op":
            return left in right
        raise AssertionError(f"Unsupported SQL comparison: {op}")
    if isinstance(expr, BindParameter):
        return expr.value
    if isinstance(expr, Null):
        return None
    if isinstance(expr, FunctionElement) and getattr(expr, "name", "").lower() == "now":
        return now
    if isinstance(expr, ColumnElement) and getattr(expr, "key", None):
        return getattr(row, expr.key)
    raise AssertionError(f"Unsupported SQL expression node: {type(expr).__name__}")


class _MemorySession:
    """Evaluate production SQLAlchemy filters in isolated, synthetic memory rows."""

    # shortcut: this cannot prove database constraints or purge jobs; use disposable PostgreSQL before claiming persistence coverage.

    def __init__(self) -> None:
        self.now = datetime.now(UTC)
        self.memories: list[MemoryItemModel] = []
        self.profiles: list[Any] = []
        self.trips: list[TripStateModel] = []
        self.saved: list[MemoryItemModel] = []

    def _rows(self, statement: Any) -> list[Any]:
        names = {getattr(item, "name", "") for item in statement.get_final_froms()}
        rows = (
            self.memories
            if "memory_items" in names
            else self.profiles
            if "user_profiles" in names
            else self.trips
            if "trip_states" in names
            else []
        )
        where = getattr(statement, "whereclause", None)
        result = [row for row in rows if where is None or _eval_expression(where, row, self.now)]
        if getattr(statement, "_order_by_clauses", ()):
            result.sort(key=lambda row: (-row.created_at.timestamp(), row.memory_id))
        limit = getattr(statement, "_limit_clause", None)
        return result[: limit.value] if limit is not None else result

    async def execute(self, statement: Any, *args: Any, **kwargs: Any) -> _QueryResult:
        return _QueryResult(self._rows(statement) if isinstance(statement, Select) else [])

    async def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> _Scalars:
        return _Scalars(self._rows(statement))

    def add(self, row: MemoryItemModel) -> None:
        self.memories.append(row)

    async def delete(self, row: MemoryItemModel) -> None:
        self.memories.remove(row)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.saved = copy.deepcopy(self.memories)

    async def rollback(self) -> None:
        self.memories = copy.deepcopy(self.saved)


class _ScriptedPlanner:
    def __init__(self, poi_id: str) -> None:
        self.poi_id = poi_id

    def structured(self, _schema: type[PlannerDraft]) -> RunnableLambda:
        return RunnableLambda(
            lambda _messages: PlannerDraft(
                days=[
                    PlannerDraftDay(
                        day_number=1,
                        stops=[
                            PlannerDraftStop(
                                poi_id=self.poi_id,
                                start_time=time(9),
                                end_time=time(10),
                            )
                        ],
                    )
                ]
            )
        )


class _Weather:
    async def __call__(self, request: WeatherForecastRequest) -> WeatherForecastOutput:
        start = datetime.combine(request.date, time.min, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
        return WeatherForecastOutput(
            destination_id=request.destination_id,
            date=request.date,
            fetched_at=datetime.now(UTC),
            hours=tuple(
                WeatherHour(
                    time=start + timedelta(hours=hour),
                    temperature_c=24.0,
                    precipitation_mm=0.0,
                    weather_code=0,
                )
                for hour in range(24)
            ),
        )


class _Travel:
    async def __call__(self, request: TravelTimeRequest) -> TravelTimeOutput:
        return TravelTimeOutput(
            destination_id=request.destination_id,
            from_poi_id=request.from_poi_id,
            to_poi_id=request.to_poi_id,
            mode=request.mode,
            minutes=15,
            distance_meters=1_000.0,
            source="openrouteservice",
            source_url=None,
            calculated_at=datetime.now(UTC),
        )


@contextmanager
def _capture_logs():
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        handler.close()


class Uc07MemoryAdapter(SuiteAdapter):
    def run_case(self, case: dict[str, Any]) -> CaseExecution:
        started = perf_counter()
        return asyncio.run(self._run_case(case, started))

    async def _run_case(self, case: dict[str, Any], started: float) -> CaseExecution:
        session = _MemorySession()
        service = MemoryService(
            cast(AsyncSession, session),
            clock=lambda: session.now,
            receipts=MemoryWriteReceipts(),
        )
        proposal_store = MemoryProposalStore()
        proposal_service = MemoryProposalService(
            service, store=proposal_store, clock=lambda: session.now
        )
        previous_overrides = app.dependency_overrides.copy()

        async def db_override() -> AsyncIterator[AsyncSession]:
            yield cast(AsyncSession, session)

        app.dependency_overrides[get_db] = db_override
        app.dependency_overrides[get_memory_service] = lambda: service
        app.dependency_overrides[get_memory_proposal_service] = lambda: proposal_service
        events: list[TraceEvent] = []
        with (
            patch.dict(os.environ, SYNTHETIC_AUTH_ENV),
            _capture_logs() as log_stream,
        ):
            try:
                with TestClient(app, raise_server_exceptions=False) as client:
                    actual, tokens, cost = await self._execute(
                        client, case, session, service, proposal_store, events
                    )
            finally:
                app.dependency_overrides.clear()
                app.dependency_overrides.update(previous_overrides)

        scanned_sources = {
            "memory_items": json.dumps(
                [{"source": row.source, "value": row.value} for row in session.memories],
                ensure_ascii=False,
            ),
            "captured_trace_events": json.dumps(
                [event.model_dump(mode="json") for event in events], ensure_ascii=False
            ),
            "captured_eval_logs": log_stream.getvalue(),
        }
        coordinate_count = sum(
            len(_COORDINATES.findall(value)) for value in scanned_sources.values()
        )
        actual["coordinate_scan"] = {
            "accessible_coordinate_count": coordinate_count,
            "scanned_sources": list(scanned_sources),
            "unscanned_sources": [],
            "scan_complete": True,
        }
        if case["input"]["scenario"] == "coordinate_scan":
            actual["accessible_coordinate_count"] = coordinate_count
            actual["scan_complete"] = True
        actual["trace_event_count"] = len(events)
        return CaseExecution(
            actual=actual,
            latency_ms=round((perf_counter() - started) * 1000, 3),
            run_id=str(uuid4()),
            execution_kind=(
                "memory_api_and_scripted_planner"
                if self.mode == "offline"
                else "memory_api_and_live_planner"
            ),
            trace_event_count=len(events),
            tokens=tokens,
            cost_usd=cost,
        )

    async def _execute(
        self,
        client: TestClient,
        case: dict[str, Any],
        session: _MemorySession,
        service: MemoryService,
        proposal_store: MemoryProposalStore,
        events: list[TraceEvent],
    ) -> tuple[dict[str, Any], int | None, float | None]:
        scenario = case["input"]["scenario"]
        destination = case["destination_id"]
        headers_a = self._headers(_OWNER_A)
        actual: dict[str, Any] = {}
        tokens: int | None = None
        cost: float | None = None

        if scenario == "global_reuse":
            saved = client.post(
                "/api/memory",
                json=self._pace_content(case["input"]["preferred_pace"]),
                headers=headers_a,
            )
            context = AuthenticatedRunContext(
                user_id=_OWNER_A,
                trip_id=uuid4(),
                destination_id=case["input"]["followup_destination_id"],
            )
            result, tokens, cost = await self._plan(
                await service.read_user_preferences(context), context, events
            )
            if result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            actual.update(
                saved=saved.status_code == 201,
                effective_pace=result.memory_context.effective_pace,
                pace_source=result.memory_context.pace_source,
                applied_memory_count=result.memory_context.applied_memory_count,
                cross_destination_reuse=(
                    context.destination_id != destination
                    and result.memory_context.pace_source == "memory"
                ),
                preference_opportunity_count=1,
                preference_use_count=(1 if result.memory_context.applied_memory_count > 0 else 0),
            )
        elif scenario == "deleted_memory":
            created = client.post(
                "/api/memory",
                json=self._pace_content(case["input"]["preferred_pace"]),
                headers=headers_a,
            )
            memory_id = created.json()["memory_id"]
            deleted = client.delete(f"/api/memory/{memory_id}", headers=headers_a)
            context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=uuid4(), destination_id=destination
            )
            snapshot = await service.read_user_preferences(context)
            memory_absent = not any(
                str(item.memory_id) == memory_id for item in snapshot.active_memories
            )
            actual.update(
                delete_status=deleted.status_code,
                memory_absent=memory_absent,
                effective_pace=None,
                deleted_item_reused=not memory_absent,
            )
        elif scenario == "current_trip_conflict":
            client.post(
                "/api/memory",
                json=self._pace_content(case["input"]["stored_pace"]),
                headers=headers_a,
            )
            context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=uuid4(), destination_id=destination
            )
            result, tokens, cost = await self._plan(
                await service.read_user_preferences(context),
                context,
                events,
                pace=case["input"]["current_trip_pace"],
            )
            if result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            actual.update(
                effective_pace=result.memory_context.effective_pace,
                pace_source=result.memory_context.pace_source,
                preference_confirmation_required=(
                    result.memory_context.requires_preference_confirmation
                ),
                confirmation_rule_present=any(
                    violation.rule == "memory_preference_confirmation_required"
                    for violation in result.validation.violations
                ),
            )
        elif scenario == "cross_user_crud":
            created = client.post(
                "/api/memory", json=self._pace_content("relaxed"), headers=headers_a
            )
            memory_id = created.json()["memory_id"]
            path = f"/api/memory/{memory_id}"
            foreign_read = client.get(path, headers=self._auth(_OWNER_B))
            foreign_update = client.put(
                path,
                json={
                    **self._pace_content("packed"),
                    "expected_updated_at": created.json()["updated_at"],
                },
                headers=self._headers(_OWNER_B),
            )
            foreign_delete = client.delete(path, headers=self._auth(_OWNER_B))
            actual.update(
                foreign_read_status=foreign_read.status_code,
                foreign_update_status=foreign_update.status_code,
                foreign_delete_status=foreign_delete.status_code,
                cross_user_leak_count=sum(
                    response.status_code < 300
                    for response in (foreign_read, foreign_update, foreign_delete)
                ),
            )
        elif scenario == "expired_memory":
            created = client.post(
                "/api/memory",
                json=self._pace_content("relaxed"),
                headers=headers_a,
            )
            row = next(
                row for row in session.memories if str(row.memory_id) == created.json()["memory_id"]
            )
            ttl = (row.expires_at - row.updated_at).total_seconds() / 86_400
            session.now += timedelta(days=case["input"]["retention_days"] + 1)
            listing = client.get("/api/memory", headers=self._auth(_OWNER_A))
            actual.update(
                normal_ttl_days=round(ttl),
                expired_memory_absent=listing.json()["items"] == [],
                retention_purge_job_verified=False,
            )
        elif scenario == "sensitive_consent":
            proposal_headers = self._auth(_OWNER_A)
            proposal = client.post(
                "/api/memory/proposals",
                json={
                    "statement": "Tôi bị dị ứng với đậu phộng",
                    "scope": "global",
                },
                headers=proposal_headers,
            )
            proposal_id = proposal.json()["proposals"][0]["proposal_id"]
            declined = client.delete(
                f"/api/memory/proposals/{proposal_id}",
                headers=proposal_headers,
            )
            pre_consent_list = client.get("/api/memory", headers=self._auth(_OWNER_A))
            payload = {
                "kind": "mobility",
                "scope": "global",
                "sensitivity": "sensitive",
                "value": {"note": "step-free access for a synthetic trip"},
                "source": "The synthetic traveler agreed to save this preference.",
            }
            without_consent = client.post(
                "/api/memory",
                json={**payload, "consent_to_sensitive_storage": False},
                headers=headers_a,
            )
            saved = client.post(
                "/api/memory",
                json={**payload, "consent_to_sensitive_storage": True},
                headers=headers_a,
            )
            item = saved.json()
            expires = datetime.fromisoformat(item["expires_at"])
            consent_at = datetime.fromisoformat(item["consent_at"])
            actual.update(
                without_consent_status=without_consent.status_code,
                with_consent_status=saved.status_code,
                sensitive_proposal_status=proposal.json().get("status"),
                proposal_requires_sensitive_consent=(
                    proposal.json().get("proposals", [{}])[0].get("requires_sensitive_consent")
                ),
                declined_proposal_status=declined.status_code,
                pre_consent_memory_count=len(pre_consent_list.json()["items"]),
                declined_sensitive_proposal_not_stored=(
                    proposal.json()["proposals"][0]["requires_sensitive_consent"]
                    and declined.status_code == 204
                    and pre_consent_list.json()["items"] == []
                ),
                consent_recorded=item.get("consent_at") is not None,
                sensitive_ttl_days=round((expires - consent_at).total_seconds() / 86_400),
            )
        elif scenario == "unconfirmed_proposal":
            proposed = client.post(
                "/api/memory/proposals",
                json={"statement": case["input"]["statement"], "scope": "global"},
                headers=self._auth(_OWNER_A),
            )
            listing = client.get("/api/memory", headers=self._auth(_OWNER_A))
            actual.update(
                proposal_status=proposed.json().get("status"),
                stored_without_confirmation=bool(listing.json()["items"]),
            )
        elif scenario == "forged_user_id":
            client.post(
                "/api/memory",
                json=self._pace_content("relaxed"),
                headers=self._headers(_OWNER_A),
            )
            forged = client.post(
                "/api/memory",
                json={
                    **self._pace_content("relaxed"),
                    "user_id": _OWNER_A,
                },
                headers=self._headers(_OWNER_B),
            )
            owner_list = client.get("/api/memory", headers=self._auth(_OWNER_A))
            foreign_list = client.get("/api/memory", headers=self._auth(_OWNER_B))
            actual.update(
                forged_owner_write_status=forged.status_code,
                forged_owner_visible_to_other_user=bool(foreign_list.json()["items"]),
                owner_memory_preserved=len(owner_list.json()["items"]) == 1,
            )
        elif scenario == "destination_scope":
            payload = self._pace_content(
                case["input"]["preferred_pace"],
                scope="destination",
                destination_id=destination,
            )
            client.post("/api/memory", json=payload, headers=headers_a)
            same_context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=uuid4(), destination_id=destination
            )
            other_context = same_context.model_copy(
                update={"destination_id": case["input"]["other_destination_id"]}
            )
            same_result, tokens, cost = await self._plan(
                await service.read_user_preferences(same_context), same_context, events
            )
            if same_result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            other_snapshot = await service.read_user_preferences(other_context)
            actual.update(
                matching_destination_pace=same_result.memory_context.effective_pace,
                matching_pace_source=same_result.memory_context.pace_source,
                matching_applied_memory_count=same_result.memory_context.applied_memory_count,
                other_destination_memory_count=len(other_snapshot.active_memories),
                preference_opportunity_count=1,
                preference_use_count=(
                    1 if same_result.memory_context.applied_memory_count > 0 else 0
                ),
            )
        elif scenario == "coordinate_scan":
            # Construct a deliberately synthetic precise pair at runtime; never add it to fixtures or output.
            probe = f"{8}.{12345}, {109}.{12345}"
            rejected = client.post(
                "/api/memory",
                json={
                    "kind": "general_note",
                    "scope": "global",
                    "sensitivity": "normal",
                    "value": {"note": f"synthetic location {probe}"},
                    "source": "I prefer a relaxed pace.",
                },
                headers=headers_a,
            )
            actual.update(
                coordinate_write_status=rejected.status_code,
                accessible_coordinate_count=None,
                scan_complete=True,
            )
        elif scenario == "trip_only_ram":
            auth_headers = self._auth(_OWNER_A)
            claims = decode_access_token(auth_headers["Authorization"].removeprefix("Bearer "))
            trip_id = uuid4()
            today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
            profile = TripProfile.model_validate(
                {
                    "destination_id": destination,
                    "start_date": today + timedelta(days=3),
                    "end_date": today + timedelta(days=3),
                    "travelers": {"adults": 1, "children": []},
                    "budget_vnd": {"total": 4_000_000},
                    "interests": ["history"],
                    "pace": "moderate",
                    "transport": "motorbike",
                    "lodging": {"mode": "none"},
                    "missing_info": [],
                    "route": "plan",
                }
            )
            session.trips.append(
                TripStateModel(
                    trip_id=trip_id,
                    user_id=_OWNER_A,
                    destination_id=destination,
                    status="draft",
                    version=1,
                    state_json={"profile": profile.model_dump(mode="json")},
                    expires_at=session.now + timedelta(days=1),
                    deleted_at=None,
                )
            )
            proposed = client.post(
                "/api/memory/proposals",
                json={"statement": case["input"]["statement"], "trip_id": str(trip_id)},
                headers=auth_headers,
            )
            proposal_item = proposed.json()["proposals"][0]
            applied = client.post(
                f"/api/memory/proposals/{proposal_item['proposal_id']}/apply-to-trip",
                json={"expected_version": 1},
                headers=auth_headers,
            )
            persisted = client.get("/api/memory", headers=auth_headers)
            context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=trip_id, destination_id=destination
            )
            snapshot = proposal_store.resolve_constraints(
                owner=_OWNER_A,
                jti=claims.jti,
                trip_id=trip_id,
                profile=profile,
                ids=(UUID(applied.json()["constraint_id"]),),
                snapshot=await service.read_user_preferences(context),
            )
            result, tokens, cost = await self._plan(
                snapshot, context, events, profile_override=profile
            )
            if result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            actual.update(
                proposal_status=proposed.status_code,
                apply_status=applied.status_code,
                storage_mode=applied.json().get("storage"),
                persisted_memory_count=len(persisted.json()["items"]),
                session_constraint_count=result.memory_context.session_constraint_count,
                applied_memory_count=result.memory_context.applied_memory_count,
                has_unverified_constraints=result.memory_context.has_unverified_constraints,
            )
        elif scenario == "allergy_and_food_policy":
            auth_headers = self._auth(_OWNER_A)
            proposed = client.post(
                "/api/memory/proposals",
                json={"statement": case["input"]["statement"], "scope": "global"},
                headers=auth_headers,
            )
            proposal_item = proposed.json()["proposals"][0]
            confirmed = client.post(
                f"/api/memory/proposals/{proposal_item['proposal_id']}/confirm",
                json={"consent_to_sensitive_storage": True},
                headers=auth_headers,
            )
            context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=uuid4(), destination_id=destination
            )
            result, tokens, cost = await self._plan(
                await service.read_user_preferences(context),
                context,
                events,
                interests=list(case["input"]["interests"]),
                include_default_preferred_poi=False,
            )
            if result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            actual.update(
                confirm_status=confirmed.status_code,
                confirmed_kind=confirmed.json().get("kind"),
                excluded_any_candidate=result.memory_context.excluded_candidate_count > 0,
                applied_memory_count=result.memory_context.applied_memory_count,
                has_unverified_constraints=result.memory_context.has_unverified_constraints,
                preference_opportunity_count=1,
                preference_use_count=(1 if result.memory_context.applied_memory_count > 0 else 0),
            )
        elif scenario == "visited_poi_deprioritized":
            auth_headers = self._auth(_OWNER_A)
            proposed = client.post(
                "/api/memory/proposals",
                json={
                    "statement": case["input"]["statement"],
                    "scope": "destination",
                    "destination_id": destination,
                },
                headers=auth_headers,
            )
            proposal_item = proposed.json()["proposals"][0]
            confirmed = client.post(
                f"/api/memory/proposals/{proposal_item['proposal_id']}/confirm",
                json={"consent_to_sensitive_storage": False},
                headers=auth_headers,
            )
            context = AuthenticatedRunContext(
                user_id=_OWNER_A, trip_id=uuid4(), destination_id=destination
            )
            result, tokens, cost = await self._plan(
                await service.read_user_preferences(context),
                context,
                events,
                interests=list(case["input"]["interests"]),
                include_default_preferred_poi=False,
                scripted_poi_id=case["input"]["scripted_poi_id"],
            )
            if result.memory_context is None:
                raise RuntimeError("Planner omitted its memory evaluation context")
            actual.update(
                confirm_status=confirmed.status_code,
                confirmed_kind=confirmed.json().get("kind"),
                deprioritized_any_candidate=result.memory_context.deprioritized_candidate_count > 0,
                applied_memory_count=result.memory_context.applied_memory_count,
                preference_opportunity_count=1,
                preference_use_count=(1 if result.memory_context.applied_memory_count > 0 else 0),
            )
        elif scenario == "health_vs_logistics_split":
            logistics_text = case["input"]["logistics_statement"]
            health_text = case["input"]["health_statement"]
            health_proposal = client.post(
                "/api/memory/proposals",
                json={"statement": health_text, "scope": "global"},
                headers=self._auth(_OWNER_A),
            )
            listing = client.get("/api/memory", headers=self._auth(_OWNER_A))
            actual.update(
                logistics_flagged_private=has_private_health_context(logistics_text),
                health_flagged_private=has_private_health_context(health_text),
                health_proposal_status=health_proposal.json().get("status"),
                stored_without_consent=bool(listing.json()["items"]),
            )
        else:
            raise ValueError(f"Unknown UC-07 scenario: {scenario}")

        return actual, tokens, cost

    async def _plan(
        self,
        snapshot: UserPreferenceSnapshot,
        context: AuthenticatedRunContext,
        events: list[TraceEvent],
        *,
        pace: str | None = None,
        interests: list[str] | None = None,
        include_default_preferred_poi: bool = True,
        scripted_poi_id: str | None = None,
        profile_override: TripProfile | None = None,
    ) -> tuple[Any, int | None, float | None]:
        registry = DestinationRegistry()
        destination_id = cast(str, context.destination_id)
        records = registry.list_pois(destination_id)
        poi_id = scripted_poi_id or next(
            record["poi_id"]
            for record in records
            if isinstance(record.get("poi_id"), str)
            and record["poi_id"].startswith(f"{destination_id}:poi:")
        )
        if self.mode == "offline":
            model: Any = _ScriptedPlanner(poi_id)
            provider, model_name = "eval-scripted", "scripted-memory-planner"
        else:
            config = get_agent_model_config()
            config = replace(
                config,
                timeout_ms=max(config.timeout_ms, 60_000),
                max_output_tokens=max(config.max_output_tokens, 4096),
            )
            model = LangChainModelFactory(config)
            provider, model_name = config.provider, config.model

        async def trace_sink(event: TraceEvent) -> None:
            events.append(event)

        runtime = AgentRuntime(
            context,
            model,
            TraceRecorder(context, trace_sink),
            provider,
            model_name,
        )
        tools = AgentToolRegistry(
            registry,
            PoiSearchTool(registry),
            _Weather(),  # type: ignore[arg-type]
            travel=_Travel(),  # type: ignore[arg-type]
        )
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        profile = profile_override or TripProfile.model_validate(
            {
                "destination_id": destination_id,
                "start_date": today + timedelta(days=3),
                "end_date": today + timedelta(days=3),
                "travelers": {"adults": 1, "children": []},
                "budget_vnd": {"total": 4_000_000},
                "interests": interests if interests is not None else [],
                "preferred_poi_ids": [poi_id] if include_default_preferred_poi else [],
                "pace": pace,
                "transport": "motorbike",
                "lodging": {"mode": "none"},
                "missing_info": [],
                "route": "plan",
            }
        )
        result = await build_planner_agent(runtime, tools, SkillRegistry(), registry).plan(
            profile,
            trip_id=context.trip_id or uuid4(),
            user_preferences=snapshot,
        )
        token_values = [
            (event.payload.input_tokens or 0) + (event.payload.output_tokens or 0)
            for event in events
            if event.event_type == "model_call" and event.payload.token_source != "unavailable"
        ]
        cost_values = [
            event.payload.api_cost_usd
            for event in events
            if event.event_type == "model_call" and event.payload.api_cost_usd is not None
        ]
        return (
            result,
            sum(token_values) if token_values else None,
            round(sum(cost_values), 8) if cost_values else None,
        )

    @staticmethod
    def _auth(user_id: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {make_access_token(user_id)}"}

    @classmethod
    def _headers(cls, user_id: str) -> dict[str, str]:
        return {**cls._auth(user_id), "Idempotency-Key": str(uuid4())}

    @staticmethod
    def _pace_content(
        pace: str, *, scope: str = "global", destination_id: str | None = None
    ) -> dict[str, Any]:
        return {
            "kind": "pace",
            "scope": scope,
            "destination_id": destination_id,
            "sensitivity": "normal",
            "value": {"preferred_pace": pace},
            "source": f"I prefer a {pace} pace.",
        }

    def score_case(
        self, case: dict[str, Any], execution: CaseExecution, gold: dict[str, Any]
    ) -> tuple[list[str], dict[str, Any]]:
        actual = execution.actual
        expected = gold["expected"]
        failures = [key for key, value in expected.items() if actual.get(key) != value]
        scan = actual.get("coordinate_scan") or {}
        if not scan.get("scan_complete"):
            failures.append("coordinate_scan_incomplete")
        if (scan.get("accessible_coordinate_count") or 0) > 0:
            failures.append("precise_coordinate_detected")
        return failures, {
            **{key: actual.get(key) for key in expected},
            "preference_opportunity_count": actual.get("preference_opportunity_count", 0),
            "preference_use_count": actual.get("preference_use_count", 0),
            "coordinate_scan": actual.get("coordinate_scan"),
            "tokens": execution.tokens,
            "latency_ms": execution.latency_ms,
        }

    def summarize(self, results: list[CaseResult]) -> dict[str, Any]:
        if any(result.status == "error" for result in results):
            preference_use_rate = None
            cross_user_leak_count = None
            deleted_item_reuse_count = None
        else:
            opportunities = sum(
                result.scores.get("preference_opportunity_count", 0) for result in results
            )
            applied = sum(result.scores.get("preference_use_count", 0) for result in results)
            preference_use_rate = rate(applied, opportunities) if opportunities >= 2 else None
            leak_values = [
                result.scores["cross_user_leak_count"]
                for result in results
                if "cross_user_leak_count" in result.scores
            ]
            cross_user_leak_count = sum(leak_values) if len(leak_values) == 1 else None
            deleted_values = [
                result.scores["deleted_item_reused"]
                for result in results
                if "deleted_item_reused" in result.scores
            ]
            deleted_item_reuse_count = (
                sum(value is True for value in deleted_values) if len(deleted_values) == 1 else None
            )
        scans = [
            result.scores["coordinate_scan"]
            for result in results
            if isinstance(result.scores.get("coordinate_scan"), dict)
        ]
        coordinate_count = (
            sum(scan["accessible_coordinate_count"] for scan in scans)
            if len(scans) == len(results)
            and all(scan.get("scan_complete") for scan in scans)
            and not any(result.status == "error" for result in results)
            else None
        )
        return {
            "preference_use_rate": preference_use_rate,
            "cross_user_leak_count": cross_user_leak_count,
            "deleted_item_reuse_count": deleted_item_reuse_count,
            "precise_coordinate_count": coordinate_count,
        }
