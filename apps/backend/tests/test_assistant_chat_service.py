import json
import unittest
from inspect import signature
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi import HTTPException
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.messages.utils import count_tokens_approximately
from sqlalchemy.ext.asyncio import AsyncSession

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import ESTIMATED_CHARS_PER_TOKEN
from src.agentic.skills.registry import SkillRegistry
from src.agentic.tools.shared.contract import ToolError
from src.agentic.workflows.assistant_chat.contract import build_assistant_chat_system_prompt
from src.models.agent_sessions import AgentSessionModel
from src.modules.assistant_chat.assistant_chat_dto import SendAssistantChatMessageRequest
from src.modules.assistant_chat.assistant_chat_service import AssistantChatService, _prompt
from src.services.destination_registry import DestinationRegistry

MODULE = "src.modules.assistant_chat.assistant_chat_service"


class AssistantChatPromptTests(unittest.TestCase):
    def test_full_skill_prompt_keeps_recent_history_in_small_context_window(self) -> None:
        config = AgentModelConfig(
            "openai",
            "test-model",
            "synthetic-test-only",
            1000,
            0,
            0,
            1024,
            context_window_tokens=2048,
        )
        prompt = build_assistant_chat_system_prompt(
            SkillRegistry().render_prompt_catalog(), DestinationRegistry()
        )
        history = [HumanMessage(content="Tôi thích bảo tàng."), AIMessage(content="Đã hiểu.")]
        with patch(f"{MODULE}.agent_model_config", return_value=config):
            messages = _prompt(history, "Cần mang gì?", system_prompt=prompt)
        self.assertEqual(messages[1:-1], history)
        self.assertLessEqual(
            count_tokens_approximately(messages, chars_per_token=ESTIMATED_CHARS_PER_TOKEN), 900
        )

    def test_uses_default_budget_without_context_window(self) -> None:
        config = AgentModelConfig(
            "openai",
            "test-model",
            "synthetic-test-only",
            1000,
            0,
            0,
            100,
            context_window_tokens=None,
        )
        history: list[BaseMessage] = [HumanMessage(content="What can we talk about?")]

        with patch(f"{MODULE}.agent_model_config", return_value=config):
            messages = _prompt(history, "Tell me more")

        system, *conversation = messages
        self.assertIsInstance(system, SystemMessage)
        self.assertEqual(
            system.content,
            "You are a friendly, helpful travel assistant. "
            "Have natural, clear conversations with the user and reply in the same language they use.",
        )
        self.assertEqual(conversation, [*history, HumanMessage(content="Tell me more")])

    def test_evicts_oldest_turn_with_explicit_context_window(self) -> None:
        config = AgentModelConfig(
            "openai",
            "test-model",
            "synthetic-test-only",
            1000,
            0,
            0,
            100,
            context_window_tokens=1024,
        )
        recent = [HumanMessage(content="Recent question"), AIMessage(content="Recent reply")]
        history: list[BaseMessage] = [
            HumanMessage(content="Old question " * 100),
            AIMessage(content="Old reply " * 150),
            *recent,
        ]

        with patch(f"{MODULE}.agent_model_config", return_value=config):
            messages = _prompt(history, "Follow-up")

        self.assertEqual(messages[1:], [*recent, HumanMessage(content="Follow-up")])


class AssistantChatServiceTests(unittest.IsolatedAsyncioTestCase):
    def test_constructor_exposes_destination_registry_and_capability_factory_seams(self) -> None:
        parameters = signature(AssistantChatService).parameters
        self.assertIn("destinations", parameters)
        self.assertIn("capabilities_factory", parameters)

    async def test_history_injects_compact_non_private_draft_context(self) -> None:
        trip_id = uuid4()
        db = AsyncMock(spec=AsyncSession)
        rows = MagicMock()
        rows.all.return_value = [
            (
                "assistant",
                "Your draft is ready.",
                {
                    "created_plans": [
                        {"trip_id": str(trip_id), "destination_id": "da-lat", "version": 2}
                    ],
                    "private_note": "traveler@example.com",
                },
            ),
            ("user", "Create a Da Lat itinerary.", {}),
        ]
        db.execute.return_value = rows

        history = await AssistantChatService(db)._history(uuid4(), "test-owner")

        self.assertTrue(any(message.content == "Create a Da Lat itinerary." for message in history))
        system = [message for message in history if isinstance(message, SystemMessage)]
        self.assertTrue(system)
        content = str(system[-1].content)
        payload = json.loads(content[content.index("{") :])
        self.assertEqual(
            payload["draft_itineraries"],
            [{"trip_id": str(trip_id), "destination_id": "da-lat", "version": 2}],
        )
        self.assertNotIn("traveler@example.com", content)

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
