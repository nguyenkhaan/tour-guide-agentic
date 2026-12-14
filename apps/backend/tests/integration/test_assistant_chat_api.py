import asyncio
import json
import os
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from src.agentic.model import config as model_config
from src.app import app
from tests.assistant_chat_provider import AssistantChatProvider
from tests.auth_helpers import make_access_token, use_synthetic_auth
from tests.integration.base import IsolatedSupabaseIntegrationTestCase

OWNER = "assistant-owner"
OTHER = "assistant-other"
CREATE = "/api/assistant-chat/sessions"
SESSIONS = "/api/agent-sessions"
TURN = {"content": "Help me think through my travel preferences.", "client_turn_id": "turn-0001"}
CONTEXT_WINDOW = 2048
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-provider-test-material"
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
    }
)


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
                "SELECT user_id, trip_id, destination_id, node, event_type, payload "
                "FROM trace_events WHERE run_id = :run_id",
                run_id=run_id,
            )
            calls = [row for row in trace if row["event_type"] == "model_call"]
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["node"], "assistant_chat_respond")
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
            "SELECT user_id, trip_id, destination_id, node, event_type "
            "FROM trace_events WHERE run_id = :run_id AND event_type = 'tool_call'",
            run_id=UUID(response.json()["run_id"]),
        )
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace[0]["node"], "assistant_chat_tools")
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
