"""Phase 1 RED behavior and entrypoint contracts for Chat tong approvals and trip lookup."""

import json
import re
import unittest
from dataclasses import fields
from datetime import UTC, date, datetime, timedelta
from importlib import import_module
from inspect import iscoroutinefunction, signature
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.tools.adjust_itinerary.contract import (
    AdjustItineraryChatbotToolInput,
    AdjustItineraryToolInput,
)
from src.agentic.tools.chatbot_bundle import build_chatbot_capabilities
from src.agentic.tools.create_itinerary.contract import (
    CreateItineraryChatbotToolInput,
    CreateItineraryToolInput,
)
from src.agentic.tools.get_opening_hours.contract import OpeningHoursArguments
from src.agentic.tools.get_poi.contract import GetPoiArguments
from src.agentic.tools.get_travel_time.contract import TravelTimeArguments
from src.agentic.tools.get_weather_forecast.contract import WeatherForecastArguments
from src.agentic.tools.query_location_knowledge.contract import QueryLocationKnowledgeInput
from src.agentic.tools.search_poi.contract import SearchPoiArguments
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.assistant_chat.contract import (
    ASSISTANT_CHAT_SYSTEM_PROMPT,
    AssistantChatResult,
    build_assistant_chat_system_prompt,
)
from src.app import app
from src.models.trip_states import TripStateModel
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from tests.auth_helpers import bearer_headers, use_synthetic_auth
from tests.test_agentic_tool_registry import _PoiHandler, _WeatherHandler
from tests.test_chatbot_model_tool_calling import _StructuredOnlyProvider
from tests.test_planner_agent_refactor import _InMemoryReadSession

NOW = datetime.now(UTC)


def _json_payload(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return json.loads(json.dumps(value, default=str))


def _collect_key(payload: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(payload, dict):
        for item_key, item_value in payload.items():
            if item_key == key:
                found.append(item_value)
            else:
                found.extend(_collect_key(item_value, key))
    elif isinstance(payload, (list, tuple)):
        for item in payload:
            found.extend(_collect_key(item, key))
    return found


class _RecordingTripSession(_InMemoryReadSession):
    """Read-only trip session that records accidental domain writes."""

    def __init__(self, trips: list[TripStateModel], now: datetime) -> None:
        super().__init__(trips=trips, now=now)
        self.writes: list[str] = []

    def add(self, item: Any) -> None:
        self.writes.append("add")

    async def delete(self, item: Any) -> None:
        self.writes.append("delete")

    async def flush(self) -> None:
        self.writes.append("flush")

    async def commit(self) -> None:
        self.writes.append("commit")


def _trip_row(
    owner: str,
    destination_id: str,
    title: str,
    *,
    trip_id: Any | None = None,
    status: str = "draft",
    deleted_at: datetime | None = None,
    expires_at: datetime | None = None,
) -> TripStateModel:
    return TripStateModel(
        trip_id=trip_id or uuid4(),
        user_id=owner,
        destination_id=destination_id,
        title=title,
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 21),
        status=status,
        version=1,
        state_json={},
        created_at=NOW,
        updated_at=NOW,
        deleted_at=deleted_at,
        expires_at=expires_at or NOW + timedelta(days=1),
    )


class ChatTongBestPracticeToolContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.destinations = DestinationRegistry()
        self.context = AuthenticatedRunContext(
            user_id="synthetic-user", trip_id=None, destination_id=None, actor="chatbot"
        )
        self.events: list[TraceEvent] = []

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    def _capabilities(self):
        module = import_module("src.agentic.tools.chatbot_bundle")
        runtime = AgentRuntime(
            context=self.context,
            model=_StructuredOnlyProvider(),
            trace=TraceRecorder(self.context, self._sink),
            model_provider="fake",
            model_name="synthetic-offline-model",
        )
        return module.build_chatbot_capabilities(
            runtime,
            destinations=self.destinations,
            poi=_PoiHandler(),
            weather=_WeatherHandler(),
            session=AsyncMock(spec=AsyncSession),
        )

    def test_chatbot_tools_include_read_only_trip_lookup_and_rich_descriptions(self) -> None:
        capabilities = self._capabilities()
        tools = {tool.name: tool for tool in capabilities.tools}
        expected = {
            "create_itinerary",
            "adjust_itinerary",
            "query_location_knowledge",
            "search_poi",
            "get_poi",
            "get_opening_hours",
            "get_weather_forecast",
            "get_travel_time",
            "list_user_trips",
            "get_user_trip_detail",
            "get_current_datetime",
        }
        self.assertEqual(set(tools), expected)
        for name, tool in tools.items():
            with self.subTest(tool=name):
                description = str(tool.description or "").strip()
                self.assertGreaterEqual(
                    len(re.findall(r"[.!?](?:\s|$)", description)),
                    3,
                    f"{name} description must explain when to use and when not to use it",
                )
                lowered = description.lower()
                self.assertTrue(
                    any(marker in lowered for marker in ("do not", "never", "not use", "avoid")),
                    f"{name} description must state when not to use it",
                )
        for name in ("create_itinerary", "adjust_itinerary"):
            description = str(tools[name].description)
            with self.subTest(tool=name, caveat="max_trip_days"):
                self.assertIn("max_trip_days=5", description)
                self.assertIn('lodging_mode="none"', description)
        for name in ("list_user_trips", "get_user_trip_detail"):
            with self.subTest(tool=name):
                self.assertIn("read-only", str(tools[name].description).lower())

    def test_chatbot_tool_fields_explain_when_to_use_and_parameter_caveats(self) -> None:
        contracts = (
            (
                CreateItineraryToolInput,
                (
                    "start_date",
                    "end_date",
                    "adults",
                    "budget_total_vnd",
                    "lodging_mode",
                    "accommodation_poi_id",
                ),
            ),
            (
                CreateItineraryChatbotToolInput,
                ("destination_id", "must_include_poi_ids", "must_exclude_poi_ids"),
            ),
            (
                AdjustItineraryToolInput,
                ("target_days", "feedback", "expected_version", "lodging_mode", "budget_total_vnd"),
            ),
            (AdjustItineraryChatbotToolInput, ("trip_id", "accommodation_poi_id")),
            (SearchPoiArguments, ("query", "category", "limit")),
            (GetPoiArguments, ("poi_id",)),
            (OpeningHoursArguments, ("poi_id", "date")),
            (WeatherForecastArguments, ("date",)),
            (TravelTimeArguments, ("from_poi_id", "to_poi_id", "mode")),
            (QueryLocationKnowledgeInput, ("question", "poi_id", "language", "mode")),
        )
        for model, field_names in contracts:
            for field_name in field_names:
                with self.subTest(model=model.__name__, field=field_name):
                    self.assertIn(field_name, model.model_fields)
                    field = model.model_fields[field_name]
                    description = str(field.description or "").strip()
                    self.assertGreaterEqual(
                        len(description),
                        20,
                        f"{model.__name__}.{field_name} needs a descriptive caveat",
                    )
        create_fields = CreateItineraryToolInput.model_fields
        self.assertIn("max_trip_days=5", create_fields["start_date"].description or "")
        self.assertIn("max_trip_days=5", create_fields["end_date"].description or "")
        adjust_fields = AdjustItineraryToolInput.model_fields
        self.assertIn("budget_total_vnd", adjust_fields)
        self.assertIn("no-op", (adjust_fields["target_days"].description or "").lower())


class AssistantChatApprovalContractTests(unittest.TestCase):
    def test_result_exposes_approval_requests_and_trip_selection_defaults(self) -> None:
        field_names = {item.name for item in fields(AssistantChatResult)}
        self.assertIn("approval_requests", field_names)
        self.assertIn("trip_selection", field_names)
        result = AssistantChatResult(answer="Không có thay đổi nào cần xác nhận.")
        self.assertEqual(tuple(result.approval_requests), ())
        self.assertIsNone(result.trip_selection)

    def test_prompt_requires_truthfulness_and_explicit_click_approval(self) -> None:
        prompt = build_assistant_chat_system_prompt("Skill catalog", DestinationRegistry()).lower()
        self.assertIn(ASSISTANT_CHAT_SYSTEM_PROMPT.lower(), prompt)
        for fragment in (
            "packing",
            "before choosing a destination",
            "never guess",
            "price",
            "ok",
            "đồng ý",
            "lưu luôn",
            "approval",
            "casual",
            "locked",
            "completed",
            "incident",
            "max_trip_days=5",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, prompt)


class ChatTongTripLookupBehaviorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.events: list[TraceEvent] = []
        self.owner = "owner-a"
        self.other = "owner-b"
        self.trip_a1 = _trip_row(self.owner, "da-lat", "Da Lat weekend")
        self.trip_a2 = _trip_row(self.owner, "da-lat", "Da Lat family")
        self.trip_a3 = _trip_row(self.owner, "nha-trang", "Nha Trang beach")
        self.trip_b = _trip_row(self.other, "da-lat", "Foreign secret trip")
        self.expired = _trip_row(
            self.owner, "da-lat", "Expired trip", expires_at=NOW - timedelta(minutes=1)
        )
        self.deleted = _trip_row(
            self.owner, "da-lat", "Deleted trip", deleted_at=NOW - timedelta(minutes=1)
        )
        self.session = _RecordingTripSession(
            [
                self.trip_a1,
                self.trip_a2,
                self.trip_a3,
                self.trip_b,
                self.expired,
                self.deleted,
            ],
            now=NOW,
        )

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    def _bundle(self, *, session: Any | None = None, destination_id: str | None = None):
        context = AuthenticatedRunContext(
            user_id=self.owner,
            trip_id=None,
            destination_id=destination_id,
            actor="chatbot",
        )
        runtime = AgentRuntime(
            context=context,
            model=_StructuredOnlyProvider(),
            trace=TraceRecorder(context, self._sink),
            model_provider="fake",
            model_name="synthetic-offline-model",
        )
        return build_chatbot_capabilities(
            runtime,
            destinations=DestinationRegistry(),
            poi=_PoiHandler(),
            weather=_WeatherHandler(),
            session=session or self.session,
        )

    async def _invoke(self, bundle, name: str, arguments: dict[str, Any]):
        names = {tool.name for tool in bundle.tools}
        self.assertIn(name, names, f"{name} is missing from the chatbot bundle")
        if name not in names:
            return None
        tool = bundle.tool_registry.require(name, bundle.context)
        return await bundle.tool_registry.invoke_bound(
            tool,
            arguments,
            context=bundle.context,
            trace=TraceRecorder(bundle.context, self._sink),
            node="chatbot_tool",
            destinations=DestinationRegistry(),
        )

    async def test_list_user_trips_returns_only_jwt_owned_active_trips(self) -> None:
        result = await self._invoke(self._bundle(), "list_user_trips", {})
        payload = _json_payload(result)
        blob = json.dumps(payload)
        returned_ids = {str(value) for value in _collect_key(payload, "trip_id")}
        self.assertEqual(
            returned_ids,
            {
                str(self.trip_a1.trip_id),
                str(self.trip_a2.trip_id),
                str(self.trip_a3.trip_id),
            },
        )
        self.assertNotIn(str(self.trip_b.trip_id), blob)
        self.assertNotIn(self.trip_b.title, blob)
        self.assertNotIn("user_id", blob)
        self.assertNotIn(self.owner, blob)
        self.assertNotIn(self.other, blob)
        for title in (self.trip_a1.title, self.trip_a2.title, self.trip_a3.title):
            self.assertIn(title, blob)
        self.assertEqual(self.session.writes, [])

    async def test_list_user_trips_filters_an_optional_destination(self) -> None:
        result = await self._invoke(self._bundle(), "list_user_trips", {"destination_id": "da-lat"})
        payload = _json_payload(result)
        returned_ids = {str(value) for value in _collect_key(payload, "trip_id")}
        self.assertEqual(returned_ids, {str(self.trip_a1.trip_id), str(self.trip_a2.trip_id)})
        self.assertNotIn(str(self.trip_a3.trip_id), json.dumps(payload))
        self.assertEqual(self.session.writes, [])

    async def test_list_user_trips_rejects_an_unknown_destination_before_query(self) -> None:
        with self.assertRaises(ToolError) as raised:
            await self._invoke(
                self._bundle(),
                "list_user_trips",
                {"destination_id": "synthetic-unknown"},
            )
        self.assertEqual(raised.exception.code, "invalid_data")
        self.assertEqual(self.session.writes, [])

    async def test_get_user_trip_detail_returns_only_the_owned_trip(self) -> None:
        result = await self._invoke(
            self._bundle(), "get_user_trip_detail", {"trip_id": str(self.trip_a1.trip_id)}
        )
        payload = _json_payload(result)
        blob = json.dumps(payload)
        self.assertIn(str(self.trip_a1.trip_id), blob)
        self.assertIn(self.trip_a1.title, blob)
        self.assertNotIn(str(self.trip_b.trip_id), blob)
        self.assertNotIn(self.trip_b.title, blob)
        self.assertNotIn("user_id", blob)
        self.assertEqual(self.session.writes, [])

    async def test_get_user_trip_detail_rejects_a_foreign_trip_as_not_found(self) -> None:
        with self.assertRaises(ToolError) as raised:
            await self._invoke(
                self._bundle(), "get_user_trip_detail", {"trip_id": str(self.trip_b.trip_id)}
            )
        self.assertEqual(raised.exception.code, "not_found")
        self.assertEqual(self.session.writes, [])

    async def test_trip_lookup_runs_when_chatbot_context_is_unpinned(self) -> None:
        bundle = self._bundle(destination_id=None)
        listed = await self._invoke(bundle, "list_user_trips", {})
        self.assertIsNotNone(listed)
        detailed = await self._invoke(
            bundle, "get_user_trip_detail", {"trip_id": str(self.trip_a1.trip_id)}
        )
        self.assertIsNotNone(detailed)
        self.assertIn(str(self.trip_a1.trip_id), json.dumps(_json_payload(detailed)))
        self.assertEqual(self.session.writes, [])

    def test_trip_lookup_schemas_hide_ownership_and_identity(self) -> None:
        bundle = self._bundle()
        tools = {tool.name: tool for tool in bundle.tools}
        for name in ("list_user_trips", "get_user_trip_detail"):
            with self.subTest(tool=name):
                self.assertIn(name, tools)
                if name not in tools:
                    continue
                fields = set(tools[name].args)
                self.assertNotIn("user_id", fields)
                self.assertNotIn("actor", fields)
                self.assertNotIn("approval_id", fields)
                self.assertIn("destination_id", fields)
        if "list_user_trips" in tools:
            self.assertNotIn("trip_id", set(tools["list_user_trips"].args))
        if "get_user_trip_detail" in tools:
            self.assertIn("trip_id", set(tools["get_user_trip_detail"].args))


class ChatTongPlanningSeamContractTests(unittest.TestCase):
    def test_trip_planning_exposes_preview_and_commit_seams(self) -> None:
        for name in (
            "preview_draft_plan_for_chat",
            "preview_replan_for_chat",
            "commit_staged_create",
            "commit_staged_adjust",
        ):
            with self.subTest(method=name):
                self.assertTrue(hasattr(TripPlanningService, name), f"{name} is missing")
                if hasattr(TripPlanningService, name):
                    self.assertTrue(iscoroutinefunction(getattr(TripPlanningService, name)))

    def test_internal_create_supports_a_preview_only_mode(self) -> None:
        parameters = signature(TripPlanningService._create_itinerary).parameters
        self.assertIn("preview_only", parameters)


class ChatTongApprovalRouteBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        use_synthetic_auth(self)
        self.owner = "route-owner"
        self.headers = bearer_headers(self.owner)
        self.session_id = uuid4()
        self.approval_id = uuid4()
        self.selection_id = uuid4()
        self.trip_id = uuid4()
        self.service = SimpleNamespace(
            confirm_approval=AsyncMock(),
            cancel_approval=AsyncMock(),
            select_trip=AsyncMock(),
        )
        app.dependency_overrides[get_assistant_chat_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.pop, get_assistant_chat_service, None)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def _base(self) -> str:
        return f"/api/assistant-chat/sessions/{self.session_id}"

    def _confirm_url(self) -> str:
        return f"{self._base()}/approvals/{self.approval_id}/confirm"

    def _cancel_url(self) -> str:
        return f"{self._base()}/approvals/{self.approval_id}/cancel"

    def _select_url(self) -> str:
        return f"{self._base()}/trip-selections/{self.selection_id}/select"

    def _assert_error(self, response, status: int) -> None:
        self.assertEqual(response.status_code, status, response.text)
        body = response.json()
        self.assertEqual(set(body), {"path", "timestamp", "detail"})
        self.assertEqual(body["path"], response.request.url.path)
        self.assertTrue(body["detail"])

    def _assert_user_forwarded(self, mock: AsyncMock) -> list[Any]:
        call = mock.await_args
        self.assertIsNotNone(call, "the route did not call the service")
        values = [*call.args, *call.kwargs.values()]
        user = next(
            (value for value in values if getattr(value, "user_id", None) == self.owner), None
        )
        self.assertIsNotNone(
            user, f"the service must receive the JWT AuthenticatedUser, got {values!r}"
        )
        self.assertTrue(getattr(user, "jti", None), "the service must receive the JWT jti")
        return values

    def test_approval_confirm_and_cancel_require_jwt(self) -> None:
        body = {"idempotency_key": "approve-0001", "consent_to_sensitive_storage": False}
        confirm = self.client.post(self._confirm_url(), json=body)
        self.assertEqual(confirm.status_code, 401, confirm.text)
        cancel = self.client.post(self._cancel_url())
        self.assertEqual(cancel.status_code, 401, cancel.text)
        self.service.confirm_approval.assert_not_awaited()
        self.service.cancel_approval.assert_not_awaited()

    def test_approval_confirm_rejects_invalid_idempotency_before_service(self) -> None:
        for invalid in ("short", "UPPERCASE-0001", "approve_0001", "x" * 65):
            with self.subTest(invalid=invalid):
                response = self.client.post(
                    self._confirm_url(), json={"idempotency_key": invalid}, headers=self.headers
                )
                self._assert_error(response, 422)
                self.service.confirm_approval.assert_not_awaited()

    def test_approval_confirm_forwards_jwt_owner_and_consent_to_service(self) -> None:
        self.service.confirm_approval.side_effect = HTTPException(409, "stale version")
        response = self.client.post(
            self._confirm_url(),
            json={"idempotency_key": "approve-0001", "consent_to_sensitive_storage": True},
            headers=self.headers,
        )
        self._assert_error(response, 409)
        values = self._assert_user_forwarded(self.service.confirm_approval)
        rendered = [str(value) for value in values]
        self.assertIn(str(self.session_id), rendered)
        self.assertIn(str(self.approval_id), rendered)
        request = next(value for value in values if hasattr(value, "idempotency_key"))
        self.assertEqual(request.idempotency_key, "approve-0001")
        self.assertTrue(request.consent_to_sensitive_storage)

    def test_approval_confirm_never_accepts_an_ownership_override(self) -> None:
        self.service.confirm_approval.side_effect = HTTPException(409, "stale version")
        response = self.client.post(
            self._confirm_url(),
            json={
                "idempotency_key": "approve-0001",
                "consent_to_sensitive_storage": False,
                "user_id": "attacker",
            },
            headers=self.headers,
        )
        self.assertIn(response.status_code, (409, 422), response.text)
        if response.status_code == 422:
            self.service.confirm_approval.assert_not_awaited()
        else:
            self._assert_user_forwarded(self.service.confirm_approval)

    def test_approval_cancel_maps_a_missing_approval_to_404(self) -> None:
        self.service.cancel_approval.side_effect = HTTPException(404, "not found")
        response = self.client.post(self._cancel_url(), headers=self.headers)
        self._assert_error(response, 404)
        values = self._assert_user_forwarded(self.service.cancel_approval)
        rendered = [str(value) for value in values]
        self.assertIn(str(self.session_id), rendered)
        self.assertIn(str(self.approval_id), rendered)

    def test_trip_selection_forwards_jwt_owner_and_trip_id(self) -> None:
        self.service.select_trip.side_effect = HTTPException(404, "not found")
        response = self.client.post(
            self._select_url(), json={"trip_id": str(self.trip_id)}, headers=self.headers
        )
        self._assert_error(response, 404)
        values = self._assert_user_forwarded(self.service.select_trip)
        rendered = [str(value) for value in values]
        rendered.extend(str(getattr(value, "trip_id", "")) for value in values)
        self.assertIn(str(self.session_id), rendered)
        self.assertIn(str(self.selection_id), rendered)
        self.assertIn(str(self.trip_id), rendered)

    def test_trip_selection_maps_a_superseded_selection_to_409(self) -> None:
        self.service.select_trip.side_effect = HTTPException(409, "superseded")
        response = self.client.post(
            self._select_url(), json={"trip_id": str(self.trip_id)}, headers=self.headers
        )
        self._assert_error(response, 409)
        self._assert_user_forwarded(self.service.select_trip)


class ChatTongBudgetValidationTests(unittest.TestCase):
    def test_replan_budget_rejects_negative_values(self) -> None:
        from src.modules.trip.trip_dto import ReplanItineraryRequest

        with self.assertRaises(ValidationError):
            ReplanItineraryRequest(expected_version=1, budget_total_vnd=-1)


if __name__ == "__main__":
    unittest.main()
