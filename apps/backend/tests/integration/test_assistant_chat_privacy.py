import json
import os
from unittest.mock import patch
from uuid import UUID

import httpx
from sqlalchemy import text

from src.agentic.model import config as model_config
from src.app import app
from tests.assistant_chat_provider import AssistantChatProvider
from tests.auth_helpers import use_synthetic_auth
from tests.integration.base import IsolatedSupabaseIntegrationTestCase

OWNER = "assistant-privacy-owner"
CREATE = "/api/assistant-chat/sessions"
COORDINATE_CASES = (
    ("lat 10.123456 lon 100.654321", ("10.123456", "100.654321")),
    ("lat 10.123456, long 100.654321", ("10.123456", "100.654321")),
    ("latitude: 10.223456, longitude: 100.754321", ("10.223456", "100.754321")),
    ("latitude: 10.323456", ("10.323456",)),
    ("long 100.654321", ("100.654321",)),
    ("long=100.654321", ("100.654321",)),
    ("lng=100.854321", ("100.854321",)),
    ("geo:10.423456,100.954321", ("10.423456", "100.954321")),
)
LONG_PROSE_CASES = (
    "I have a long 10 day trip.",
    "It was a long 12 hour flight.",
    "long 10.5 hike",
)
ORDINARY_PROSE = "We drove 12.5 km using v1.2, paid 250000 VND on 2026-12-14 at 10:30."
SYNTHETIC_MODEL_CREDENTIAL = "synthetic-provider-test-material"


class AssistantChatPrivacyTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        use_synthetic_auth(self)
        await self.create_test_users(OWNER)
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
                AGENT_CONTEXT_WINDOW_TOKENS=2048,
            )
        )
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers={"Authorization": f"Bearer {self.create_test_jwt(OWNER)}"},
            )
        )

    async def test_labeled_coordinates_never_reach_provider_or_database(self) -> None:
        created = await self.client.post(CREATE, json={})
        self.assertEqual(created.status_code, 201)
        session_id = created.json()["agent_session_id"]

        for index, (content, _coordinates) in enumerate(COORDINATE_CASES, start=1):
            with self.subTest(content=content):
                response = await self.client.post(
                    f"{CREATE}/{session_id}/messages",
                    json={"content": content, "client_turn_id": f"privacy-{index:04d}"},
                )
                self.assertEqual(response.status_code, 201, response.text)

        prose_cases = (*LONG_PROSE_CASES, ORDINARY_PROSE)
        for index, content in enumerate(prose_cases, start=len(COORDINATE_CASES) + 1):
            prose = await self.client.post(
                f"{CREATE}/{session_id}/messages",
                json={"content": content, "client_turn_id": f"privacy-{index:04d}"},
            )
            self.assertEqual(prose.status_code, 201, prose.text)
            self.assertEqual(prose.json()["user_message"]["content"], content)

        coordinates = [value for _content, values in COORDINATE_CASES for value in values]
        provider_requests = json.dumps(self.provider.requests, ensure_ascii=False)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as database:
            persisted = (
                (
                    await database.execute(
                        text(
                            "SELECT role, content FROM messages "
                            "WHERE agent_session_id = :session_id ORDER BY created_at, message_id"
                        ),
                        {"session_id": UUID(session_id)},
                    )
                )
                .mappings()
                .all()
            )
        persisted_messages = json.dumps([dict(row) for row in persisted], ensure_ascii=False)

        for coordinate in coordinates:
            self.assertNotIn(coordinate, provider_requests)
            self.assertNotIn(coordinate, persisted_messages)
        for content in prose_cases:
            self.assertIn(content, provider_requests)
            self.assertIn(content, persisted_messages)
        self.assertIn("[REDACTED]", provider_requests)
        self.assertIn("[REDACTED]", persisted_messages)
