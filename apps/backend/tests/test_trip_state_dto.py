# Kiểm tra TripState: DTO duy nhất cho trip_states.state_json, đọc được state UC-01 cũ.
import json
import re
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from src.shared.trip_profile_dto import TripProfile
from src.shared.trip_state_dto import PendingDecision, TripState


def plan_profile() -> TripProfile:
    return TripProfile.model_validate(
        {
            "destination_id": "da-lat",
            "requested_destination": "Da Lat",
            "start_date": date(2026, 12, 1),
            "end_date": date(2026, 12, 3),
            "travelers": {"adults": 2},
            "budget_vnd": {"total": 5_000_000},
            "route": "plan",
        }
    )


def pending(option_count: int = 1) -> dict[str, object]:
    return {
        "decision_id": f"dec-{uuid4().hex[:8]}",
        "kind": "incident",
        "created_at": datetime(2026, 12, 1, 9, tzinfo=UTC),
        "state_version": 2,
        "options": [{"option_id": f"opt-{index}"} for index in range(option_count)],
    }


class TripStateDtoTests(unittest.TestCase):
    def test_legacy_uc01_state_json_parses_with_defaults(self) -> None:
        legacy = {
            "profile": plan_profile().model_dump(mode="json"),
            "clarification_questions": [],
        }

        state = TripState.model_validate(legacy)

        self.assertEqual(state.profile, plan_profile())
        self.assertIsNone(state.itinerary)
        self.assertIsNone(state.pending_decision)
        self.assertIsNone(state.last_checkpoint)
        self.assertIsNone(state.checkpoint_at)
        self.assertEqual(state.completed_slot_ids, [])
        self.assertEqual(state.bookings, [])

    def test_round_trip_json_preserves_pending_decision(self) -> None:
        state = TripState(
            profile=plan_profile(),
            pending_decision=PendingDecision.model_validate(pending()),
        )

        restored = TripState.model_validate(state.model_dump(mode="json"))

        self.assertEqual(restored, state)

    def test_rejects_unknown_keys_and_user_id(self) -> None:
        with self.assertRaises(ValidationError):
            TripState.model_validate({"user_id": "user-b"})

    def test_pending_decision_limits_options_to_one_to_three(self) -> None:
        for count in (0, 4):
            with self.subTest(count=count), self.assertRaises(ValidationError):
                PendingDecision.model_validate(pending(count))
        self.assertEqual(len(PendingDecision.model_validate(pending(3)).options), 3)

    def test_database_design_state_json_example_parses(self) -> None:
        # docs/design/database.md §4.1 is the authoritative state_json shape.
        doc = (Path(__file__).resolve().parents[3] / "docs/design/database.md").read_text(
            encoding="utf-8"
        )
        section = doc.split("### 4.1.", 1)[1].split("### 4.2.", 1)[0]
        match = re.search(r"```json\n(.*?)\n```", section, re.S)
        assert match is not None
        example = json.loads(match.group(1))

        state = TripState.model_validate(example)

        assert state.pending_decision is not None and state.last_checkpoint is not None
        self.assertEqual(state.pending_decision.decision_id, "dec-20261120-01")
        self.assertEqual(state.pending_decision.affected_slot_ids, ["day1-slot3"])
        self.assertEqual(state.last_checkpoint.state_version, 3)
        self.assertEqual(state.review_round, 1)
        restored = TripState.model_validate(state.model_dump(mode="json"))
        self.assertEqual(restored, state)

    def test_negative_actual_spend_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            TripState(actual_spend_vnd=-1)


if __name__ == "__main__":
    unittest.main()
