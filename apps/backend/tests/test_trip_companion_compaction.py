"""D-27/D-13: conversation compaction for the trip companion."""

import json
import unittest
from datetime import UTC, datetime
from uuid import uuid4

from src.agentic.workflows.trip_companion.compaction import (
    MAX_UNSUMMARISED_TURNS,
    CompanionSummary,
    CompanionTurn,
    dump_summary,
    load_summary,
    maybe_compact,
)
from tests.companion_fakes import FakeRuntime, FixedCounter, ScriptedModel, StageLog, budget


def _turns(count: int) -> list[CompanionTurn]:
    return [
        CompanionTurn(
            message_id=uuid4(), role="user" if i % 2 == 0 else "assistant", content=f"turn {i}"
        )
        for i in range(count)
    ]


class CompanionCompactionTests(unittest.IsolatedAsyncioTestCase):
    async def test_under_threshold_returns_input_unchanged(self) -> None:
        model = ScriptedModel()
        stages = StageLog()
        turns = _turns(10)

        outcome = await maybe_compact(
            FakeRuntime(model),  # type: ignore[arg-type]
            budget(1000),
            FixedCounter(100),
            summary=None,
            history=turns,
            new_input="hello",
            on_stage=stages,
        )

        self.assertFalse(outcome.compacted)
        self.assertEqual(outcome.history, tuple(turns))
        self.assertEqual(model.calls, [])
        self.assertEqual(stages.items, [])

    async def test_over_threshold_compacts_and_keeps_tail(self) -> None:
        model = ScriptedModel([{"parsed": {"text": "Đã bàn về ngày 2."}, "parsing_error": None}])
        stages = StageLog()
        turns = _turns(10)

        outcome = await maybe_compact(
            FakeRuntime(model),  # type: ignore[arg-type]
            budget(1000),
            FixedCounter(2000),
            summary=None,
            history=turns,
            new_input="hello",
            on_stage=stages,
        )

        self.assertTrue(outcome.compacted)
        self.assertEqual(stages.stages, ["compacting"])
        self.assertEqual(outcome.history, tuple(turns[-6:]))
        assert outcome.summary is not None
        self.assertEqual(outcome.summary.through_message_id, turns[3].message_id)
        self.assertEqual(outcome.summary.text, "Đã bàn về ngày 2.")

    async def test_too_many_turns_compact_even_under_the_token_budget(self) -> None:
        model = ScriptedModel([{"parsed": {"text": "Đã bàn nhiều."}, "parsing_error": None}])
        turns = _turns(MAX_UNSUMMARISED_TURNS + 2)

        outcome = await maybe_compact(
            FakeRuntime(model),  # type: ignore[arg-type]
            budget(1000),
            FixedCounter(10),
            summary=None,
            history=turns,
            new_input="hello",
            on_stage=StageLog(),
        )

        self.assertTrue(outcome.compacted)
        self.assertEqual(outcome.history, tuple(turns[-6:]))
        folded = json.loads(model.calls[0][1].content)["turns"]
        self.assertEqual(folded[0]["content"], "turn 0")
        assert outcome.summary is not None
        self.assertEqual(outcome.summary.through_message_id, turns[-7].message_id)

    async def test_short_history_never_compacts(self) -> None:
        model = ScriptedModel()

        outcome = await maybe_compact(
            FakeRuntime(model),  # type: ignore[arg-type]
            budget(1000),
            FixedCounter(5000),
            summary=None,
            history=_turns(4),
            new_input="hello",
            on_stage=StageLog(),
        )

        self.assertFalse(outcome.compacted)
        self.assertEqual(model.calls, [])

    def test_load_summary_rejects_garbage(self) -> None:
        summary = CompanionSummary(
            version=1, through_message_id=uuid4(), text="x", created_at=datetime.now(UTC)
        )

        self.assertIsNone(load_summary("x"))
        self.assertIsNone(load_summary('{"version":2}'))
        self.assertIsNone(load_summary(None))
        self.assertEqual(load_summary(dump_summary(summary)), summary)


if __name__ == "__main__":
    unittest.main()
