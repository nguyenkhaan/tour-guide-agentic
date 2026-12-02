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

    async def test_shared_dates_apply_only_in_the_absence_of_local_dates(self) -> None:
        for text, expected in (
            ("Đà Lạt và Nha Trang cùng từ 20/12/2026 đến 22/12/2026", (_FIRST, _FIRST)),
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
