import unittest
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from pydantic import ValidationError

from src.agentic.workflows.plan_chat.contract import (
    LegacyPlanState,
    PlanDraft,
    PlanIntakeState,
    PlanTurn,
    read_plan_state,
)
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO

NOW = datetime(2099, 12, 1, tzinfo=UTC)


def proposal() -> PlanProposalDTO:
    return PlanProposalDTO(
        proposal_id=uuid4(),
        status="awaiting_approval",
        plan_count=1,
        plans=(
            PlanProposalSpecDTO(
                plan_index=1,
                destination_id="da-lat",
                destination_name="Đà Lạt",
                start_date=date(2099, 12, 20),
                end_date=date(2099, 12, 21),
                adults=2,
                budget_total_vnd=5_000_000,
            ),
        ),
    )


class PlanChatContractTests(unittest.TestCase):
    def test_state_round_trips_through_json(self) -> None:
        state = PlanIntakeState(
            draft=PlanDraft(destination_id="da-lat", preferred_poi_ids=["da-lat:poi:003"]),
            awaiting_field="dates",
            proposal=proposal(),
            preference_message_ids=(uuid4(),),
            draft_expires_at=NOW + timedelta(hours=24),
            proposal_expires_at=NOW + timedelta(minutes=30),
        )

        restored = read_plan_state(state.model_dump(mode="json"))

        self.assertEqual(restored, state)

    def test_legacy_state_reads_as_expired(self) -> None:
        legacy_proposal = proposal()
        raw = {
            "intake": {"intent": "planning", "plan_count": 1, "plans": []},
            "proposal": legacy_proposal.model_dump(mode="json"),
            "expires_at": NOW.isoformat(),
        }

        restored = read_plan_state(raw)

        self.assertIsInstance(restored, LegacyPlanState)
        assert isinstance(restored, LegacyPlanState)
        self.assertEqual(restored.proposal, legacy_proposal)
        self.assertEqual(restored.expires_at, NOW)

    def test_garbage_state_reads_as_none(self) -> None:
        for raw in (None, {}, {"version": 2}, "text", {"intake": {}, "expires_at": "bad"}):
            with self.subTest(raw=raw):
                self.assertIsNone(read_plan_state(raw))

    def test_plan_turn_rejects_extra_fields(self) -> None:
        with self.assertRaises(ValidationError):
            PlanTurn.model_validate({"kind": "plan", "plan_index": 1})


if __name__ == "__main__":
    unittest.main()
