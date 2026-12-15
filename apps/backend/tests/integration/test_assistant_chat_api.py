import asyncio
import json
import os
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.agentic.model import config as model_config
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.chatbot_bundle import ChatbotCapabilities, build_chatbot_capabilities
from src.agentic.tools.registry import AgentToolRegistry
from src.agentic.tools.retrieve_knowledge.tool import RetrieveKnowledgeTool
from src.agentic.tools.search_poi.tool import PoiSearchTool
from src.agentic.tools.shared.contract import ToolError
from src.app import app
from src.modules.assistant_chat.assistant_chat_dependency import get_assistant_chat_service
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService
from src.modules.narration.narration_dto import CitationResponse, NarrationResponse
from src.modules.trip.trip_dto import ReplanItineraryRequest
from src.modules.trip.trip_planning_service import TripPlanningService
from src.services.destination_registry import DestinationRegistry
from src.shared.itinerary_dto import ItineraryResponse
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference, Travelers, TripProfile
from tests.assistant_chat_provider import AssistantChatProvider
from tests.auth_helpers import make_access_token, use_synthetic_auth
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.test_agentic_tool_registry import _PoiHandler, _WeatherHandler
from tests.test_planner_graph import START, _draft, _Model, _Travel, _valid_day, _Weather

OWNER = "assistant-owner"
OTHER = "assistant-other"
CREATE = "/api/assistant-chat/sessions"
SESSIONS = "/api/agent-sessions"
TURN = {"content": "Help me think through my travel preferences.", "client_turn_id": "turn-0001"}
CONTEXT_WINDOW = 2048
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-provider-test-material"
DA_LAT_POI = "da-lat:poi:002"
NHA_TRANG_POI = "nha-trang:poi:002"
PLAN_TITLE = "Synthetic Nha Trang draft"
CREATE_ARGS = {
    "start_date": START.isoformat(),
    "end_date": (START + timedelta(days=1)).isoformat(),
    "adults": 2,
    "children": 0,
    "budget_total_vnd": 4_000_000,
    "lodging_mode": "none",
}
CHATBOT_TOOL_NAMES = frozenset(
    {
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
)


def _tool_call(name: str, arguments: dict[str, object], call_id: str) -> list[dict[str, object]]:
    return [
        {
            "id": call_id,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }
    ]


class AssistantChatApiTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        use_synthetic_auth(self)
        await self.create_test_users(OWNER, OTHER)
        self.provider = AssistantChatProvider()
        provider_url = self.enterContext(self.provider.serve())
        self.enterContext(
            patch.dict(
                os.environ, {"OPENAI_API_BASE": provider_url, "OPENAI_BASE_URL": provider_url}
            )
        )
        self.enterContext(
            patch.multiple(
                model_config,
                AGENT_MODEL_PROVIDER="openai",
                AGENT_MODEL="gpt-4o-mini",
                AGENT_API_KEY=SYNTHETIC_MODEL_CREDENTIAL,
                AGENT_TIMEOUT_MS=1200,
                AGENT_MAX_RETRIES=0,
                AGENT_MAX_OUTPUT_TOKENS=80,
                AGENT_CONTEXT_WINDOW_TOKENS=CONTEXT_WINDOW,
            )
        )
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers=self._headers(OWNER),
            )
        )

    def _headers(self, owner: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.create_test_jwt(owner)}"}

    def _assert_error(self, response: httpx.Response, status: int) -> None:
        self.assertEqual(response.status_code, status)
        body = response.json()
        self.assertEqual(set(body), {"path", "timestamp", "detail"})
        self.assertEqual(body["path"], response.request.url.path)
        datetime.fromisoformat(body["timestamp"])
        self.assertTrue(body["detail"])

    async def _create(self, body: dict | None = None) -> dict:
        response = await self.client.post(CREATE, json=body or {})
        self.assertEqual(response.status_code, 201)
        return response.json()

    async def _send(self, session_id: str, body: dict | None = None) -> httpx.Response:
        return await self.client.post(f"{CREATE}/{session_id}/messages", json=body or TURN)

    async def _rows(self, query: str, **params):
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as database:
            return (await database.execute(text(query), params)).mappings().all()

    async def _messages(self, session_id: str):
        return await self._rows(
            "SELECT message_id, role, content FROM messages "
            "WHERE agent_session_id = :session_id ORDER BY created_at, message_id",
            session_id=UUID(session_id),
        )

    async def _trip(self) -> UUID:
        trip_id = uuid4()
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker.begin() as database:
            await database.execute(
                text(
                    "INSERT INTO trip_states (trip_id, user_id, destination_id, expires_at) "
                    "VALUES (:trip_id, :owner, 'da-lat', :expires_at)"
                ),
                {
                    "trip_id": trip_id,
                    "owner": OWNER,
                    "expires_at": datetime.now(UTC) + timedelta(days=1),
                },
            )
        return trip_id

    async def _seed(self, *, kind: str, trip_id: UUID | None = None) -> str:
        session_id = uuid4()
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker.begin() as database:
            await database.execute(
                text(
                    "INSERT INTO agent_sessions "
                    "(agent_session_id, user_id, kind, destination_id, trip_id, status, created_at, updated_at) "
                    "VALUES (:session_id, :owner, :kind, :destination_id, :trip_id, 'active', NOW(), NOW())"
                ),
                {
                    "session_id": session_id,
                    "owner": OWNER,
                    "kind": kind,
                    "destination_id": "da-lat" if trip_id is not None else None,
                    "trip_id": trip_id,
                },
            )
        return str(session_id)

    async def _seed_history(self, session_id: str, contents: Sequence[str]) -> None:
        assert self.test_sessionmaker is not None
        timestamp = datetime.now(UTC) - timedelta(minutes=1)
        async with self.test_sessionmaker.begin() as database:
            await database.execute(
                text(
                    "INSERT INTO messages (message_id, agent_session_id, user_id, role, content, created_at) "
                    "VALUES (:message_id, :session_id, :owner, :role, :content, :created_at)"
                ),
                [
                    {
                        "message_id": uuid4(),
                        "session_id": UUID(session_id),
                        "owner": OWNER,
                        "role": "assistant" if index % 2 else "user",
                        "content": content,
                        "created_at": timestamp + timedelta(seconds=index),
                    }
                    for index, content in enumerate(contents)
                ],
            )

    async def test_create_empty_or_titled_session_uses_jwt_owner_and_no_trip(self) -> None:
        title = "Cu\u1ed9c tr\u00f2 chuy\u1ec7n"
        for body in ({}, {"title": title}):
            with self.subTest(body=body):
                result = await self._create(body)
                expected = {
                    "kind": "assistant_chat",
                    "title": body.get("title"),
                    "destination_id": None,
                    "trip_id": None,
                    "status": "active",
                }
                self.assertEqual({key: result[key] for key in expected}, expected)
                rows = await self._rows(
                    "SELECT user_id, kind, title, trip_id, destination_id, status "
                    "FROM agent_sessions WHERE agent_session_id = :session_id",
                    session_id=UUID(result["agent_session_id"]),
                )
                self.assertEqual([dict(row) for row in rows], [{"user_id": OWNER, **expected}])

    async def test_database_rejects_assistant_trip_at_named_constraint(self) -> None:
        trip_id = await self._trip()
        with self.assertRaises(IntegrityError) as raised:
            await self._seed(kind="assistant_chat", trip_id=trip_id)
        self.assertIn("ck_agent_sessions_assistant_no_trip", str(raised.exception.orig))

    async def test_create_rejects_invalid_title_and_each_forbidden_field(self) -> None:
        trip_id = await self._trip()
        for field, value in (
            ("title", "x" * 256),
            ("user_id", OTHER),
            ("kind", "place_qa"),
            ("trip_id", str(trip_id)),
            ("destination_id", "da-lat"),
        ):
            with self.subTest(field=field):
                self._assert_error(await self.client.post(CREATE, json={field: value}), 422)
        self.assertEqual(await self._rows("SELECT agent_session_id FROM agent_sessions"), [])

    async def test_send_rejects_invalid_content_and_turn_id_independently(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        for field, value in (
            ("content", " \t\n"),
            ("content", "x" * 2001),
            ("client_turn_id", "short"),
            ("client_turn_id", "x" * 65),
            ("client_turn_id", "SYNTHETIC-TURN"),
            ("role", "assistant"),
        ):
            with self.subTest(field=field, length=len(value)):
                self._assert_error(await self._send(session_id, {**TURN, field: value}), 422)
        self.assertEqual(await self._messages(session_id), [])
        self.assertEqual(self.provider.requests, [])

    async def test_create_requires_jwt_with_otherwise_valid_request(self) -> None:
        self.client.headers.pop("Authorization")
        self._assert_error(await self.client.post(CREATE, json={}), 401)

    async def test_send_requires_jwt_for_valid_session_and_message(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        self.client.headers.pop("Authorization")
        self._assert_error(await self._send(session_id), 401)

    async def test_two_turns_send_chronological_messages_with_tool_catalog_and_trace(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        question = "How do I pick the right time of year?"
        first = await self._send(session_id)
        second = await self._send(session_id, {"content": question})
        self.assertEqual([first.status_code, second.status_code], [201, 201])
        self.assertEqual(len(self.provider.requests), 2)
        for request in self.provider.requests:
            for field in ("tool_choice", "functions", "response_format"):
                self.assertNotIn(field, request)
            tools = request["tools"]
            self.assertEqual({tool["function"]["name"] for tool in tools}, CHATBOT_TOOL_NAMES)
            schema = json.dumps(tools)
            for field in ('"user_id"', '"actor"', '"approval_id"'):
                self.assertNotIn(field, schema)
            self.assertEqual(request["messages"][0]["role"], "system")
            self.assertTrue(request["messages"][0]["content"].strip())
        self.assertEqual(
            [
                (message["role"], message["content"])
                for message in self.provider.requests[1]["messages"][1:]
            ],
            [("user", TURN["content"]), ("assistant", self.provider.answer), ("user", question)],
        )
        turns = [first.json(), second.json()]
        self.assertNotEqual(turns[0]["run_id"], turns[1]["run_id"])
        for turn, expected in zip(turns, (TURN["content"], question), strict=True):
            self.assertEqual(set(turn), {"run_id", "user_message", "assistant_message"})
            run_id = str(UUID(turn["run_id"]))
            for role, content in (("user", expected), ("assistant", self.provider.answer)):
                self.assertEqual(turn[f"{role}_message"]["agent_session_id"], session_id)
                self.assertEqual(turn[f"{role}_message"]["role"], role)
                self.assertEqual(turn[f"{role}_message"]["content"], content)
                self.assertFalse(turn[f"{role}_message"]["citations_json"])
            trace = await self._rows(
                "SELECT user_id, trip_id, destination_id, feature, node, event_type, payload "
                "FROM trace_events WHERE run_id = :run_id",
                run_id=run_id,
            )
            calls = [row for row in trace if row["event_type"] == "model_call"]
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["node"], "assistant_chat_respond")
            self.assertEqual({row["feature"] for row in trace}, {"chatbot"})
            self.assertEqual(
                (calls[0]["user_id"], calls[0]["trip_id"], calls[0]["destination_id"]),
                (OWNER, None, None),
            )
            self.assertFalse({row["event_type"] for row in trace} & {"tool_call", "skill_call"})
            payloads = json.dumps([row["payload"] for row in trace])
            self.assertNotIn(expected, payloads)
            self.assertNotIn(self.provider.answer, payloads)
        persisted = await self._messages(session_id)
        returned_ids = {
            turn[f"{role}_message"]["message_id"]
            for turn in turns
            for role in ("user", "assistant")
        }
        self.assertEqual(len(persisted), 4)
        self.assertEqual({str(row["message_id"]) for row in persisted}, returned_ids)
        listing = await self.client.get(f"{SESSIONS}/{session_id}/messages")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual({row["message_id"] for row in listing.json()["items"]}, returned_ids)

    async def test_clock_tool_uses_fresh_local_time_without_changing_cached_prompt_prefix(
        self,
    ) -> None:
        session_id = (await self._create())["agent_session_id"]
        snapshots = (
            (datetime(2026, 12, 31, 16, 59, tzinfo=UTC), "2026-12-31T23:59:00+07:00"),
            (datetime(2026, 12, 31, 17, 1, tzinfo=UTC), "2027-01-01T00:01:00+07:00"),
        )
        for instant, expected in snapshots:
            self.provider.tool_calls.append(_tool_call("get_current_datetime", {}, "call-clock"))
            with patch("src.agentic.tools.get_current_datetime.tool.datetime") as clock:
                clock.now.side_effect = lambda timezone: instant.astimezone(timezone)
                response = await self._send(
                    session_id, {"content": "Bây giờ là ngày mấy, mấy giờ?"}
                )
            self.assertEqual(response.status_code, 201, response.text)
            clock.now.assert_called_once()
            tool_message = next(
                message
                for message in self.provider.requests[-1]["messages"]
                if message["role"] == "tool"
            )
            self.assertEqual(
                json.loads(tool_message["content"]),
                {"current_datetime": expected, "timezone": "Asia/Ho_Chi_Minh"},
            )
            trace = await self._rows(
                "SELECT destination_id, trip_id, payload FROM trace_events "
                "WHERE run_id = :run_id AND event_type = 'tool_call'",
                run_id=str(UUID(response.json()["run_id"])),
            )
            self.assertEqual(len(trace), 1)
            self.assertEqual(trace[0]["payload"]["tool_name"], "get_current_datetime")
            self.assertEqual(trace[0]["payload"]["permission"], "read")
            self.assertEqual(trace[0]["payload"]["status"], "success")
            self.assertIsNone(trace[0]["destination_id"])
            self.assertIsNone(trace[0]["trip_id"])
        self.assertEqual(len(self.provider.requests), 4)
        first = self.provider.requests[0]
        for request in self.provider.requests:
            self.assertEqual(request["messages"][0], first["messages"][0])
            self.assertEqual(request["tools"], first["tools"])
        system_prompt = first["messages"][0]["content"]
        self.assertNotIn("2026-12-31", system_prompt)
        self.assertNotIn("2027-01-01", system_prompt)
        self.assertEqual(len(await self._messages(session_id)), 4)

    async def test_unpinned_lookup_tool_uses_the_declared_destination_and_trace(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        self.provider.tool_calls.append(
            [
                {
                    "id": "call-search-da-lat",
                    "type": "function",
                    "function": {
                        "name": "search_poi",
                        "arguments": json.dumps({"destination_id": "da-lat", "limit": 3}),
                    },
                }
            ]
        )

        response = await self._send(
            session_id,
            {"content": "Find a few places in Da Lat.", "client_turn_id": "turn-0002"},
        )

        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(len(self.provider.requests), 2)
        tool_messages = [
            message
            for message in self.provider.requests[1]["messages"]
            if message["role"] == "tool"
        ]
        self.assertEqual(len(tool_messages), 1)
        self.assertIn('"destination_id":"da-lat"', tool_messages[0]["content"].replace(" ", ""))
        trace = await self._rows(
            "SELECT user_id, trip_id, destination_id, feature, node, event_type "
            "FROM trace_events WHERE run_id = :run_id AND event_type = 'tool_call'",
            run_id=str(UUID(response.json()["run_id"])),
        )
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace[0]["node"], "assistant_chat_tools")
        self.assertEqual(trace[0]["feature"], "chatbot")
        self.assertEqual(
            (trace[0]["user_id"], trace[0]["trip_id"], trace[0]["destination_id"]),
            (OWNER, None, "da-lat"),
        )

    async def test_history_uses_at_most_twenty_prior_messages_in_chronological_order(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        prior = [f"turn {index}" for index in range(22)]
        await self._seed_history(session_id, prior)

        self.assertEqual((await self._send(session_id)).status_code, 201)
        prompt = self.provider.requests[-1]["messages"]
        self.assertEqual([message["content"] for message in prompt[1:-1]], prior[-20:])
        self.assertEqual(prompt[-1]["content"], TURN["content"])

    async def test_context_budget_evicts_long_older_history_even_below_twenty_messages(
        self,
    ) -> None:
        session_id = (await self._create())["agent_session_id"]
        newest = ["Recent question", "Recent reply"]
        dense_text = " e q z j x h k w " * 105
        old = [f"Older message {index} {dense_text}" for index in range(6)]
        await self._seed_history(session_id, old + newest)

        self.assertEqual((await self._send(session_id)).status_code, 201)
        prompt = [message["content"] for message in self.provider.requests[-1]["messages"][1:]]
        self.assertEqual(prompt[-3:], [*newest, TURN["content"]])
        self.assertNotIn(old[0], prompt)
        self.assertLess(len("".join(prompt)), len("".join(old + newest)))

    async def test_wrong_owner_cannot_send_or_manage_an_assistant_session(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        self.client.headers.update(self._headers(OTHER))
        self._assert_error(await self._send(session_id), 404)
        self._assert_error(await self.client.get(f"{SESSIONS}/{session_id}"), 404)
        self._assert_error(await self.client.get(f"{SESSIONS}/{session_id}/messages"), 404)
        self._assert_error(
            await self.client.patch(f"{SESSIONS}/{session_id}", json={"title": "other"}), 404
        )
        self._assert_error(await self.client.delete(f"{SESSIONS}/{session_id}"), 404)
        listing = await self.client.get(SESSIONS)
        self.assertEqual(listing.status_code, 200)
        self.assertNotIn(session_id, {item["agent_session_id"] for item in listing.json()["items"]})
        self.assertEqual(await self._messages(session_id), [])
        self.assertEqual(self.provider.requests, [])
        self.client.headers.update(self._headers(OWNER))
        owner_session = await self.client.get(f"{SESSIONS}/{session_id}")
        self.assertEqual(owner_session.status_code, 200)
        self.assertNotEqual(owner_session.json()["title"], "other")

    async def test_send_rejects_each_existing_session_kind(self) -> None:
        valid_session = (await self._create())["agent_session_id"]
        for kind in ("place_qa", "trip_companion"):
            with self.subTest(kind=kind):
                trip_id = await self._trip() if kind == "trip_companion" else None
                session_id = await self._seed(kind=kind, trip_id=trip_id)
                self._assert_error(await self._send(session_id), 404)
                self.assertEqual(await self._messages(session_id), [])
        self.assertEqual(self.provider.requests, [])
        self.assertEqual((await self._send(valid_session)).status_code, 201)

    async def test_legacy_message_and_narration_routes_reject_assistant_kind(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        for path, body in (
            (f"{SESSIONS}/{session_id}/messages", {"content": TURN["content"]}),
            (
                "/api/narration",
                {
                    "destination_id": "da-lat",
                    "agent_session_id": session_id,
                    "question": "When was the station built?",
                    "poi_id": "da-lat:poi:002",
                    "intent": "knowledge",
                },
            ),
            (
                "/api/narration/runs",
                {
                    "destination_id": "da-lat",
                    "agent_session_id": session_id,
                    "question": "When was the station built?",
                    "poi_id": "da-lat:poi:002",
                    "intent": "knowledge",
                },
            ),
        ):
            with self.subTest(path=path):
                self._assert_error(await self.client.post(path, json=body), 404)
        self.assertEqual(await self._messages(session_id), [])
        self.assertEqual(self.provider.requests, [])

    async def test_existing_session_routes_rename_archive_restore_and_delete(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        path = f"{SESSIONS}/{session_id}"
        listing = await self.client.get(SESSIONS)
        self.assertEqual(listing.status_code, 200)
        self.assertIn(session_id, {item["agent_session_id"] for item in listing.json()["items"]})
        renamed = await self.client.patch(path, json={"title": "Renamed chat"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(renamed.json()["title"], "Renamed chat")
        archived = await self.client.patch(path, json={"status": "archived"})
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.json()["status"], "archived")
        self._assert_error(await self._send(session_id), 409)
        self.assertEqual(await self._messages(session_id), [])
        self.assertEqual(self.provider.requests, [])
        restored = await self.client.patch(path, json={"status": "active"})
        self.assertEqual(restored.status_code, 200)
        fetched = await self.client.get(path)
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(
            (fetched.json()["status"], fetched.json()["title"]), ("active", "Renamed chat")
        )
        self.assertEqual((await self._send(session_id)).status_code, 201)
        self.assertEqual((await self.client.delete(path)).status_code, 204)
        self._assert_error(await self.client.get(path), 404)

    async def test_idempotency_compares_redacted_content_and_preserves_original_turn(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        first = await self._send(session_id, {**TURN, "content": "Contact first@example.test"})
        replay = await self._send(session_id, {**TURN, "content": "Contact second@example.test"})
        self.assertEqual([first.status_code, replay.status_code], [201, 201])
        self.assertEqual(replay.json(), first.json())
        self._assert_error(
            await self._send(session_id, {**TURN, "content": "Different request"}), 409
        )
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(len(await self._messages(session_id)), 2)

    async def test_each_sensitive_value_is_removed_before_provider_and_persistence(self) -> None:
        session_id = (await self._create())["agent_session_id"]
        longitude = 100 + 654321 / 1_000_000
        latitude = 10 + 123456 / 1_000_000
        cases = (
            ("jwt", "", (make_access_token("synthetic-privacy-test"),)),
            ("bearer", "Bearer ", ("synthetic.token.abc123",)),
            ("api-key", "api_key=", ("synthetic-api-value-123456",)),
            ("email", "", ("private@example.test",)),
            ("vn-phone", "", ("091" + "2345678",)),
            ("coordinates", "", (str(latitude), str(longitude))),
        )
        for index, (label, prefix, values) in enumerate(cases):
            with self.subTest(label=label):
                content = f"Please keep this private: {prefix}{', '.join(values)}"
                response = await self._send(
                    session_id, {"content": content, "client_turn_id": f"privacy-{index}"}
                )
                self.assertEqual(response.status_code, 201)
                user_message = response.json()["user_message"]
                sent = self.provider.requests[-1]["messages"][-1]["content"]
                self.assertIn("Please keep this private:", sent)
                for value in values:
                    self.assertFalse(value in sent, f"Unredacted {label} reached the provider")
                self.assertEqual(user_message["content"], sent)
                persisted = await self._messages(session_id)
                saved = next(
                    row["content"]
                    for row in persisted
                    if str(row["message_id"]) == user_message["message_id"]
                )
                self.assertEqual(saved, sent)

    async def test_each_provider_failure_is_503_without_partial_rows_and_is_retryable(self) -> None:
        for fault in ("timeout", "empty", "provider_error"):
            with self.subTest(fault=fault):
                session_id = (await self._create())["agent_session_id"]
                self.provider.fault = fault
                self.provider.release.clear()
                observed = len(self.provider.requests)
                try:
                    self._assert_error(await asyncio.wait_for(self._send(session_id), 12), 503)
                    self.assertGreater(len(self.provider.requests), observed)
                    self.assertEqual(await self._messages(session_id), [])
                finally:
                    self.provider.fault = None
                    self.provider.release.set()
                self.assertEqual((await self._send(session_id)).status_code, 201)
                self.assertEqual(len(await self._messages(session_id)), 2)

    async def asyncTearDown(self) -> None:
        app.dependency_overrides.pop(get_assistant_chat_service, None)
        await super().asyncTearDown()

    def _install_controlled_capabilities(self) -> None:
        self.destinations = DestinationRegistry()
        sessions = self.test_sessionmaker
        assert sessions is not None

        async def resolve_version(context: AuthenticatedRunContext) -> int:
            if context.trip_id is None:
                return 1
            async with sessions() as database:
                version = await database.scalar(
                    text(
                        "SELECT version FROM trip_states "
                        "WHERE trip_id = :trip_id AND user_id = :user_id"
                    ),
                    {"trip_id": context.trip_id, "user_id": context.user_id},
                )
            return int(version or 1)

        async def create_draft(
            context: AuthenticatedRunContext,
            profile: TripProfile,
            _input: object,
        ) -> ItineraryResponse:
            destination = context.destination_id or "nha-trang"
            trip_id = uuid4()
            itinerary = self._itinerary_response(
                context, trip_id=trip_id, destination=destination, version=1, day_count=2
            )
            state_json = self._trip_state_json(profile, itinerary)
            async with sessions() as database:
                await database.execute(
                    text(
                        "INSERT INTO trip_states "
                        "(trip_id, user_id, destination_id, requested_destination, title, "
                        "start_date, end_date, status, version, state_json, created_at, "
                        "updated_at, expires_at) "
                        "VALUES (:trip_id, :user_id, :destination_id, :requested_destination, "
                        ":title, :start_date, :end_date, 'draft', 1, CAST(:state_json AS JSONB), "
                        "NOW(), NOW(), NOW() + INTERVAL '1 day')"
                    ),
                    {
                        "trip_id": trip_id,
                        "user_id": context.user_id,
                        "destination_id": destination,
                        "requested_destination": "Nha Trang",
                        "title": PLAN_TITLE,
                        "start_date": START,
                        "end_date": START + timedelta(days=1),
                        "state_json": json.dumps(state_json),
                    },
                )
                await database.commit()
            return itinerary

        async def adjust_draft(
            context: AuthenticatedRunContext,
            request: ReplanItineraryRequest,
        ) -> ItineraryResponse:
            if context.trip_id is None:
                raise ToolError("invalid_data", "adjust_itinerary")
            async with sessions() as database:
                row = (
                    (
                        await database.execute(
                            text(
                                "SELECT destination_id, version, state_json FROM trip_states "
                                "WHERE trip_id = :trip_id AND user_id = :user_id"
                            ),
                            {"trip_id": context.trip_id, "user_id": context.user_id},
                        )
                    )
                    .mappings()
                    .first()
                )
                if row is None or row["destination_id"] is None:
                    raise ToolError("invalid_data", "adjust_itinerary")
                destination = str(row["destination_id"])
                version = int(row["version"]) + 1
                state = dict(row["state_json"] or {})
                persisted_days = state.get("itinerary", {}).get("itinerary", {}).get("days", ())
                itinerary = self._itinerary_response(
                    context,
                    trip_id=context.trip_id,
                    destination=destination,
                    version=version,
                    day_count=len(persisted_days) or 2,
                    revised_days=frozenset(request.target_days),
                )
                state["itinerary_confirmation"] = "draft"
                state["itinerary"] = self._state_itinerary(itinerary)
                await database.execute(
                    text(
                        "UPDATE trip_states SET version = :version, "
                        "state_json = CAST(:state_json AS JSONB), updated_at = NOW() "
                        "WHERE trip_id = :trip_id AND user_id = :user_id"
                    ),
                    {
                        "version": version,
                        "state_json": json.dumps(state),
                        "trip_id": context.trip_id,
                        "user_id": context.user_id,
                    },
                )
                await database.commit()
            return itinerary

        async def location_answer(
            context: AuthenticatedRunContext,
            _question: str,
            _poi_id: str | None,
            language: str,
            _mode: str,
        ) -> NarrationResponse:
            destination = context.destination_id
            if destination is None:
                raise ToolError("invalid_data", "query_location_knowledge")
            citation = CitationResponse(
                chunk_id=f"{destination}:chunk:station",
                doc_id=f"{destination}:doc:station",
                section="Lịch sử",
                source_url="https://example.test/reviewed-guide",
                quote="A reviewed public fact about the station.",
            )
            return NarrationResponse(
                run_id=context.run_id,
                destination_id=destination,
                language=language,
                status="completed",
                answer=f"Grounded answer for {destination}.",
                citations=(citation,),
                insufficient_evidence=False,
                retryable=False,
                progress=(),
            )

        async def service_dependency():
            async with sessions() as database:

                def capabilities(
                    runtime: AgentRuntime, _knowledge: RetrieveKnowledgeTool | None
                ) -> ChatbotCapabilities:
                    return build_chatbot_capabilities(
                        runtime,
                        destinations=self.destinations,
                        poi=_PoiHandler(),
                        weather=_WeatherHandler(),
                        travel=_Travel(),
                        session=database,
                        create_itinerary_runner=create_draft,
                        adjust_itinerary_runner=adjust_draft,
                        location_knowledge_runner=location_answer,
                        version_resolver=resolve_version,
                    )

                yield AssistantChatService(
                    database,
                    destinations=self.destinations,
                    capabilities_factory=capabilities,
                )

        app.dependency_overrides[get_assistant_chat_service] = service_dependency

    @staticmethod
    def _state_itinerary(itinerary: ItineraryResponse) -> dict[str, object]:
        return {
            "itinerary": itinerary.itinerary.model_dump(mode="json"),
            "validation": itinerary.validation.model_dump(mode="json"),
            "planner_rounds": itinerary.planner_rounds,
            "weather_status": {},
        }

    @classmethod
    def _trip_state_json(
        cls, profile: TripProfile, itinerary: ItineraryResponse
    ) -> dict[str, object]:
        return {
            "schema_version": "1.0",
            "profile": profile.model_dump(mode="json"),
            "itinerary_confirmation": "draft",
            "itinerary": cls._state_itinerary(itinerary),
        }

    @staticmethod
    def _itinerary_response(
        context: AuthenticatedRunContext,
        *,
        trip_id: UUID,
        destination: str,
        version: int,
        day_count: int,
        revised_days: frozenset[int] = frozenset(),
    ) -> ItineraryResponse:
        poi_id = DA_LAT_POI if destination == "da-lat" else NHA_TRANG_POI
        days = tuple(
            {
                "day_number": day_number,
                "date": START + timedelta(days=day_number - 1),
                "slots": (
                    {
                        "slot_id": f"day-{day_number}-slot-1",
                        "poi_id": poi_id,
                        "poi_name": (
                            f"Revised public fixture {day_number}"
                            if day_number in revised_days
                            else f"Reviewed public fixture {day_number}"
                        ),
                        "destination_id": destination,
                        "start_time": "08:30:00",
                        "end_time": "10:00:00",
                        "slot_role": "activity",
                    },
                ),
            }
            for day_number in range(1, day_count + 1)
        )
        return ItineraryResponse.model_validate(
            {
                "trip_id": trip_id,
                "run_id": context.run_id,
                "destination_id": destination,
                "version": version,
                "status": "draft",
                "validation_status": "valid",
                "planner_rounds": 1,
                "weather_status": {},
                "itinerary": {
                    "trip_id": str(trip_id),
                    "destination_id": destination,
                    "days": days,
                },
                "validation": {
                    "is_valid": True,
                    "status": "valid",
                    "violations": (),
                    "summary": {
                        "total_cost_vnd": 0,
                        "has_incomplete_budget": True,
                        "total_activity_minutes": {},
                        "total_walking_distance_m": {},
                        "unverified_walking_legs": 0,
                    },
                },
                "review_round": 1,
                "review_complete": True,
                "requires_user_attention": False,
            }
        )

    async def test_multi_destination_location_answers_persist_grounded_citations(self) -> None:
        self._install_controlled_capabilities()
        session_id = (await self._create())["agent_session_id"]

        self.provider.tool_calls.append(
            _tool_call(
                "query_location_knowledge",
                {
                    "destination_id": "da-lat",
                    "question": "What does the guide document about the station?",
                    "language": "en",
                },
                "call-location-da-lat",
            )
        )
        first = await self._send(
            session_id,
            {
                "content": "Tell me about Da Lat station.",
                "client_turn_id": "citations-0001",
            },
        )
        self.assertEqual(first.status_code, 201, first.text)
        first_citations = first.json()["assistant_message"]["citations_json"]
        self.assertEqual(
            [citation["doc_id"] for citation in first_citations], ["da-lat:doc:station"]
        )

        self.provider.tool_calls.append(
            _tool_call(
                "query_location_knowledge",
                {
                    "destination_id": "nha-trang",
                    "question": "What does the guide document about the beach?",
                    "language": "en",
                },
                "call-location-nha-trang",
            )
        )
        second = await self._send(
            session_id,
            {
                "content": "Now answer the same kind of question for Nha Trang.",
                "client_turn_id": "citations-0002",
            },
        )
        self.assertEqual(second.status_code, 201, second.text)
        second_citations = second.json()["assistant_message"]["citations_json"]
        self.assertEqual(
            [citation["doc_id"] for citation in second_citations], ["nha-trang:doc:station"]
        )

        for response, destination in ((first, "da-lat"), (second, "nha-trang")):
            trace = await self._rows(
                "SELECT destination_id, node FROM trace_events "
                "WHERE run_id = :run_id AND event_type = 'tool_call'",
                run_id=str(UUID(response.json()["run_id"])),
            )
            self.assertEqual(
                [(row["destination_id"], row["node"]) for row in trace],
                [(destination, "assistant_chat_tools")],
            )

        listing = await self.client.get(f"{SESSIONS}/{session_id}/messages")
        self.assertEqual(listing.status_code, 200)
        persisted = [
            item["citations_json"]
            for item in listing.json()["items"]
            if item["role"] == "assistant"
        ]
        self.assertEqual(
            [[citation["doc_id"] for citation in citations] for citations in persisted],
            [["da-lat:doc:station"], ["nha-trang:doc:station"]],
        )

    async def test_duration_change_is_refused_and_scoped_day_adjustment_persists(
        self,
    ) -> None:
        self._install_controlled_capabilities()
        session_id = (await self._create())["agent_session_id"]

        self.provider.tool_calls.append(
            _tool_call(
                "create_itinerary",
                CREATE_ARGS | {"destination_id": "nha-trang"},
                "call-create-nha-trang",
            )
        )
        first = await self._send(
            session_id,
            {
                "content": "Plan a two-day draft trip to Nha Trang.",
                "client_turn_id": "plans-0001",
            },
        )
        self.assertEqual(first.status_code, 201, first.text)
        created = first.json()["assistant_message"]["created_plans"]
        self.assertEqual(len(created), 1)
        card = created[0]
        self.assertEqual((card["destination_id"], card["status"]), ("nha-trang", "draft"))
        self.assertEqual((card["day_count"], card["stop_count"]), (2, 2))
        trip_id = card["trip_id"]
        rows = await self._rows(
            "SELECT user_id, destination_id, status, version FROM trip_states "
            "WHERE trip_id = :trip_id",
            trip_id=UUID(trip_id),
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            (rows[0]["user_id"], rows[0]["destination_id"], rows[0]["status"], rows[0]["version"]),
            (OWNER, "nha-trang", "draft", 1),
        )

        self.provider.tool_calls.append(
            _tool_call(
                "adjust_itinerary",
                {
                    "trip_id": trip_id,
                    "target_days": [1],
                    "expected_version": 1,
                    "feedback": ["Shorten that draft to one day."],
                },
                "call-shorten-nha-trang",
            )
        )
        second = await self._send(
            session_id,
            {
                "content": "Shorten that draft to one day.",
                "client_turn_id": "plans-0002",
            },
        )
        self.assertEqual(second.status_code, 201, second.text)
        refused = second.json()["assistant_message"]["created_plans"]
        self.assertEqual(refused, [])
        tool_messages = [
            message
            for message in self.provider.requests[-1]["messages"]
            if message["role"] == "tool"
        ]
        self.assertEqual(len(tool_messages), 1)
        tool_result = json.loads(tool_messages[0]["content"])
        self.assertEqual(tool_result["status"], "needs_clarification")
        self.assertEqual(tool_result["issues"], ["duration_change_unsupported"])
        self.assertEqual((tool_result["trip_id"], tool_result["version"]), (trip_id, 1))

        system_prompt = self.provider.requests[2]["messages"][0]["content"]
        self.assertIn(trip_id, system_prompt)
        self.assertIn("nha-trang", system_prompt)

        rows = await self._rows(
            "SELECT version FROM trip_states WHERE trip_id = :trip_id AND user_id = :user_id",
            trip_id=UUID(trip_id),
            user_id=OWNER,
        )
        self.assertEqual(rows[0]["version"], 1)

        self.provider.tool_calls.append(
            _tool_call(
                "adjust_itinerary",
                {
                    "trip_id": trip_id,
                    "target_days": [2],
                    "expected_version": 1,
                    "feedback": ["Adjust only day 2 to use a different reviewed stop."],
                },
                "call-adjust-day-two",
            )
        )
        third = await self._send(
            session_id,
            {
                "content": "Adjust only day 2 to use a different reviewed stop.",
                "client_turn_id": "plans-0003",
            },
        )
        self.assertEqual(third.status_code, 201, third.text)
        adjusted = third.json()["assistant_message"]["created_plans"]
        self.assertEqual(len(adjusted), 1)
        self.assertEqual(adjusted[0]["trip_id"], trip_id)
        self.assertEqual((adjusted[0]["status"], adjusted[0]["day_count"]), ("draft", 2))
        self.assertEqual(adjusted[0]["stop_count"], 2)

        rows = await self._rows(
            "SELECT version, state_json FROM trip_states "
            "WHERE trip_id = :trip_id AND user_id = :user_id",
            trip_id=UUID(trip_id),
            user_id=OWNER,
        )
        self.assertEqual(rows[0]["version"], 2)
        days = rows[0]["state_json"]["itinerary"]["itinerary"]["days"]
        self.assertEqual([day["day_number"] for day in days], [1, 2])
        self.assertEqual(days[0]["slots"][0]["poi_name"], "Reviewed public fixture 1")
        self.assertEqual(days[1]["slots"][0]["poi_name"], "Revised public fixture 2")
        trace = await self._rows(
            "SELECT trip_id, destination_id, node FROM trace_events "
            "WHERE run_id = :run_id AND event_type = 'tool_call'",
            run_id=str(UUID(third.json()["run_id"])),
        )
        self.assertEqual(
            [(str(row["trip_id"]), row["destination_id"], row["node"]) for row in trace],
            [(trip_id, "nha-trang", "assistant_chat_tools")],
        )

        listing = await self.client.get(f"{SESSIONS}/{session_id}/messages")
        self.assertEqual(listing.status_code, 200)
        persisted = [
            item["created_plans"] for item in listing.json()["items"] if item["role"] == "assistant"
        ]
        self.assertEqual(len(persisted), 3)
        self.assertEqual(
            [[plan["trip_id"] for plan in plans] for plans in persisted],
            [[trip_id], [], [trip_id]],
        )
        self.assertEqual([plans[0]["day_count"] for plans in (persisted[0], persisted[2])], [2, 2])

    async def test_staged_create_preview_and_commit_persist_traces_without_runner_override(
        self,
    ) -> None:
        from src.agentic.workflows.planning.graph import build_planner_agent

        destinations = DestinationRegistry()
        profile = TripProfile(
            destination_id="da-lat",
            start_date=START,
            end_date=START + timedelta(days=1),
            travelers=Travelers(adults=2, children=[]),
            budget_vnd=BudgetVnd(total=5_000_000),
            lodging=LodgingPreference(mode="none"),
            route="plan",
        )
        draft_plan = _draft(_valid_day(), _valid_day())
        planning_module = "src.modules.trip.trip_planning_service"

        def fake_planner(runtime: AgentRuntime, **_kwargs: object):
            planner_runtime = replace(runtime, model=_Model([draft_plan]))  # type: ignore[arg-type]
            tools = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                _Weather(),
                travel=_Travel(),  # type: ignore[arg-type]
            )
            return build_planner_agent(planner_runtime, tools, SkillRegistry(), destinations)

        fake_review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )

        assert self.test_sessionmaker is not None
        with (
            patch(f"{planning_module}.create_planner_agent", side_effect=fake_planner),
            patch(f"{planning_module}.create_planning_review_agent", return_value=fake_review),
        ):
            async with self.test_sessionmaker() as database:
                service = TripPlanningService(database)
                preview = await service.preview_draft_plan_for_chat(
                    OWNER,
                    profile,
                    title="Staged Da Lat trip",
                    feedback=[],
                    must_exclude_poi_ids=(),
                )

            self.assertTrue(preview.is_new)
            self.assertEqual(preview.response.status, "draft")
            self.assertEqual(preview.response.validation_status, "valid")
            self.assertEqual(await self._rows("SELECT trip_id FROM trip_states"), [])

            preview_traces = await self._rows(
                "SELECT user_id, trip_id, destination_id, node, event_type, payload "
                "FROM trace_events WHERE run_id = :run_id",
                run_id=str(preview.response.run_id),
            )
            self.assertGreater(len(preview_traces), 0)
            self.assertTrue(
                all(
                    row["user_id"] == OWNER
                    and row["trip_id"] is None
                    and row["destination_id"] == "da-lat"
                    for row in preview_traces
                )
            )
            self.assertTrue(
                any(
                    row["node"] == "persist_itinerary"
                    and row["payload"].get("decision") == "preview_not_persisted"
                    for row in preview_traces
                )
            )

            async with self.test_sessionmaker() as database:
                committed = await TripPlanningService(database).commit_staged_create(
                    OWNER, preview, commit=True
                )

        self.assertEqual(committed.trip_id, preview.trip_id)
        self.assertEqual(committed.version, 1)
        trips = await self._rows(
            "SELECT trip_id, user_id, destination_id, status, version FROM trip_states "
            "WHERE trip_id = :trip_id",
            trip_id=committed.trip_id,
        )
        self.assertEqual(len(trips), 1)
        self.assertEqual(
            (
                trips[0]["user_id"],
                trips[0]["destination_id"],
                trips[0]["status"],
                trips[0]["version"],
            ),
            (OWNER, "da-lat", "draft", 1),
        )
        committed_traces = await self._rows(
            "SELECT user_id, trip_id, destination_id, node, event_type, payload "
            "FROM trace_events WHERE trip_id = :trip_id",
            trip_id=committed.trip_id,
        )
        self.assertEqual(len(committed_traces), 1)
        self.assertEqual(
            (
                committed_traces[0]["user_id"],
                committed_traces[0]["trip_id"],
                committed_traces[0]["destination_id"],
                committed_traces[0]["node"],
                committed_traces[0]["event_type"],
            ),
            (OWNER, committed.trip_id, "da-lat", "persist_itinerary", "workflow_step"),
        )
        self.assertEqual(committed_traces[0]["payload"].get("operation"), "commit_staged_create")

    async def test_reload_hydration_persists_approvals_selections_and_created_plans_in_postgres(
        self,
    ) -> None:
        from src.agentic.workflows.planning.graph import build_planner_agent
        from src.modules.trip.trip_service import TripService

        destinations = DestinationRegistry()
        draft_plan = _draft(_valid_day(), _valid_day())
        planning_module = "src.modules.trip.trip_planning_service"

        def fake_planner(runtime: AgentRuntime, **_kwargs: object):
            planner_runtime = replace(runtime, model=_Model([draft_plan]))  # type: ignore[arg-type]
            tools = AgentToolRegistry(
                destinations,
                PoiSearchTool(destinations),
                _Weather(),
                travel=_Travel(),  # type: ignore[arg-type]
            )
            return build_planner_agent(planner_runtime, tools, SkillRegistry(), destinations)

        fake_review = SimpleNamespace(
            coordinate=AsyncMock(
                return_value=SimpleNamespace(
                    review_results=(),
                    review_rounds_completed=1,
                    requires_user_attention=False,
                    unresolved_high_findings=False,
                )
            )
        )

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as database:
            trips = TripService(database)
            trip_one = await trips.create_trip(
                OWNER,
                destination_id="da-lat",
                title="Da Lat Alpha",
                start_date=START,
                end_date=START + timedelta(days=1),
                status="draft",
                state_json={"schema_version": "1.0"},
            )
            trip_two = await trips.create_trip(
                OWNER,
                destination_id="da-lat",
                title="Da Lat Beta",
                start_date=START,
                end_date=START + timedelta(days=1),
                status="draft",
                state_json={"schema_version": "1.0"},
            )

        session_id = (await self._create())["agent_session_id"]

        with (
            patch(f"{planning_module}.create_planner_agent", side_effect=fake_planner),
            patch(f"{planning_module}.create_planning_review_agent", return_value=fake_review),
        ):
            # Turn 1: stage first create_itinerary + sensitive memory_save
            self.provider.tool_calls.append(
                _tool_call(
                    "create_itinerary",
                    CREATE_ARGS | {"destination_id": "da-lat"},
                    "call-stage-create-1",
                )
            )
            turn_1 = await self._send(
                session_id,
                {
                    "content": "Tôi bị dị ứng hải sản nặng. Lập lịch trình Đà Lạt giúp tôi.",
                    "client_turn_id": "reload-0001",
                },
            )
            self.assertEqual(turn_1.status_code, 201, turn_1.text)
            approvals_1 = turn_1.json()["assistant_message"]["approval_requests"]
            create_1_id = next(
                item["approval_id"]
                for item in approvals_1
                if item["action_type"] == "create_itinerary"
            )
            memory_id = next(
                item["approval_id"] for item in approvals_1 if item["action_type"] == "memory_save"
            )

            # Turn 2: stage second create_itinerary -> supersedes first create_itinerary
            self.provider.tool_calls.append(
                _tool_call(
                    "create_itinerary",
                    CREATE_ARGS | {"destination_id": "da-lat", "title": "Da Lat Plan 2"},
                    "call-stage-create-2",
                )
            )
            turn_2 = await self._send(
                session_id,
                {
                    "content": "Tạo lại phương án lịch trình Đà Lạt mới.",
                    "client_turn_id": "reload-0002",
                },
            )
            self.assertEqual(turn_2.status_code, 201, turn_2.text)
            approvals_2 = turn_2.json()["assistant_message"]["approval_requests"]
            create_2_id = next(
                item["approval_id"]
                for item in approvals_2
                if item["action_type"] == "create_itinerary"
            )

        # Confirm second itinerary + cancel memory proposal
        confirm_res = await self.client.post(
            f"{CREATE}/{session_id}/approvals/{create_2_id}/confirm",
            json={"idempotency_key": "reload-confirm-0001"},
        )
        self.assertEqual(confirm_res.status_code, 200, confirm_res.text)
        committed_trip_id = confirm_res.json()["created_plans"][0]["trip_id"]

        cancel_res = await self.client.post(
            f"{CREATE}/{session_id}/approvals/{memory_id}/cancel",
        )
        self.assertEqual(cancel_res.status_code, 200, cancel_res.text)

        # Turn 3: list_user_trips emits multi-trip selection, then select trip_two
        self.provider.tool_calls.append(
            _tool_call("list_user_trips", {"destination_id": "da-lat"}, "call-list-trips")
        )
        turn_3 = await self._send(
            session_id,
            {
                "content": "Cho tôi xem các chuyến đi Đà Lạt.",
                "client_turn_id": "reload-0003",
            },
        )
        self.assertEqual(turn_3.status_code, 201, turn_3.text)
        selection = turn_3.json()["assistant_message"]["trip_selection"]
        self.assertIsNotNone(selection)
        selection_id = selection["selection_id"]

        select_res = await self.client.post(
            f"{CREATE}/{session_id}/trip-selections/{selection_id}/select",
            json={"trip_id": str(trip_two.trip_id)},
        )
        self.assertEqual(select_res.status_code, 200, select_res.text)
        self.assertNotEqual(str(trip_one.trip_id), str(trip_two.trip_id))

        # Reload messages via GET /api/agent-sessions/{agent_session_id}/messages
        reloaded = await self.client.get(f"{SESSIONS}/{session_id}/messages")
        self.assertEqual(reloaded.status_code, 200, reloaded.text)
        assistant_msgs = [item for item in reloaded.json()["items"] if item["role"] == "assistant"]
        self.assertEqual(len(assistant_msgs), 3)

        msg1_approvals = {
            item["approval_id"]: item for item in assistant_msgs[0]["approval_requests"]
        }
        self.assertEqual(msg1_approvals[create_1_id]["status"], "superseded")
        self.assertEqual(msg1_approvals[memory_id]["status"], "cancelled")
        self.assertNotIn(
            "dị ứng hải sản",
            json.dumps(assistant_msgs[0], ensure_ascii=False).lower(),
        )

        msg2_approvals = {
            item["approval_id"]: item for item in assistant_msgs[1]["approval_requests"]
        }
        self.assertEqual(msg2_approvals[create_2_id]["status"], "approved")
        self.assertEqual(
            [plan["trip_id"] for plan in assistant_msgs[1]["created_plans"]],
            [committed_trip_id],
        )

        msg3_selection = assistant_msgs[2]["trip_selection"]
        self.assertIsNotNone(msg3_selection)
        self.assertEqual(msg3_selection["status"], "selected")
        self.assertEqual(msg3_selection["selected_trip_id"], str(trip_two.trip_id))
