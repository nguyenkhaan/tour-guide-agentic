import unittest
from datetime import date
from unittest.mock import patch

from langchain_core.messages import BaseMessage, SystemMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.model.contract import StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat import nodes
from src.agentic.workflows.plan_chat.contract import (
    PlanChatDecision,
    PlanChatExtraction,
    PlanChatInput,
)
from src.agentic.workflows.plan_chat.graph import run_plan_chat
from src.agentic.workflows.plan_chat.nodes import extract_plans
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference, TripProfile

_FIRST = (date(2026, 12, 20), date(2026, 12, 22))
_SECOND = (date(2027, 1, 4), date(2027, 1, 5))
_NO_DATES = (None, None)
_FIRST_CLAUSE = "đi Đà Lạt từ 20/12/2026 đến 22/12/2026"
_SECOND_CLAUSE = "đi Nha Trang từ 04/01/2027 đến 05/01/2027"


class FixedModel:
    def __init__(self, response: PlanChatDecision) -> None:
        self.response = response
        self.messages: list[BaseMessage] = []

    def structured(self, schema: type[BaseModel]) -> StructuredRunnable:
        return RunnableLambda(self.respond)

    def respond(self, messages: list[BaseMessage]) -> PlanChatDecision:
        self.messages = messages
        return self.response


def plan_dates(plan: PlanChatInput | TripProfile) -> tuple[date | None, date | None]:
    return plan.start_date, plan.end_date


async def read_preferences(destination_id: str | None) -> UserPreferenceSnapshot:
    return UserPreferenceSnapshot()


async def discard_trace(event: TraceEvent) -> None:
    return None


class ChatPlanDateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.registry = DestinationRegistry()
        self.first = PlanChatInput(requested_destination="Đà Lạt", destination_id="da-lat")
        self.second = PlanChatInput(requested_destination="Nha Trang", destination_id="nha-trang")
        self.first_dated = self.first.model_copy(
            update={"start_date": _FIRST[0], "end_date": _FIRST[1], "stated_duration_days": 3}
        )
        self.second_dated = self.second.model_copy(
            update={"start_date": _SECOND[0], "end_date": _SECOND[1], "stated_duration_days": 2}
        )
        self.previous = PlanChatExtraction(
            intent="planning", plan_count=2, plans=(self.first_dated, self.second_dated)
        )

    def runtime(self, *plans: PlanChatInput, count: int | None = None) -> AgentRuntime:
        context = AuthenticatedRunContext(user_id="test-user", trip_id=None)
        self.model = FixedModel(PlanChatDecision(intent="planning", plans=plans, plan_count=count))
        return AgentRuntime(
            context, self.model, TraceRecorder(context, discard_trace), "fake", "fixed"
        )

    def ready(self, plan: PlanChatInput) -> PlanChatInput:
        return plan.model_copy(
            update={
                "travelers": ExtractedTravelers(adults=2),
                "budget_vnd": BudgetVnd(total=5_000_000),
                "lodging": LodgingPreference(mode="auto"),
            }
        )

    async def test_unnumbered_distinct_ranges_preserve_structured_extraction(self) -> None:
        intake = await extract_plans(
            self.runtime(self.first_dated, self.second_dated),
            self.registry,
            f"Tạo 2 kế hoạch: {_FIRST_CLAUSE}, còn {_SECOND_CLAUSE}",
            None,
        )
        self.assertEqual(intake.plans, (self.first_dated, self.second_dated))

    async def test_missing_second_range_still_triggers_workflow_clarification(self) -> None:
        intake, resolved = await run_plan_chat(
            self.runtime(self.ready(self.first_dated), self.ready(self.second)),
            self.registry,
            "Tạo 2 kế hoạch cho 2 người, mỗi kế hoạch ngân sách 5 triệu ở auto: "
            f"{_FIRST_CLAUSE}, còn đi Nha Trang",
            None,
            "vi",
            read_preferences,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _NO_DATES))
        first, second = resolved
        self.assertEqual(plan_dates(first.profile), _FIRST)
        self.assertEqual(first.questions, ())
        self.assertEqual(plan_dates(second.profile), _NO_DATES)
        self.assertEqual(tuple(second.profile.missing_info), ("dates",))
        (question,) = second.questions
        self.assertIn("ngày", question.casefold())

    async def test_unnumbered_separately_resolved_ranges_are_not_overwritten(self) -> None:
        for text in (
            f"{_FIRST_CLAUSE}, còn đi Nha Trang 2 ngày bắt đầu vào thứ Hai đầu năm sau",
            "Đi Đà Lạt từ 20/12/2026 trong 3 ngày và Nha Trang từ 04/01/2027 trong 2 ngày",
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(self.first_dated, self.second_dated), self.registry, text, None
                )
                self.assertEqual(intake.plans, (self.first_dated, self.second_dated))

    async def test_unnumbered_shared_range_follows_model_attribution(self) -> None:
        second_shared = self.second_dated.model_copy(
            update={"start_date": _FIRST[0], "end_date": _FIRST[1], "stated_duration_days": None}
        )
        for second in (second_shared, self.second_dated):
            exception = "" if second == second_shared else f", riêng {_SECOND_CLAUSE}"
            with self.subTest(exception=exception):
                intake = await extract_plans(
                    self.runtime(self.first_dated, second),
                    self.registry,
                    "Tạo hai kế hoạch đi Đà Lạt và Nha Trang, cả hai đều từ 20/12/2026 đến 22/12/2026"
                    + exception,
                    None,
                )
                self.assertEqual(intake.plans, (self.first_dated, second))

    async def test_single_template_calendar_override_repeats_in_workflow(self) -> None:
        intake, resolved = await run_plan_chat(
            self.runtime(self.ready(self.first), count=2),
            self.registry,
            f"Tạo 2 phương án {_FIRST_CLAUSE} cho 2 người, ngân sách 5 triệu, ở auto",
            None,
            "vi",
            read_preferences,
        )
        self.assertEqual(intake.plan_count, 2)
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST,))
        self.assertEqual(tuple(plan_dates(plan.profile) for plan in resolved), (_FIRST, _FIRST))
        self.assertTrue(all(plan.spec is not None for plan in resolved))

    async def test_numbered_clauses_apply_calendar_override_only_within_each_clause(self) -> None:
        for marker in (".", ")"):
            for second_clause, second_dates in (
                (_SECOND_CLAUSE, _SECOND),
                ("đi Nha Trang", _NO_DATES),
            ):
                with self.subTest(marker=marker, second_clause=second_clause):
                    intake = await extract_plans(
                        self.runtime(self.first, self.second),
                        self.registry,
                        f"Tạo 2 kế hoạch: 1{marker} {_FIRST_CLAUSE}\n2{marker} {second_clause}",
                        None,
                    )
                    self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, second_dates))

    async def test_numbered_clauses_ignore_embedded_label_references(self) -> None:
        for label in (
            "plan",
            "trip",
            "day",
            "kế hoạch",
            "chuyến",
            "chuyến đi",
            "ngày",
            "người",
            "số",
            "thứ",
        ):
            with self.subTest(label=label):
                intake = await extract_plans(
                    self.runtime(self.first, self.second),
                    self.registry,
                    f"1. {label}\t1. {_FIRST_CLAUSE}\n2. {_SECOND_CLAUSE}",
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_numbered_clauses_accept_structural_item_boundaries(self) -> None:
        for text in (
            f"Tạo 2 kế hoạch: 1. {_FIRST_CLAUSE}. 2. {_SECOND_CLAUSE}",
            f"1. {_FIRST_CLAUSE}\n2. {_SECOND_CLAUSE}",
            f"1) {_FIRST_CLAUSE}; 2) {_SECOND_CLAUSE}",
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(self.first, self.second), self.registry, text, None
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_fresh_numbered_clauses_after_sentence_preface_recover_dates(self) -> None:
        for preface, marker in (("Create two plans.", "."), ("Create two plans!", ")")):
            with self.subTest(preface=preface, marker=marker):
                intake = await extract_plans(
                    self.runtime(self.first, self.second),
                    self.registry,
                    f"{preface} 1{marker} Visit Da Lat from 20/12/2026 to 22/12/2026. "
                    f"2{marker} Visit Nha Trang from 04/01/2027 to 05/01/2027.",
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_numbered_overrides_require_matching_marker_and_patch_order(self) -> None:
        first = PlanChatInput(plan_index=1)
        second = PlanChatInput(plan_index=2)
        for markers, edits in (
            (("1.", "1."), (first, second)),
            (("1.", "3."), (first, second)),
            (("2.", "1."), (first, second)),
            (("1.", "2)"), (first, second)),
            (("1.", "2."), (second, first)),
        ):
            with self.subTest(markers=markers, edits=edits):
                intake = await extract_plans(
                    self.runtime(*edits),
                    self.registry,
                    f"{markers[0]} From 01/02/2027 to 02/02/2027\n"
                    f"{markers[1]} From 04/02/2027 to 06/02/2027",
                    None,
                )
                self.assertEqual(intake.plans, edits)

    async def test_single_plan_calendar_override_discards_conflicting_model_duration(self) -> None:
        intake = await extract_plans(
            self.runtime(self.first_dated.model_copy(update={"stated_duration_days": 2})),
            self.registry,
            "Lên lịch trình 2 ngày đi Đà Lạt từ 04/01/2027 đến 06/01/2027",
            None,
        )
        (plan,) = intake.plans
        self.assertEqual(plan_dates(plan), (_SECOND[0], date(2027, 1, 6)))
        self.assertIsNone(plan.stated_duration_days)

    async def test_single_indexed_edit_applies_dates_without_touching_other_plan(self) -> None:
        edit = PlanChatInput(plan_index=2, start_date=date(2027, 1, 10), end_date=date(2027, 1, 13))
        intake = await extract_plans(
            self.runtime(edit),
            self.registry,
            "Đổi kế hoạch 2 sang 10/01/2027 đến 13/01/2027",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), (date(2027, 1, 10), date(2027, 1, 13)))
        self.assertIsNone(second.stated_duration_days)

    async def test_single_patch_mentioning_multiple_indices_preserves_model_dates(self) -> None:
        edit = PlanChatInput(plan_index=2, start_date=_SECOND[1], end_date=date(2027, 1, 6))
        intake = await extract_plans(
            self.runtime(edit),
            self.registry,
            "Kế hoạch số 1 giữ nguyên từ 20/12/2026 đến 22/12/2026, còn chuyến đi 2 dời một ngày",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), plan_dates(edit))
        self.assertEqual(second.stated_duration_days, 2)

    async def test_sentence_ending_plan_reference_does_not_override_single_indexed_edit(
        self,
    ) -> None:
        new_range = (date(2027, 1, 5), date(2027, 1, 6))
        edit = PlanChatInput(plan_index=2, start_date=new_range[0], end_date=new_range[1])
        intake = await extract_plans(
            self.runtime(edit),
            self.registry,
            "Move the second plan one day later. Do not change plan 1. "
            "It should still run from 20/12/2026 to 22/12/2026.",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), new_range)
        self.assertEqual(second.stated_duration_days, 2)

    async def test_two_sentence_ending_plan_references_are_not_numbered_clauses(self) -> None:
        edit = PlanChatInput(plan_index=2, start_date=date(2027, 1, 5), end_date=date(2027, 1, 6))
        with patch.object(nodes, "_explicit_dates", wraps=nodes._explicit_dates) as parse_dates:
            intake = await extract_plans(
                self.runtime(PlanChatInput(plan_index=1), edit),
                self.registry,
                "Do not change plan 1. It runs from 20/12/2026 to 22/12/2026. "
                "Change plan 2. Move it to 05/01/2027.",
                self.previous,
            )
        parse_dates.assert_not_called()
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), plan_dates(edit))
        self.assertEqual(second.stated_duration_days, 2)

    async def test_prose_quantities_do_not_override_shifted_follow_up_dates(self) -> None:
        new_range = (date(2027, 1, 5), date(2027, 1, 6))
        first_edit = PlanChatInput(plan_index=1, travelers=ExtractedTravelers(adults=1))
        second_edit = PlanChatInput(
            plan_index=2,
            travelers=ExtractedTravelers(adults=2),
            start_date=new_range[0],
            end_date=new_range[1],
        )
        intake = await extract_plans(
            self.runtime(first_edit, second_edit),
            self.registry,
            "Set the number of adults in the first plan to 1. Keep its dates from 20/12/2026 "
            "to 22/12/2026. Set the number of adults in the second plan to 2. "
            "It was from 04/01/2027 to 05/01/2027; move it one day later.",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(plan_dates(first), _FIRST)
        self.assertEqual(first.travelers, first_edit.travelers)
        self.assertEqual(first.stated_duration_days, 3)
        self.assertEqual(plan_dates(second), new_range)
        self.assertEqual(second.travelers, second_edit.travelers)
        self.assertEqual(second.stated_duration_days, 2)

    async def test_prose_quantities_are_not_list_markers_on_creation(self) -> None:
        intake = await extract_plans(
            self.runtime(self.first_dated, self.second_dated),
            self.registry,
            "Create two plans: set adults to 1. Da Lat 20/12/2026 to 22/12/2026. "
            "Set adults to 2. Nha Trang 04/01/2027 to 05/01/2027.",
            None,
        )
        self.assertEqual(intake.plans, (self.first_dated, self.second_dated))

    async def test_structural_numbered_follow_up_preserves_model_dates(self) -> None:
        edit = PlanChatInput(plan_index=2, start_date=date(2027, 1, 5), end_date=date(2027, 1, 6))
        intake = await extract_plans(
            self.runtime(PlanChatInput(plan_index=1), edit),
            self.registry,
            "1. Keep 20/12/2026 to 22/12/2026.\n2. Move 04/01/2027 to 05/01/2027 one day later.",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), plan_dates(edit))
        self.assertEqual(second.stated_duration_days, 2)

    async def test_ordinal_and_destination_edits_preserve_other_plans_dates(self) -> None:
        first_range = (date(2026, 12, 24), date(2026, 12, 26))
        second_range = (date(2027, 1, 9), date(2027, 1, 10))
        first_baseline = self.first_dated.model_copy(
            update={"start_date": first_range[0], "end_date": first_range[1]}
        )
        second_baseline = self.second_dated.model_copy(
            update={"start_date": date(2027, 1, 8), "end_date": second_range[0]}
        )
        previous = self.previous.model_copy(update={"plans": (first_baseline, second_baseline)})
        edit = PlanChatInput(plan_index=2, start_date=second_range[0], end_date=second_range[1])
        for text in (
            "Giữ nguyên kế hoạch thứ 1 từ 24/12/2026 đến 26/12/2026, còn kế hoạch thứ 2 dời một ngày.",
            "Giữ nguyên Đà Lạt từ 24/12/2026 đến 26/12/2026, còn Nha Trang dời 1 ngày",
        ):
            with self.subTest(text=text):
                intake = await extract_plans(self.runtime(edit), self.registry, text, previous)
                first, second = intake.plans
                self.assertEqual(first, first_baseline)
                self.assertEqual(plan_dates(second), second_range)
                self.assertEqual(second.stated_duration_days, 2)

    async def test_single_template_with_multiple_variations_is_a_multi_plan_intake(self) -> None:
        previous = self.previous.model_copy(update={"plans": (self.first_dated,)})
        edit = PlanChatInput(
            plan_index=2, start_date=date(2026, 12, 21), end_date=date(2026, 12, 23)
        )
        intake = await extract_plans(
            self.runtime(edit),
            self.registry,
            "Giữ nguyên phương án đầu từ 20/12/2026 đến 22/12/2026, dời phương án sau một ngày",
            previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), plan_dates(edit))

    async def test_reversed_indexed_patches_clear_stale_duration_after_partial_date_edit(
        self,
    ) -> None:
        edit = PlanChatInput(plan_index=2, end_date=date(2027, 1, 7))
        intake = await extract_plans(
            self.runtime(edit, PlanChatInput(plan_index=1)),
            self.registry,
            "Giữ nguyên kế hoạch 1 từ 20/12/2026 đến 22/12/2026, kéo dài kế hoạch 2 thêm hai ngày",
            self.previous,
        )
        first, second = intake.plans
        self.assertEqual(first, self.first_dated)
        self.assertEqual(plan_dates(second), (_SECOND[0], edit.end_date))
        self.assertIsNone(second.stated_duration_days)

    async def test_system_prompt_explains_date_isolation_sharing_and_duration(self) -> None:
        await extract_plans(
            self.runtime(self.first, self.second), self.registry, "Plan trips", None
        )
        system = self.model.messages[0]
        self.assertIsInstance(system, SystemMessage)
        prompt = str(system.content)
        self.assertIn("Assign dates only to the specific plan whose clause states them", prompt)
        self.assertIn("unless the user explicitly says the plans share dates", prompt)
        self.assertIn(
            "assign it to each shared plan unless that plan specifies its own timing", prompt
        )
        self.assertIn("leave stated_duration_days null if it conflicts", prompt)
