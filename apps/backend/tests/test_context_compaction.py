import unittest
from collections.abc import Sequence
from datetime import UTC, date, datetime
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from src.agentic.model.config import AgentModelConfig
from src.agentic.model.token_counter import LangChainTokenCounter, TokenCount
from src.agentic.runtime.compaction import (
    PromptParts,
    build_compaction_summary,
    compaction_summary_ref,
    prepare_prompt,
    resolve_compaction_summary,
)
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.context_budget import ContextBudget, build_context_budget
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.shared.trip_profile_dto import BudgetVnd, Travelers, TripProfile
from src.shared.trip_state_dto import PendingDecision, TripState


def _config(window: int | None, max_output_tokens: int = 1024) -> AgentModelConfig:
    return AgentModelConfig(
        provider="openrouter",
        model="test-model",
        api_key="test",
        timeout_ms=1000,
        max_retries=0,
        temperature=0.0,
        max_output_tokens=max_output_tokens,
        context_window_tokens=window,
    )


def _context(destination_id: str | None = "da-lat") -> AuthenticatedRunContext:
    return AuthenticatedRunContext(user_id="user-a", trip_id=uuid4(), destination_id=destination_id)


def _pending() -> PendingDecision:
    return PendingDecision(
        decision_id="dec-1",
        affected_slot_ids=["day1-slot2"],
        options=[{"option_id": "opt-1"}],
        created_at=datetime.now(UTC),
    )


class _CharCounter:
    """Deterministic counter: one token per character of message content."""

    def __init__(self, source: str = "estimated") -> None:
        self.source = source

    async def count(self, messages: Sequence[BaseMessage]) -> TokenCount:
        tokens = sum(len(str(message.content)) for message in messages)
        return TokenCount(tokens=tokens, source=self.source)  # type: ignore[arg-type]


class _ChatStub:
    def __init__(self, result: int | Exception) -> None:
        self._result = result

    def get_num_tokens_from_messages(self, messages: list[BaseMessage]) -> int:
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class ContextBudgetTests(unittest.TestCase):
    def test_large_window_is_capped_at_12000(self) -> None:
        budget = build_context_budget(_config(128_000))

        self.assertEqual(budget.effective_prompt_budget, 12_000)
        self.assertEqual(budget.compaction_threshold, 9_000)
        self.assertEqual(budget.output_reserve_tokens, 2_000)

    def test_small_window_uses_sixty_percent(self) -> None:
        budget = build_context_budget(_config(8_000))

        self.assertEqual(budget.effective_prompt_budget, 4_800)
        self.assertEqual(budget.compaction_threshold, 3_600)

    def test_output_reserve_follows_larger_max_output(self) -> None:
        self.assertEqual(build_context_budget(_config(128_000, 4096)).output_reserve_tokens, 4096)

    def test_minimum_window_boundary(self) -> None:
        self.assertEqual(build_context_budget(_config(4_998)).effective_prompt_budget, 2_998)
        with self.assertRaisesRegex(ValueError, "AGENT_CONTEXT_WINDOW_TOKENS"):
            build_context_budget(_config(4_997))

    def test_missing_window_names_the_variable(self) -> None:
        with self.assertRaisesRegex(ValueError, "AGENT_CONTEXT_WINDOW_TOKENS"):
            build_context_budget(_config(None))

    def test_threshold_and_hard_limit(self) -> None:
        budget = build_context_budget(_config(8_000))

        self.assertFalse(budget.must_compact(3_600))
        self.assertTrue(budget.must_compact(3_601))
        self.assertTrue(budget.fits_after_compaction(4_800))
        self.assertFalse(budget.fits_after_compaction(4_801))


class LangChainTokenCounterTests(unittest.IsolatedAsyncioTestCase):
    async def test_supported_provider_uses_provider_count(self) -> None:
        counter = LangChainTokenCounter(_ChatStub(42), provider="openai")  # type: ignore[arg-type]

        self.assertEqual(await counter.count([HumanMessage("hi")]), TokenCount(42, "provider"))

    async def test_provider_failure_falls_back_to_estimate(self) -> None:
        counter = LangChainTokenCounter(  # type: ignore[arg-type]
            _ChatStub(RuntimeError("offline")), provider="anthropic"
        )

        result = await counter.count([HumanMessage("hello world")])

        self.assertEqual(result.source, "estimated")
        self.assertGreater(result.tokens, 0)

    async def test_unsupported_provider_never_calls_provider_counter(self) -> None:
        counter = LangChainTokenCounter(  # type: ignore[arg-type]
            _ChatStub(AssertionError("must not be called")), provider="openrouter"
        )

        self.assertEqual((await counter.count([HumanMessage("hi")])).source, "estimated")


class CompactionSummaryTests(unittest.TestCase):
    def test_summary_has_five_parts_from_state(self) -> None:
        context = _context()
        profile = TripProfile(
            destination_id="da-lat",
            start_date=date(2026, 11, 20),
            end_date=date(2026, 11, 22),
            travelers=Travelers(adults=2, children=[6]),
            budget_vnd=BudgetVnd(total=8_000_000, includes=["stay", "food"]),
            pace="relaxed",
            hard_constraints=["No walking over 3 km/day"],
            route="plan",
        )
        state = TripState(
            profile=profile,
            completed_slot_ids=["day1-slot1"],
            pending_decision=_pending(),
            bookings=[{"booking_id": "booking:1", "approval_id": "secret-approval"}],
        )

        summary = build_compaction_summary(state, context=context, state_version=3)

        self.assertEqual(summary.trip_id, context.trip_id)
        self.assertEqual(summary.destination_id, "da-lat")
        self.assertEqual(summary.state_version, 3)
        self.assertIn("Trip to da-lat", summary.goal)
        self.assertIn("1 children", summary.goal)
        self.assertNotIn("ages", summary.goal)
        self.assertIn("Budget: 8000000 VND (stay, food)", summary.constraints)
        self.assertIn("No walking over 3 km/day", summary.constraints)
        self.assertEqual(summary.completed_slots, ["day1-slot1"])
        self.assertIn("day1-slot2", summary.current_status)
        self.assertIn("Await user choice for decision_id dec-1", summary.open_issues_next_steps)
        self.assertEqual(summary.preserved_references, ["day1-slot2", "booking:1"])

    def test_open_issue_is_first_open_item(self) -> None:
        issue = "Resolve heavy_rain incident for slots d1-s2; next: propose options and await user choice"
        state = TripState(pending_decision=_pending())

        summary = build_compaction_summary(
            state, context=_context(), state_version=2, open_issue=issue
        )

        self.assertEqual(summary.open_issues_next_steps[0], issue)
        self.assertIn("Await user choice for decision_id dec-1", summary.open_issues_next_steps)

    def test_confirmed_booking_slot_ids_are_preserved(self) -> None:
        state = TripState(
            bookings=[
                {"status": "confirmed", "slot_id": "d2-s1"},
                {"status": "confirmed", "poi_id": "da-lat:poi:027"},
                {"status": "cancelled", "slot_id": "d3-s1"},
            ]
        )

        summary = build_compaction_summary(state, context=_context(), state_version=1)

        self.assertIn("d2-s1", summary.preserved_references)
        self.assertNotIn("d3-s1", summary.preserved_references)
        self.assertTrue(all(isinstance(ref, str) for ref in summary.preserved_references))

    def test_summary_never_carries_child_ages_or_mobility_text(self) -> None:
        profile = TripProfile(
            destination_id="da-lat",
            travelers=Travelers(adults=2, children=[6], mobility_notes="knee surgery"),
            missing_info=["budget"],
            route="ask_user",
        )

        summary = build_compaction_summary(
            TripState(profile=profile), context=_context(), state_version=1
        )

        self.assertIn("1 children", summary.goal)
        self.assertNotIn("ages", summary.goal)
        self.assertNotIn("knee", summary.model_dump_json())
        self.assertIn("Mobility notes: present (not shared)", summary.constraints)

    def test_summary_requires_a_trip_context(self) -> None:
        context = AuthenticatedRunContext(user_id="user-a", trip_id=None, destination_id="da-lat")

        with self.assertRaises(ToolError) as caught:
            build_compaction_summary(TripState(), context=context, state_version=1)

        self.assertEqual(caught.exception.code, "invalid_data")

    def test_unknown_budget_is_not_replaced_by_zero(self) -> None:
        profile = TripProfile(destination_id="da-lat", missing_info=["budget"], route="ask_user")
        state = TripState(profile=profile)

        summary = build_compaction_summary(state, context=_context(), state_version=1)

        self.assertIn("Budget: unknown", summary.constraints)
        self.assertEqual(summary.current_status, "Profile ready; no itinerary yet")
        self.assertIn("Missing info: budget", summary.open_issues_next_steps)

    def test_missing_profile_still_produces_valid_summary(self) -> None:
        summary = build_compaction_summary(TripState(), context=_context(), state_version=1)

        self.assertEqual(summary.constraints, [])
        self.assertEqual(summary.current_status, "Collecting trip profile")

    def test_missing_destination_is_rejected(self) -> None:
        with self.assertRaises(ToolError) as caught:
            build_compaction_summary(TripState(), context=_context(None), state_version=1)

        self.assertEqual(caught.exception.code, "invalid_data")


class ResolveCompactionSummaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = _context()
        self.stored = build_compaction_summary(
            TripState(completed_slot_ids=["stored-slot"]), context=self.context, state_version=3
        ).model_dump(mode="json")

    def test_matching_stored_summary_is_reused(self) -> None:
        state = TripState(compaction_summary=self.stored)

        summary, source = resolve_compaction_summary(state, context=self.context, state_version=3)

        self.assertEqual(source, "stored")
        self.assertEqual(summary.completed_slots, ["stored-slot"])

    def test_stale_version_falls_back_to_checkpoint(self) -> None:
        state = TripState(compaction_summary=self.stored, completed_slot_ids=["fresh-slot"])

        summary, source = resolve_compaction_summary(state, context=self.context, state_version=4)

        self.assertEqual(source, "checkpoint")
        self.assertEqual(summary.completed_slots, ["fresh-slot"])
        self.assertEqual(summary.state_version, 4)

    def test_other_trip_or_destination_falls_back(self) -> None:
        state = TripState(compaction_summary=self.stored)

        for context in (
            _context(),
            self.context.model_copy(update={"destination_id": "nha-trang"}),
        ):
            _, source = resolve_compaction_summary(state, context=context, state_version=3)
            self.assertEqual(source, "checkpoint")

    def test_invalid_schema_falls_back(self) -> None:
        state = TripState(compaction_summary={"goal": "missing fields"})

        _, source = resolve_compaction_summary(state, context=self.context, state_version=3)

        self.assertEqual(source, "checkpoint")


class PreparePromptTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.context = _context()
        self.events: list[TraceEvent] = []
        self.trace = TraceRecorder(context=self.context, sink=self._sink)
        self.config = _config(8_000)
        self.budget = build_context_budget(self.config)
        self.state = TripState(completed_slot_ids=["day1-slot1"], pending_decision=_pending())

    async def _sink(self, event: TraceEvent) -> None:
        self.events.append(event)

    async def _prepare(self, parts: PromptParts, budget: ContextBudget | None = None):
        return await prepare_prompt(
            parts,
            trip_state=self.state,
            state_version=3,
            budget=budget or self.budget,
            counter=_CharCounter(),
            trace=self.trace,
            context=self.context,
            model_config=self.config,
            operation="incident",
        )

    async def test_under_threshold_keeps_messages_and_skips_trace(self) -> None:
        parts = PromptParts(system=(SystemMessage("rules"),), new_input=(HumanMessage("rain"),))

        prepared = await self._prepare(parts)

        self.assertFalse(prepared.compacted)
        self.assertIsNone(prepared.summary)
        self.assertEqual(prepared.messages, parts.messages())
        self.assertEqual(self.events, [])

    async def test_over_threshold_replaces_only_history_and_traces(self) -> None:
        system = SystemMessage("rules")
        retrieved = HumanMessage("source chunk")
        new_input = HumanMessage("heavy rain this afternoon")
        parts = PromptParts(
            system=(system,),
            history=tuple(AIMessage("x" * 500) for _ in range(10)),
            retrieved=(retrieved,),
            new_input=(new_input,),
        )

        prepared = await self._prepare(parts)

        self.assertTrue(prepared.compacted)
        assert prepared.summary is not None
        self.assertEqual(compaction_summary_ref(prepared.summary), prepared.summary_ref)
        self.assertEqual(len(prepared.messages), 4)
        self.assertIs(prepared.messages[0], system)
        self.assertIs(prepared.messages[2], retrieved)
        self.assertIs(prepared.messages[3], new_input)
        self.assertIn("day1-slot1", str(prepared.messages[1].content))
        self.assertLess(prepared.tokens_after, prepared.tokens_before)
        self.assertEqual(len(self.events), 1)
        event = self.events[0]
        self.assertEqual(event.event_type, "compaction")
        self.assertEqual(event.destination_id, "da-lat")
        self.assertEqual(event.payload.status, "success")
        self.assertEqual(event.payload.tokens_before, prepared.tokens_before)
        self.assertEqual(event.payload.tokens_after, prepared.tokens_after)
        self.assertEqual(event.payload.summary_ref, f"{self.context.trip_id}:3:compaction")
        self.assertEqual(event.payload.state_version, 3)
        self.assertEqual(event.payload.model, "test-model")
        self.assertEqual(event.payload.data_status, "summary_from_checkpoint")
        self.assertNotIn("day1-slot1", event.payload.model_dump_json())

    async def test_still_over_budget_raises_and_traces_error(self) -> None:
        parts = PromptParts(
            history=(AIMessage("old"),),
            new_input=(HumanMessage("y" * 6_000),),
        )

        with self.assertRaises(ToolError) as caught:
            await self._prepare(parts)

        self.assertEqual(caught.exception.code, "invalid_data")
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0].payload.status, "error")
        self.assertEqual(self.events[0].payload.code, "invalid_data")


if __name__ == "__main__":
    unittest.main()
