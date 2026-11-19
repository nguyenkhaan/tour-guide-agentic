import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError

from src.agentic.workflows.trip_assistant.contract import (
    TripAssistantCitation,
    TripAssistantOutput,
)
from src.modules.conversation.agent_session_dto import AgentSessionResponse
from src.modules.conversation.conversation_dto import (
    CreateTripAssistantSessionRequest,
    TripAssistantMessageRequest,
    TripAssistantMessageResponse,
)
from src.modules.conversation.conversation_service import ConversationService


class TripAssistantDtoTests(unittest.TestCase):
    def test_trip_session_request_does_not_accept_client_owned_context(self) -> None:
        request = CreateTripAssistantSessionRequest(title="Lịch trình Đà Lạt")
        self.assertEqual(request.title, "Lịch trình Đà Lạt")
        with self.assertRaises(ValidationError):
            CreateTripAssistantSessionRequest.model_validate(
                {"title": "Trip", "destination_id": "nha-trang", "user_id": "other"}
            )

    def test_trip_assistant_response_allows_unavailable_without_fake_answer(self) -> None:
        now = datetime.now(UTC)
        session = AgentSessionResponse(
            agent_session_id=uuid4(),
            trip_id=uuid4(),
            destination_id="da-lat",
            created_at=now,
            updated_at=now,
        )
        response = TripAssistantMessageResponse(
            user_message={
                "message_id": uuid4(),
                "agent_session_id": session.agent_session_id,
                "role": "user",
                "content": "Mưa thì nên đi đâu?",
                "created_at": now,
            },
            assistant_message=None,
            status="provider_unavailable",
            citations=[],
            retryable=True,
            progress=["retrieving"],
        )
        self.assertIsNone(response.assistant_message)
        self.assertTrue(response.retryable)

    def test_legacy_destination_session_remains_compatible(self) -> None:
        now = datetime.now(UTC)
        response = AgentSessionResponse(
            agent_session_id=uuid4(),
            destination_id="da-lat",
            created_at=now,
            updated_at=now,
        )
        self.assertIsNone(response.trip_id)

    def test_trip_session_migration_is_nullable_and_down_is_non_destructive(self) -> None:
        migration_dir = Path(__file__).resolve().parents[1] / "migrations"
        up_sql = (migration_dir / "0009_trip_scoped_agent_sessions.sql").read_text()
        down_sql = (migration_dir / "0009_trip_scoped_agent_sessions.down.sql").read_text()
        self.assertIn("ADD COLUMN trip_id UUID NULL", up_sql)
        self.assertIn("fk_agent_sessions_trip_owner", up_sql)
        self.assertIn("idx_agent_sessions_user_trip_updated", up_sql)
        self.assertIn("DROP COLUMN IF EXISTS trip_id", down_sql)
        self.assertNotIn("DROP TABLE", down_sql.upper())


class TripAssistantOwnershipTests(unittest.IsolatedAsyncioTestCase):
    async def test_trip_session_rejects_foreign_owner(self) -> None:
        service = ConversationService(SimpleNamespace())

        async def reject(*args, **kwargs):
            raise HTTPException(status_code=404, detail="Trip not found")

        service._get_owned_trip = reject  # type: ignore[method-assign]
        with self.assertRaises(HTTPException) as raised:
            await service.create_trip_session(
                uuid4(), "user-a", CreateTripAssistantSessionRequest()
            )
        self.assertEqual(raised.exception.status_code, 404)

    async def test_trip_session_rejects_destination_mismatch(self) -> None:
        trip_id = uuid4()
        service = ConversationService(SimpleNamespace())
        service._get_owned_trip = _async_return(  # type: ignore[method-assign]
            SimpleNamespace(trip_id=trip_id, destination_id="da-lat")
        )
        with self.assertRaises(HTTPException) as raised:
            await service.create_trip_session(
                trip_id,
                "user-a",
                CreateTripAssistantSessionRequest(destination_id="nha-trang"),
            )
        self.assertEqual(raised.exception.status_code, 409)

    async def test_success_persists_user_and_assistant_messages(self) -> None:
        trip_id = uuid4()
        session_id = uuid4()
        db = _TripAssistantDb()
        service = ConversationService(db)
        service._get_owned_trip = _async_return(  # type: ignore[method-assign]
            SimpleNamespace(trip_id=trip_id, destination_id="da-lat")
        )
        session = SimpleNamespace(status="active", updated_at=datetime.now(UTC))
        service._get_owned_trip_session = _async_return(session)  # type: ignore[method-assign]
        service._get_trip_alerts = _async_return(())  # type: ignore[method-assign]
        assistant = _FakeAssistant(
            TripAssistantOutput(
                run_id=uuid4(),
                answer="Bạn có thể xem lịch trình ngày 1.",
                status="completed",
                citations=(
                    TripAssistantCitation(
                        citation_id="trip_context",
                        source_type="trip_context",
                        section="saved_trip_context",
                        quote="itinerary",
                    ),
                ),
            )
        )

        result = await service.send_trip_message(
            trip_id,
            session_id,
            TripAssistantMessageRequest(content="Xem lịch trình giúp tôi"),
            "user-a",
            assistant,
        )

        self.assertEqual(result.status, "completed")
        self.assertIsNotNone(result.assistant_message)
        self.assertEqual([row.role for row in db.added], ["user", "assistant"])
        self.assertEqual(db.commit_calls, 1)

    async def test_provider_unavailable_returns_retryable_without_fake_answer(self) -> None:
        trip_id = uuid4()
        session_id = uuid4()
        db = _TripAssistantDb()
        service = ConversationService(db)
        service._get_owned_trip = _async_return(  # type: ignore[method-assign]
            SimpleNamespace(trip_id=trip_id, destination_id="nha-trang")
        )
        service._get_owned_trip_session = _async_return(  # type: ignore[method-assign]
            SimpleNamespace(status="active", updated_at=datetime.now(UTC))
        )
        service._get_trip_alerts = _async_return(())  # type: ignore[method-assign]
        assistant = _FakeAssistant(
            TripAssistantOutput(
                run_id=uuid4(),
                answer=None,
                status="provider_unavailable",
                retryable=True,
            )
        )

        result = await service.send_trip_message(
            trip_id,
            session_id,
            TripAssistantMessageRequest(content="Gợi ý quán ăn"),
            "user-a",
            assistant,
        )

        self.assertEqual(result.status, "provider_unavailable")
        self.assertIsNone(result.assistant_message)
        self.assertTrue(result.retryable)
        self.assertEqual(db.added, [])
        self.assertEqual(db.commit_calls, 0)


class _FakeAssistant:
    def __init__(self, result: TripAssistantOutput) -> None:
        self.result = result

    async def run(self, question: str, *, language: str) -> TripAssistantOutput:
        return self.result


class _TripAssistantDb:
    def __init__(self) -> None:
        self.added = []
        self.commit_calls = 0

    def add(self, row) -> None:
        self.added.append(row)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        self.commit_calls += 1

    async def rollback(self) -> None:
        return None


def _async_return(value):
    async def callback(*args, **kwargs):
        return value

    return callback


if __name__ == "__main__":
    unittest.main()
