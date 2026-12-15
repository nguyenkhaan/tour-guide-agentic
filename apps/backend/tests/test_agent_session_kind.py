"""D-27: agent_sessions.kind separates place Q&A from the trip companion."""

import unittest
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException

from src.models.agent_sessions import AgentSessionModel
from src.modules.conversation.conversation_service import ConversationService
from src.modules.narration.narration_service import NarrationService
from tests.test_conversation_api import _InMemoryConversationAsyncSession

USER = "user-kind"
TRIP_ID = UUID("00000000-0000-4000-8000-0000000000a1")


def _session(kind: str, *, trip_id: UUID | None = TRIP_ID) -> AgentSessionModel:
    now = datetime.now(UTC)
    return AgentSessionModel(
        agent_session_id=uuid4(),
        user_id=USER,
        destination_id=None if kind == "assistant_chat" else "da-lat",
        trip_id=trip_id,
        kind=kind,
        title="t",
        summary='{"version":1}' if kind == "trip_companion" else None,
        status="active",
        created_at=now,
        updated_at=now,
        archived_at=None,
    )


class AgentSessionKindTests(unittest.IsolatedAsyncioTestCase):
    def _db(self, *rows: AgentSessionModel) -> _InMemoryConversationAsyncSession:
        db = _InMemoryConversationAsyncSession()
        for row in rows:
            db.committed_sessions[row.agent_session_id] = row
        return db

    def test_session_response_includes_kind_and_hides_companion_summary(self) -> None:
        companion = ConversationService._to_session_response(_session("trip_companion"))
        place = ConversationService._to_session_response(_session("place_qa"))

        self.assertEqual(companion.kind, "trip_companion")
        self.assertIsNone(companion.summary)
        self.assertEqual(place.kind, "place_qa")

    async def test_trip_assistant_session_lookup_ignores_companion(self) -> None:
        row = _session("trip_companion")
        service = ConversationService(self._db(row))  # type: ignore[arg-type]

        with self.assertRaises(HTTPException) as caught:
            await service._get_owned_trip_session(TRIP_ID, row.agent_session_id, USER, "da-lat")

        self.assertEqual(caught.exception.status_code, 404)

    async def test_generic_message_write_rejects_companion_session(self) -> None:
        row = _session("trip_companion")
        service = ConversationService(self._db(row))  # type: ignore[arg-type]

        with self.assertRaises(HTTPException) as caught:
            await service._get_owned_session(row.agent_session_id, USER, kind="place_qa")

        self.assertEqual(caught.exception.status_code, 404)

    async def test_narration_session_ignores_companion(self) -> None:
        row = _session("trip_companion")
        service = NarrationService(self._db(row))  # type: ignore[arg-type]

        with self.assertRaises(HTTPException) as caught:
            await service._session(row.agent_session_id, USER, "da-lat")

        self.assertEqual(caught.exception.status_code, 404)

    async def test_list_sessions_returns_all_kinds(self) -> None:
        companion = _session("trip_companion")
        place = _session("place_qa", trip_id=None)
        assistant = _session("assistant_chat", trip_id=None)
        service = ConversationService(self._db(companion, place, assistant))

        page = await service.list_sessions(USER)

        self.assertEqual(
            {item.kind for item in page.items},
            {"trip_companion", "place_qa", "assistant_chat"},
        )


if __name__ == "__main__":
    unittest.main()
