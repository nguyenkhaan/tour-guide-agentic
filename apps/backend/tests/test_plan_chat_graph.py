import json
import unittest
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.model.contract import StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import PlanChatOutcome, PlanPatch, PlanTurn
from src.agentic.workflows.plan_chat.graph import run_plan_intake
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference

NOW = datetime(2099, 12, 1, tzinfo=UTC)
FULL = PlanPatch(
    requested_destination="Đà Lạt",
    start_date=date(2099, 12, 20),
    end_date=date(2099, 12, 21),
    travelers=ExtractedTravelers(adults=2),
    budget_vnd=BudgetVnd(total=5_000_000),
    lodging=LodgingPreference(mode="auto"),
    interests=["cafe"],
)


class ScriptedModel:
    def __init__(self, turns: list[PlanTurn]) -> None:
        self.turns = turns
        self.messages: list[list[BaseMessage]] = []

    def structured(self, schema: type[BaseModel]) -> StructuredRunnable:
        return RunnableLambda(self.respond)

    def respond(self, messages: list[BaseMessage]) -> PlanTurn:
        self.messages.append(messages)
        return self.turns.pop(0)


async def discard_trace(event: TraceEvent) -> None:
    return None


class PlanIntakeGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.registry = DestinationRegistry()

    async def run_turns(
        self,
        turns: list[PlanTurn],
        defaults: UserPreferenceSnapshot | None = None,
    ) -> list[PlanChatOutcome]:
        context = AuthenticatedRunContext(user_id="synthetic-owner", trip_id=None)
        self.model = ScriptedModel(list(turns))
        runtime = AgentRuntime(
            context, self.model, TraceRecorder(context, discard_trace), "fake", "fixed"
        )
        read = AsyncMock(return_value=defaults or UserPreferenceSnapshot())
        outcomes: list[PlanChatOutcome] = []
        state = None
        recent: list[tuple[str, str]] = []
        for index in range(len(turns)):
            outcome = await run_plan_intake(
                runtime,
                self.registry,
                f"message {index}",
                state,
                tuple(recent),  # type: ignore[arg-type]
                "vi",
                read,
                NOW,
            )
            outcomes.append(outcome)
            if outcome.state is not None:
                state = outcome.state
            if outcome.question:
                recent.append(("assistant", outcome.question))
        return outcomes

    async def test_two_people_then_destination_asks_dates(self) -> None:
        first, second = await self.run_turns(
            [
                PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2))),
                PlanTurn(kind="knowledge", patch=PlanPatch(requested_destination="Đà Lạt")),
            ]
        )
        assert first.state is not None and second.state is not None
        self.assertEqual(first.kind, "plan")
        self.assertEqual(first.state.awaiting_field, "destination")
        self.assertEqual((first.question or "").count("?"), 1)
        self.assertEqual(second.kind, "answer")
        self.assertEqual(second.state.awaiting_field, "dates")
        self.assertEqual(second.state.draft.destination_id, "da-lat")
        assert second.state.draft.travelers is not None
        self.assertEqual(second.state.draft.travelers.adults, 2)

    async def test_full_message_yields_spec(self) -> None:
        (outcome,) = await self.run_turns([PlanTurn(kind="plan", patch=FULL)])
        assert outcome.spec is not None and outcome.state is not None
        self.assertIsNone(outcome.question)
        self.assertIsNone(outcome.state.awaiting_field)
        self.assertEqual(outcome.spec.plan_index, 1)
        self.assertEqual(outcome.spec.adults, 2)
        self.assertEqual(outcome.spec.destination_id, "da-lat")
        self.assertIsNone(outcome.spec.variation_focus)

    async def test_profile_defaults_fill_and_are_marked(self) -> None:
        defaults = UserPreferenceSnapshot(
            default_budget_vnd=4_000_000,
            profile_preferences={"travelers": {"adults": 3}, "pace": "relaxed"},
        )
        patch = PlanPatch(
            requested_destination="Đà Lạt",
            start_date=date(2099, 12, 20),
            end_date=date(2099, 12, 20),
        )
        (outcome,) = await self.run_turns([PlanTurn(kind="plan", patch=patch)], defaults)
        assert outcome.spec is not None
        self.assertEqual(outcome.spec.adults, 3)
        self.assertEqual(outcome.spec.budget_total_vnd, 4_000_000)
        self.assertIn("travelers", outcome.spec.defaulted_fields)
        self.assertIn("budget_total_vnd", outcome.spec.defaulted_fields)

    async def test_unsupported_destination_asks_destination_again(self) -> None:
        (outcome,) = await self.run_turns(
            [PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Sa Pa"))]
        )
        assert outcome.state is not None and outcome.question is not None
        self.assertTrue(outcome.unsupported)
        self.assertEqual(outcome.state.awaiting_field, "destination")
        self.assertIsNone(outcome.state.draft.requested_destination)
        self.assertIn("Đà Lạt", outcome.question)

    async def test_prompt_contains_recent_turns_and_pending_question(self) -> None:
        await self.run_turns(
            [
                PlanTurn(kind="plan", patch=PlanPatch(travelers=ExtractedTravelers(adults=2))),
                PlanTurn(kind="answer", patch=PlanPatch(requested_destination="Đà Lạt")),
            ]
        )
        payload = json.loads(str(self.model.messages[1][-1].content))
        self.assertEqual(payload["awaiting_field"], "destination")
        self.assertTrue(payload["pending_question"].endswith("?"))
        self.assertEqual(payload["recent_turns"][0][0], "assistant")
        self.assertEqual(payload["message"], "message 1")

    async def test_knowledge_keeps_state_untouched(self) -> None:
        first, second = await self.run_turns(
            [
                PlanTurn(kind="plan", patch=PlanPatch(requested_destination="Đà Lạt")),
                PlanTurn(kind="knowledge"),
            ]
        )
        self.assertEqual(second.kind, "knowledge")
        self.assertEqual(second.state, first.state)
        self.assertIsNone(second.question)

    async def test_preferences_question_marks_asked(self) -> None:
        patch = FULL.model_copy(update={"interests": []})
        first, second = await self.run_turns(
            [PlanTurn(kind="plan", patch=patch), PlanTurn(kind="answer")]
        )
        assert first.state is not None
        self.assertEqual(first.state.awaiting_field, "preferences")
        self.assertTrue(first.state.draft.preferences_asked)
        self.assertIsNotNone(second.spec)


if __name__ == "__main__":
    unittest.main()
