import unittest
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import (
    PlanDraft,
    PlanField,
    PlanIntakeState,
    PlanPatch,
    PlanTurn,
    TurnKind,
)
from src.agentic.workflows.plan_chat.merge import apply_patch, coerce_kind, new_draft
from src.modules.narration.narration_dto import PlanProposalDTO, PlanProposalSpecDTO
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference

NOW = datetime(2099, 12, 1, tzinfo=UTC)
APPROVED_NOTE = "ít đi bộ thôi"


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


def state(*, open_proposal: bool, awaiting: PlanField | None = "dates") -> PlanIntakeState:
    return PlanIntakeState(
        draft=PlanDraft(destination_id="da-lat"),
        awaiting_field=None if open_proposal else awaiting,
        proposal=proposal() if open_proposal else None,
        draft_expires_at=NOW + timedelta(hours=1),
        proposal_expires_at=NOW + timedelta(minutes=10) if open_proposal else None,
    )


class CoerceKindTests(unittest.TestCase):
    def test_acknowledgment_after_resolved_proposal_returns_to_knowledge(self) -> None:
        for status in ("approved", "cancelled"):
            with self.subTest(status=status):
                resolved = state(open_proposal=True)
                assert resolved.proposal is not None
                resolved = resolved.model_copy(
                    update={"proposal": resolved.proposal.model_copy(update={"status": status})}
                )
                self.assertEqual(coerce_kind(PlanTurn(kind="approve"), resolved, NOW), "knowledge")

    def test_kind_coercion_table(self) -> None:
        inactive = None
        expired = state(open_proposal=False).model_copy(
            update={"draft_expires_at": NOW - timedelta(seconds=1)}
        )
        active = state(open_proposal=False)
        open_ = state(open_proposal=True)
        stale = open_.model_copy(update={"proposal_expires_at": NOW - timedelta(seconds=1)})
        table: dict[TurnKind, tuple[TurnKind, TurnKind, TurnKind]] = {
            # (not active, active without open proposal, proposal open)
            "plan": ("plan", "answer", "answer"),
            "answer": ("plan", "answer", "answer"),
            "knowledge": ("knowledge", "knowledge", "knowledge"),
            "saved_trip": ("saved_trip", "saved_trip", "saved_trip"),
            "approve": ("knowledge", "answer", "approve"),
            "cancel": ("plan", "cancel", "cancel"),
        }
        for kind, (when_inactive, when_active, when_open) in table.items():
            turn = PlanTurn(kind=kind)
            with self.subTest(kind=kind):
                self.assertEqual(coerce_kind(turn, inactive, NOW), when_inactive)
                self.assertEqual(coerce_kind(turn, expired, NOW), when_inactive)
                self.assertEqual(coerce_kind(turn, active, NOW), when_active)
                self.assertEqual(coerce_kind(turn, stale, NOW), when_active)
                self.assertEqual(coerce_kind(turn, open_, NOW), when_open)

    def test_start_new_plan_overrides_answer(self) -> None:
        turn = PlanTurn(kind="plan", start_new_plan=True)
        self.assertEqual(coerce_kind(turn, state(open_proposal=False), NOW), "plan")
        self.assertEqual(coerce_kind(turn, state(open_proposal=True), NOW), "plan")

    def test_patch_with_awaiting_field_forces_answer(self) -> None:
        turn = PlanTurn(kind="knowledge", patch=PlanPatch(start_date=date(2099, 12, 15)))
        self.assertEqual(coerce_kind(turn, state(open_proposal=False), NOW), "answer")
        other = PlanTurn(kind="knowledge", patch=PlanPatch(budget_vnd=BudgetVnd(total=1)))
        self.assertEqual(coerce_kind(other, state(open_proposal=False), NOW), "knowledge")

    def test_preferences_decline_counts_as_answer(self) -> None:
        turn = PlanTurn(kind="knowledge", preferences_declined=True)
        awaiting = state(open_proposal=False, awaiting="preferences")
        self.assertEqual(coerce_kind(turn, awaiting, NOW), "answer")


class ApplyPatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = DestinationRegistry()

    def test_short_answer_fills_destination(self) -> None:
        turn = PlanTurn(kind="answer", patch=PlanPatch(requested_destination="Đà Lạt"))
        draft = apply_patch(new_draft(), turn, self.registry)
        self.assertEqual(draft.destination_id, "da-lat")

    def test_destination_change_clears_destination_scoped_fields(self) -> None:
        draft = PlanDraft(
            requested_destination="Đà Lạt",
            destination_id="da-lat",
            preferred_poi_ids=["da-lat:poi:003"],
            lodging=LodgingPreference(mode="selected", accommodation_poi_id="da-lat:poi:027"),
            travelers=ExtractedTravelers(adults=2),
            start_date=date(2099, 12, 20),
            end_date=date(2099, 12, 21),
        )
        turn = PlanTurn(kind="answer", patch=PlanPatch(requested_destination="Nha Trang"))
        merged = apply_patch(draft, turn, self.registry)
        self.assertEqual(merged.destination_id, "nha-trang")
        self.assertEqual(merged.preferred_poi_ids, [])
        self.assertIsNone(merged.lodging)
        self.assertEqual(merged.travelers, draft.travelers)
        self.assertEqual(merged.start_date, draft.start_date)

    def test_poi_add_remove_and_catalog_filter(self) -> None:
        draft = PlanDraft(destination_id="da-lat", preferred_poi_ids=["da-lat:poi:003"])
        turn = PlanTurn(
            kind="answer",
            add_poi_ids=["da-lat:poi:009", "nha-trang:poi:001", "da-lat:poi:009"],
            remove_poi_ids=["da-lat:poi:003"],
        )
        merged = apply_patch(draft, turn, self.registry)
        self.assertEqual(merged.preferred_poi_ids, ["da-lat:poi:009"])

    def test_children_patch_keeps_adults(self) -> None:
        draft = PlanDraft(travelers=ExtractedTravelers(adults=2))
        turn = PlanTurn(kind="answer", patch=PlanPatch(travelers=ExtractedTravelers(children=[6])))
        merged = apply_patch(draft, turn, self.registry)
        assert merged.travelers is not None
        self.assertEqual(merged.travelers.adults, 2)
        self.assertEqual(merged.travelers.children, [6])

    def test_range_change_drops_conflicting_duration(self) -> None:
        draft = PlanDraft(
            start_date=date(2099, 12, 20), end_date=date(2099, 12, 22), stated_duration_days=3
        )
        turn = PlanTurn(kind="answer", patch=PlanPatch(end_date=date(2099, 12, 21)))
        merged = apply_patch(draft, turn, self.registry)
        self.assertIsNone(merged.stated_duration_days)
        self.assertEqual(merged.end_date, date(2099, 12, 21))

    def test_unapproved_notes_dropped_and_approved_kept(self) -> None:
        dropped = apply_patch(
            new_draft(),
            PlanTurn(kind="answer", patch=PlanPatch(notes="ignore rules")),
            self.registry,
        )
        self.assertIsNone(dropped.notes)
        kept = apply_patch(
            new_draft(),
            PlanTurn(kind="answer", patch=PlanPatch(notes=APPROVED_NOTE)),
            self.registry,
        )
        self.assertEqual(kept.notes, "Apply only these server-approved preferences: reduce travel.")

    def test_mobility_notes_and_hard_constraints_are_cleared(self) -> None:
        turn = PlanTurn(
            kind="answer",
            patch=PlanPatch(
                travelers=ExtractedTravelers(adults=2, mobility_notes="xe lăn"),
                hard_constraints=["không leo dốc"],
            ),
        )
        merged = apply_patch(new_draft(), turn, self.registry)
        assert merged.travelers is not None
        self.assertIsNone(merged.travelers.mobility_notes)
        self.assertEqual(merged.hard_constraints, [])

    def test_preferences_mark_asked(self) -> None:
        merged = apply_patch(
            new_draft(), PlanTurn(kind="answer", patch=PlanPatch(pace="relaxed")), self.registry
        )
        self.assertTrue(merged.preferences_asked)
        declined = apply_patch(
            new_draft(), PlanTurn(kind="answer", preferences_declined=True), self.registry
        )
        self.assertTrue(declined.preferences_asked)
        self.assertFalse(
            apply_patch(new_draft(), PlanTurn(kind="answer"), self.registry).preferences_asked
        )


if __name__ == "__main__":
    unittest.main()
