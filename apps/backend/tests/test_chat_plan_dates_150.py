import unittest
from datetime import date

from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.model.contract import StructuredRunnable
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import (
    PlanChatDecision,
    PlanChatExtraction,
    PlanChatInput,
)
from src.agentic.workflows.plan_chat.graph import run_plan_chat
from src.agentic.workflows.plan_chat.nodes import extract_plans, resolve_plan
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference

_FIRST = (date(2026, 12, 20), date(2026, 12, 22))
_SECOND = (date(2027, 1, 4), date(2027, 1, 5))
_NO_DATES = (None, None)


class FixedModel:
    def __init__(self, response: PlanChatDecision) -> None:
        self.response = response

    def structured(self, schema: type[BaseModel]) -> StructuredRunnable:
        return RunnableLambda(lambda _: self.response)


def plan_dates(plan: PlanChatInput) -> tuple[date | None, date | None]:
    return plan.start_date, plan.end_date


async def read_preferences(destination_id: str | None) -> UserPreferenceSnapshot:
    return UserPreferenceSnapshot()


async def discard_trace(event: TraceEvent) -> None:
    return None


class ChatPlanDateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.registry = DestinationRegistry()
        self.destinations = (
            PlanChatInput(requested_destination="Đà Lạt", destination_id="da-lat"),
            PlanChatInput(requested_destination="Nha Trang", destination_id="nha-trang"),
        )

    def runtime(self, *plans: PlanChatInput, count: int | None = None) -> AgentRuntime:
        context = AuthenticatedRunContext(user_id="test-user", trip_id=None)
        decision = PlanChatDecision(intent="planning", plans=plans, plan_count=count)
        return AgentRuntime(
            context, FixedModel(decision), TraceRecorder(context, discard_trace), "fake", "fixed"
        )

    async def test_unnumbered_and_numbered_ranges_are_isolated(self) -> None:
        first = "đi Đà Lạt từ 20/12/2026 đến 22/12/2026"
        second = "đi Nha Trang từ 2027-01-04 đến 2027-01-05"
        for text in (
            f"Tạo 2 kế hoạch: {first} và {second}",
            f"Create two plans: {first} and {second}",
            "Đà Lạt between 20/12/2026 and 22/12/2026 and from 2027-01-04 to 2027-01-05 visit Nha Trang",
            f"Tạo 2 kế hoạch: {first}, còn {second}",
            f"{first}; {second}",
            f"{first}\n{second}",
            f"Kế hoạch 1: {first} Kế hoạch 2: {second}",
            f"Chuyến 1: {first} Chuyến 2: {second}",
            f"Plan 1: {first} Plan 2: {second}",
            f"1.\n{first}\n2.\n{second}",
            f"{first} {second}",
            *(
                f"Tạo 2 kế hoạch:\n{marker1} {first}\n{marker2} {second}"
                for marker1, marker2 in (
                    ("-", "-"),
                    ("*", "*"),
                    ("\u2022", "\u2022"),
                    ("1.", "2."),
                    ("1)", "2)"),
                )
            ),
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(*self.destinations), self.registry, text, None
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_missing_dates_still_trigger_clarification_in_workflow(self) -> None:
        complete_except_dates = tuple(
            plan.model_copy(
                update={
                    "travelers": ExtractedTravelers(adults=2),
                    "budget_vnd": BudgetVnd(total=5_000_000),
                    "lodging": LodgingPreference(mode="auto"),
                }
            )
            for plan in self.destinations
        )
        intake, resolved = await run_plan_chat(
            self.runtime(*complete_except_dates),
            self.registry,
            "Tạo 2 kế hoạch cho 2 người, mỗi kế hoạch ngân sách 5 triệu ở auto: "
            "đi Đà Lạt từ 20/12/2026 đến 22/12/2026, còn đi Nha Trang",
            None,
            "vi",
            read_preferences,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _NO_DATES))
        self.assertEqual(len(resolved), 2)
        self.assertFalse(resolved[0].profile.missing_info)
        self.assertEqual(set(resolved[1].profile.missing_info), {"dates"})
        self.assertRegex(" ".join(resolved[1].questions).casefold(), r"ngày|thời gian")

    async def test_resolved_duration_and_relative_dates_are_not_overwritten(self) -> None:
        for first_clause, second_clause in (
            ("20/12/2026 đến 22/12/2026", "tuần sau 2 ngày"),
            ("20/12/2026 trong 3 ngày", "04/01/2027 trong 2 ngày"),
        ):
            with self.subTest(first_clause=first_clause, second_clause=second_clause):
                first, second = self.destinations
                intake = await extract_plans(
                    self.runtime(
                        first.model_copy(update={"start_date": _FIRST[0], "end_date": _FIRST[1]}),
                        second.model_copy(
                            update={"start_date": _SECOND[0], "end_date": _SECOND[1]}
                        ),
                    ),
                    self.registry,
                    f"Đi Đà Lạt {first_clause} và đi Nha Trang {second_clause}",
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_adjacent_starts_with_durations_preserve_resolved_ranges(self) -> None:
        first, second = self.destinations
        for text in (
            "Create two plans: 3 days in Đà Lạt from 20/12/2026 and 04/01/2027 for 2 days in Nha Trang",
            "Create two plans: 3 days in Đà Lạt from 20/12/2026 with spouse and child and 04/01/2027 for 2 days in Nha Trang",
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(
                        first.model_copy(
                            update={
                                "start_date": _FIRST[0],
                                "end_date": _FIRST[1],
                                "stated_duration_days": 3,
                            }
                        ),
                        second.model_copy(
                            update={
                                "start_date": _SECOND[0],
                                "end_date": _SECOND[1],
                                "stated_duration_days": 2,
                            }
                        ),
                    ),
                    self.registry,
                    text,
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))
                self.assertEqual(tuple(plan.stated_duration_days for plan in intake.plans), (3, 2))

    async def test_incidental_conjunction_does_not_hide_date_first_plan_boundary(self) -> None:
        for text in (
            "Đà Lạt from 20/12/2026 to 22/12/2026 with my spouse and child and from 04/01/2027 to 05/01/2027 visit Nha Trang",
            "Đà Lạt from 20/12/2026 to 22/12/2026 with my spouse and child and 04/01/2027 to 05/01/2027 visit Nha Trang",
            "Đi Đà Lạt và đi ăn tối từ 20/12/2026 đến 22/12/2026; đi Nha Trang từ 04/01/2027 đến 05/01/2027",
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(*self.destinations),
                    self.registry,
                    text,
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND))

    async def test_local_traveling_together_cue_does_not_share_plan_dates(self) -> None:
        complete_except_dates = tuple(
            plan.model_copy(
                update={
                    "travelers": ExtractedTravelers(adults=2),
                    "budget_vnd": BudgetVnd(total=5_000_000),
                    "lodging": LodgingPreference(mode="auto"),
                }
            )
            for plan in self.destinations
        )
        for first, second in (("Kế hoạch 1:", "Kế hoạch 2:"), ("1.", "2.")):
            with self.subTest(first=first):
                intake, resolved = await run_plan_chat(
                    self.runtime(*complete_except_dates),
                    self.registry,
                    f"Tạo 2 kế hoạch, ngân sách 5 triệu mỗi kế hoạch, ở auto: {first} Đà Lạt, gia đình đi cùng từ 20/12/2026 đến 22/12/2026; {second} Nha Trang đi một mình, chưa biết ngày",
                    None,
                    "vi",
                    read_preferences,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _NO_DATES))
                self.assertFalse(resolved[0].profile.missing_info)
                self.assertEqual(set(resolved[1].profile.missing_info), {"dates"})
                self.assertRegex(" ".join(resolved[1].questions).casefold(), r"ngày|thời gian")
                self.assertIsNone(resolved[1].spec)

    async def test_unmarked_local_together_cue_does_not_fill_missing_first_plan_dates(self) -> None:
        complete_except_dates = tuple(
            plan.model_copy(
                update={
                    "travelers": ExtractedTravelers(adults=2),
                    "budget_vnd": BudgetVnd(total=5_000_000),
                    "lodging": LodgingPreference(mode="auto"),
                }
            )
            for plan in self.destinations
        )
        for text in (
            "Đi Đà Lạt; đi Nha Trang gia đình cùng từ 04/01/2027 đến 05/01/2027",
            "Đi Đà Lạt; đi Nha Trang cùng từ 04/01/2027 đến 05/01/2027",
        ):
            with self.subTest(text=text):
                intake, resolved = await run_plan_chat(
                    self.runtime(*complete_except_dates),
                    self.registry,
                    text,
                    None,
                    "vi",
                    read_preferences,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), (_NO_DATES, _SECOND))
                self.assertEqual(set(resolved[0].profile.missing_info), {"dates"})
                self.assertRegex(" ".join(resolved[0].questions).casefold(), r"ngày|thời gian")
                self.assertIsNone(resolved[0].spec)
                self.assertFalse(resolved[1].profile.missing_info)

    async def test_traveling_together_before_first_destination_still_asks_for_second_dates(
        self,
    ) -> None:
        complete_except_dates = tuple(
            plan.model_copy(
                update={
                    "travelers": ExtractedTravelers(adults=2),
                    "budget_vnd": BudgetVnd(total=5_000_000),
                    "lodging": LodgingPreference(mode="auto"),
                }
            )
            for plan in self.destinations
        )
        intake, resolved = await run_plan_chat(
            self.runtime(*complete_except_dates),
            self.registry,
            "Tạo hai kế hoạch: gia đình đi cùng từ 20/12/2026 đến 22/12/2026 ở Đà Lạt; "
            "Nha Trang chưa biết ngày. Mỗi chuyến 2 người, ngân sách 5 triệu, chỗ ở auto.",
            None,
            "vi",
            read_preferences,
        )

        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _NO_DATES))
        self.assertFalse(resolved[0].profile.missing_info)
        self.assertEqual(set(resolved[1].profile.missing_info), {"dates"})
        self.assertRegex(" ".join(resolved[1].questions).casefold(), r"ngày|thời gian")
        self.assertIsNone(resolved[1].spec)

    async def test_same_dates_in_second_clause_reuse_the_first_range(self) -> None:
        intake = await extract_plans(
            self.runtime(*self.destinations),
            self.registry,
            "Create two plans: Đà Lạt from 20/12/2026 to 22/12/2026 "
            "and Nha Trang on the same dates",
            None,
        )

        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _FIRST))

    async def test_vietnamese_date_references_use_only_an_unambiguous_range(self) -> None:
        first, second = self.destinations
        resolved_second = second.model_copy(
            update={"start_date": _SECOND[0], "end_date": _SECOND[1]}
        )
        for cue in ("cùng ngày", "cùng thời gian", "cùng khoảng thời gian", "cung ngay"):
            for target, expected in ((second, _FIRST), (resolved_second, _SECOND)):
                with self.subTest(cue=cue, expected=expected):
                    intake = await extract_plans(
                        self.runtime(first, target),
                        self.registry,
                        f"Đà Lạt từ 20/12/2026 đến 22/12/2026; Nha Trang {cue}",
                        None,
                    )
                    self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, expected))

        intake = await extract_plans(
            self.runtime(first, first, second),
            self.registry,
            "1. Đà Lạt từ 20/12/2026 đến 22/12/2026\n"
            "2. Đà Lạt từ 04/01/2027 đến 05/01/2027\n"
            "3. Nha Trang cùng ngày",
            None,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _SECOND, _NO_DATES))

    async def test_colons_and_conjunctions_preserve_date_cue_scope(self) -> None:
        for text, expected in (
            (
                "Tạo hai kế hoạch: Đà Lạt: cùng từ 20/12/2026 đến 22/12/2026; Nha Trang",
                (_FIRST, _NO_DATES),
            ),
            (
                "Đà Lạt cho một người và Nha Trang cùng từ 20/12/2026 đến 22/12/2026",
                (_NO_DATES, _FIRST),
            ),
            (
                "Create two plans on the same dates: 20/12/2026 to 22/12/2026 for Đà Lạt and Nha Trang",
                (_FIRST, _FIRST),
            ),
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(*self.destinations), self.registry, text, None
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), expected)

    async def test_shared_default_preserves_separately_resolved_relative_exception(self) -> None:
        weekend = (date(2026, 12, 5), date(2026, 12, 6))
        first, second = self.destinations
        intake = await extract_plans(
            self.runtime(
                first.model_copy(
                    update={
                        "start_date": weekend[0],
                        "end_date": weekend[1],
                        "stated_duration_days": 2,
                    }
                ),
                second,
            ),
            self.registry,
            "Both plans run from 20/12/2026 to 22/12/2026:\n1. Đà Lạt this weekend instead\n2. Nha Trang",
            None,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (weekend, _FIRST))
        self.assertEqual(intake.plans[0].stated_duration_days, 2)

    async def test_edit_ranges_bind_to_named_indexes_independently_of_patch_order(self) -> None:
        previous = PlanChatExtraction(
            intent="planning",
            plan_count=2,
            plans=(
                self.destinations[0].model_copy(
                    update={
                        "start_date": _FIRST[0],
                        "end_date": _FIRST[1],
                        "stated_duration_days": 3,
                    }
                ),
                self.destinations[1].model_copy(
                    update={
                        "start_date": date(2026, 12, 27),
                        "end_date": date(2026, 12, 28),
                        "stated_duration_days": 2,
                    }
                ),
            ),
        )
        for indexes in ((1, 2), (2, 1), (2,), (1,)):
            for message in (
                "Change plan 2 to 04/01/2027 through 05/01/2027 and keep plan 1 unchanged",
                "Change plan 2 to 04/01/2027 through 05/01/2027 and keep plan 1 on 20/12/2026 through 22/12/2026 unchanged",
                "Keep plan 1 unchanged and change 04/01/2027 through 05/01/2027 for plan 2",
            ):
                with self.subTest(indexes=indexes, message=message):
                    intake = await extract_plans(
                        self.runtime(*(PlanChatInput(plan_index=index) for index in indexes)),
                        self.registry,
                        message,
                        previous,
                    )
                    self.assertEqual(intake.plans[0], previous.plans[0])
                    if 2 not in indexes:
                        self.assertEqual(intake.plans[1], previous.plans[1])
                    self.assertEqual(
                        plan_dates(intake.plans[1]),
                        _SECOND if 2 in indexes else plan_dates(previous.plans[1]),
                    )

        single_destination_patch = await extract_plans(
            self.runtime(PlanChatInput(plan_index=2, travelers=ExtractedTravelers(adults=3))),
            self.registry,
            "Keep Đà Lạt on 20/12/2026 through 22/12/2026 and change Nha Trang to 3 adults",
            previous,
        )
        self.assertEqual(single_destination_patch.plans[0], previous.plans[0])
        self.assertEqual(
            plan_dates(single_destination_patch.plans[1]),
            plan_dates(previous.plans[1]),
        )
        self.assertEqual(single_destination_patch.plans[1].stated_duration_days, 2)
        self.assertEqual(
            single_destination_patch.plans[1].travelers,
            ExtractedTravelers(adults=3),
        )

    async def test_shared_dates_apply_only_in_the_absence_of_local_dates(self) -> None:
        for text, expected in (
            ("Đà Lạt và Nha Trang cùng từ 20/12/2026 đến 22/12/2026", (_FIRST, _FIRST)),
            (
                "Cùng từ 20/12/2026 đến 22/12/2026: Đà Lạt và Nha Trang",
                (_FIRST, _FIRST),
            ),
            (
                "Both plans are from 20/12/2026 to 22/12/2026: Đà Lạt and Nha Trang",
                (_FIRST, _FIRST),
            ),
            ("Đà Lạt and Nha Trang, same dates: 20/12/2026 to 22/12/2026", (_FIRST, _FIRST)),
            (
                "Cả 2 kế hoạch đều từ 20/12/2026 đến 22/12/2026: Đà Lạt và Nha Trang",
                (_FIRST, _FIRST),
            ),
            ("20/12/2026 đến 22/12/2026:\n1. Đà Lạt\n2. Nha Trang", (_FIRST, _FIRST)),
            ("20/12/2026 đến 22/12/2026:\n- Đà Lạt\n- Nha Trang", (_FIRST, _FIRST)),
            (
                "All plans from 20/12/2026 to 22/12/2026:\n1. Đà Lạt\n2. Nha Trang from 2027-01-04 to 2027-01-05",
                (_FIRST, _SECOND),
            ),
            (
                "All plans from 20/12/2026 to 22/12/2026:\n1. Đà Lạt\n2. Nha Trang starts 2027-01-04",
                (_FIRST, _NO_DATES),
            ),
        ):
            with self.subTest(text=text):
                intake = await extract_plans(
                    self.runtime(*self.destinations), self.registry, text, None
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), expected)

    async def test_explicit_vietnamese_group_reference_shares_dates(self) -> None:
        intake = await extract_plans(
            self.runtime(*self.destinations),
            self.registry,
            "Tạo hai kế hoạch, cả hai đều từ 20/12/2026 đến 22/12/2026: Đà Lạt và Nha Trang.",
            None,
        )

        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _FIRST))

    async def test_trailing_vietnamese_group_reference_shares_dates(self) -> None:
        intake = await extract_plans(
            self.runtime(*self.destinations),
            self.registry,
            "Tạo hai kế hoạch: đi Đà Lạt và đi Nha Trang; cả hai đều từ 20/12/2026 đến 22/12/2026.",
            None,
        )

        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _FIRST))

    async def test_vietnamese_group_cue_variants_preserve_local_scope(self) -> None:
        for heading, cue, expected in (
            ("Tạo hai kế hoạch", "cả 2 đều", (_FIRST, _SECOND)),
            ("Tạo hai chuyến", "cả hai chuyến đều", (_FIRST, _SECOND)),
            ("Tao hai lich trinh", "ca hai deu", (_FIRST, _SECOND)),
            ("Tao 2 plan", "ca 2 plan deu", (_FIRST, _SECOND)),
            ("Tạo ba lịch trình", "cả ba đều", (_FIRST, _SECOND, _FIRST)),
            ("Tạo 3 kế hoạch", "cả 3 lịch trình đều", (_FIRST, _SECOND, _FIRST)),
            ("Tao ba chuyen", "ca ba chuyen deu", (_FIRST, _SECOND, _FIRST)),
            ("Tao 3 ke hoach", "ca 3 deu", (_FIRST, _SECOND, _FIRST)),
        ):
            with self.subTest(cue=cue):
                plans = (*self.destinations, self.destinations[0])[: len(expected)]
                items = "\n1. Đà Lạt\n2. Nha Trang từ 04/01/2027 đến 05/01/2027"
                if len(plans) == 3:
                    items += "\n3. Đà Lạt"
                intake = await extract_plans(
                    self.runtime(*plans),
                    self.registry,
                    f"{heading}, {cue} từ 20/12/2026 đến 22/12/2026:{items}",
                    None,
                )
                self.assertEqual(tuple(map(plan_dates, intake.plans)), expected)

        intake = await extract_plans(
            self.runtime(*self.destinations),
            self.registry,
            "Nhóm hai người đi Đà Lạt, cả hai đều đi từ 20/12/2026 đến 22/12/2026; Nha Trang",
            None,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _NO_DATES))

    async def test_single_plan_and_single_template_variations_keep_date_override(self) -> None:
        for count in (1, 2):
            with self.subTest(count=count):
                intake, resolved = await run_plan_chat(
                    self.runtime(self.destinations[0], count=count),
                    self.registry,
                    "Đi Đà Lạt từ 20/12/2026 đến 22/12/2026",
                    None,
                    "vi",
                    read_preferences,
                )
                self.assertEqual(plan_dates(intake.plans[0]), _FIRST)
                self.assertEqual(len(resolved), count)
                self.assertTrue(all(item.profile.start_date == _FIRST[0] for item in resolved))

    async def test_explicit_variations_of_one_trip_share_its_range(self) -> None:
        intake = await extract_plans(
            self.runtime(self.destinations[0], self.destinations[0]),
            self.registry,
            "Tạo hai phương án đi Đà Lạt từ 20/12/2026 đến 22/12/2026",
            None,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_FIRST, _FIRST))

    async def test_named_edit_target_outweighs_unnumbered_clause_order(self) -> None:
        previous = PlanChatExtraction(intent="planning", plan_count=2, plans=self.destinations)
        intake = await extract_plans(
            self.runtime(PlanChatInput(plan_index=1), PlanChatInput(plan_index=2)),
            self.registry,
            "Đổi kế hoạch 2 từ 20/12/2026 đến 22/12/2026, còn giữ nguyên kế hoạch đầu",
            previous,
        )
        self.assertEqual(tuple(map(plan_dates, intake.plans)), (_NO_DATES, _FIRST))

    async def test_explicit_edits_clear_only_conflicting_baseline_duration(self) -> None:
        previous = PlanChatExtraction(
            intent="planning",
            plan_count=2,
            plans=(
                self.destinations[0].model_copy(update={"stated_duration_days": 2}),
                self.destinations[1].model_copy(
                    update={
                        "start_date": _SECOND[0],
                        "end_date": _SECOND[1],
                        "stated_duration_days": 2,
                    }
                ),
            ),
        )
        for text, edits in (
            ("Đổi kế hoạch 1 từ 20/12/2026 đến 22/12/2026", (PlanChatInput(plan_index=1),)),
            (
                "Đổi ngày đi Đà Lạt từ 20/12/2026 đến 22/12/2026, còn Nha Trang giữ nguyên",
                (
                    PlanChatInput(plan_index=1, requested_destination="Đà Lạt"),
                    PlanChatInput(plan_index=2, requested_destination="Nha Trang"),
                ),
            ),
            (
                "Đổi kế hoạch 1 từ 20/12/2026 đến 22/12/2026",
                (PlanChatInput(plan_index=1), PlanChatInput(plan_index=2)),
            ),
        ):
            with self.subTest(text=text):
                intake = await extract_plans(self.runtime(*edits), self.registry, text, previous)
                self.assertEqual(plan_dates(intake.plans[0]), _FIRST)
                self.assertIsNone(intake.plans[0].stated_duration_days)
                self.assertEqual(intake.plans[1], previous.plans[1])
                resolved = resolve_plan(
                    intake.plans[0], UserPreferenceSnapshot(), self.registry, "vi", 1, 2
                )
                self.assertNotIn("dates", resolved.profile.missing_info)
