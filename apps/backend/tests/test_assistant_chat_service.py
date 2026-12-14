import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig
from src.agentic.tools.shared.contract import ToolError
from src.models.agent_sessions import AgentSessionModel
from src.modules.assistant_chat.assistant_chat_dto import SendAssistantChatMessageRequest
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService

MODULE = "src.modules.assistant_chat.assistant_chat_service"


class AssistantChatServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_rolls_back_read_transaction_before_awaiting_provider(self) -> None:
        db = AsyncMock(spec=AsyncSession)
        db.scalar.return_value = AgentSessionModel(status="active")
        db.execute.return_value = MagicMock()
        db.execute.return_value.all.return_value = []
        config = AgentModelConfig(
            "openai", "test-model", "synthetic-test-only", 1000, 0, 0, 100, 2048
        )

        async def unavailable(messages: list[object]) -> str:
            self.assertTrue(messages)
            db.rollback.assert_awaited_once()
            db.begin.assert_not_called()
            raise ToolError("unavailable", "model")

        with (
            patch(f"{MODULE}.agent_model_config", return_value=config),
            patch(f"{MODULE}.create_agent_runtime"),
            patch(f"{MODULE}.AssistantChatGraph") as graph,
            self.assertRaises(HTTPException) as error,
        ):
            graph.return_value.run = AsyncMock(side_effect=unavailable)
            await AssistantChatService(db).send_message(
                uuid4(), SendAssistantChatMessageRequest(content="Hi"), "test-owner"
            )

        self.assertEqual(error.exception.status_code, 503)
        db.add_all.assert_not_called()
