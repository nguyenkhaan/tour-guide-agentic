import json
import unittest
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableLambda
from pydantic import BaseModel

from src.agentic.memory.contract import UserPreferenceSnapshot
from src.agentic.model.contract import StructuredRunnable
from src.agentic.model.structured_output import strict_json_schema
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import AgentRuntime
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent
from src.agentic.workflows.intake.contract import ExtractedTravelers
from src.agentic.workflows.plan_chat.contract import (
    ChatPlanState,
    PlanChatDecision,
    PlanChatExtraction,
    PlanChatInput,
)
from src.agentic.workflows.plan_chat.graph import run_plan_chat
from src.agentic.workflows.plan_chat.nodes import extract_plans, resolve_plan
from src.services.destination_registry import DestinationRegistry
from src.shared.trip_profile_dto import BudgetVnd, LodgingPreference

ACCOMMODATION = "da-lat:poi:027"
CAFE = "da-lat:poi:024"
LAKE = "da-lat:poi:009"
PALACE = "da-lat:poi:003"
OTHER_DESTINATION_ACCOMMODATION = "nha-trang:poi:026"
OTHER_DESTINATION_POI = "nha-trang:poi:001"


class FixedModel:
    def __init__(self, response: PlanChatDecision) -> None:
        self.response = response
        self.messages: list[BaseMessage] = []

    def structured(self, schema: type[BaseModel]) -> StructuredRunnable:
        return RunnableLambda(self.respond)

    def respond(self, messages: list[BaseMessage]) -> PlanChatDecision:
        self.messages = messages
        return self.response


async def discard_trace(event: TraceEvent) -> None:
    return None


class ChatPlanLlmFirstTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.registry = DestinationRegistry()

    def runtime(self, decision: PlanChatDecision) -> AgentRuntime:
        context = AuthenticatedRunContext(user_id="synthetic-owner", trip_id=None)
        self.model = FixedModel(decision)
        return AgentRuntime(
            context, self.model, TraceRecorder(context, discard_trace), "fake", "fixed"
        )

    async def test_proposal_action_defaults_and_is_stripped_without_pending_proposal(self) -> None:
        decision = PlanChatDecision(
            intent="planning",
            proposal_action="approve",
            plans=(PlanChatInput(requested_destination="Da Lat"),),
        )

        intake = await extract_plans(self.runtime(decision), self.registry, "ok", None)

        self.assertIsNone(intake.proposal_action)
        self.assertIsNone(
            PlanChatDecision(intent="knowledge").proposal_action,
            "existing callers stay compatible",
        )

    async def test_revise_forces_planning_and_adjacent_action_is_preserved(self) -> None:
        decision = PlanChatDecision(intent="knowledge", proposal_action="revise")

        intake = await extract_plans(
            self.runtime(decision),
            self.registry,
            "đổi ngân sách thành 4 triệu",
            None,
            "awaiting_approval_adjacent",
        )

        self.assertEqual(intake.proposal_action, "revise")
        self.assertEqual(intake.intent, "planning")

    async def test_immediate_actions_skip_preference_reads_and_plan_resolution(self) -> None:
        plan = PlanChatInput(requested_destination="Dalat")
        cases = (
            (
                "chốt kế hoạch nhé",
                PlanChatDecision(intent="planning", proposal_action="approve", plans=(plan,)),
            ),
            (
                "bỏ qua nhé",
                PlanChatDecision(intent="planning", proposal_action="cancel", plans=(plan,)),
            ),
        )
        for message, decision in cases:
            with self.subTest(action=decision.proposal_action):
                read_preferences = AsyncMock(return_value=UserPreferenceSnapshot())

                intake, resolved = await run_plan_chat(
                    self.runtime(decision),
                    self.registry,
                    message,
                    None,
                    "vi",
                    read_preferences,
                    pending_proposal_status="awaiting_approval_adjacent",
                )

                self.assertEqual(intake.proposal_action, decision.proposal_action)
                self.assertEqual(resolved, ())
                read_preferences.assert_not_awaited()

    async def test_lodging_survives_and_validates_directly_against_accommodation_catalog(
        self,
    ) -> None:
        request = PlanChatInput(
            requested_destination="Dalat",
            travelers=ExtractedTravelers(adults=2),
            budget_vnd=BudgetVnd(total=5_000_000),
            start_date=date(2027, 1, 10),
            end_date=date(2027, 1, 11),
            preferred_poi_ids=[CAFE],
            lodging=LodgingPreference(mode="selected", accommodation_poi_id=ACCOMMODATION),
        )
        decision = PlanChatDecision(intent="planning", plans=(request,))

        intake = await extract_plans(
            self.runtime(decision), self.registry, "ở homestay giúp mình", None
        )
        resolved = resolve_plan(
            intake.plans[0], UserPreferenceSnapshot(), self.registry, "vi", 1, 1
        )

        self.assertEqual(resolved.profile.destination_id, "da-lat")
        self.assertEqual(resolved.profile.preferred_poi_ids, [CAFE])
        assert resolved.profile.lodging is not None
        self.assertEqual(resolved.profile.lodging.accommodation_poi_id, ACCOMMODATION)

        for invalid_lodging_id in (CAFE, OTHER_DESTINATION_ACCOMMODATION, "da-lat:poi:invented"):
            with self.subTest(accommodation_poi_id=invalid_lodging_id):
                invalid = intake.plans[0].model_copy(
                    update={
                        "lodging": LodgingPreference(
                            mode="selected", accommodation_poi_id=invalid_lodging_id
                        )
                    }
                )
                invalid_profile = resolve_plan(
                    invalid, UserPreferenceSnapshot(), self.registry, "vi", 1, 1
                ).profile
                self.assertEqual(invalid_profile.destination_id, "da-lat")
                self.assertEqual(invalid_profile.preferred_poi_ids, [CAFE])
                self.assertIsNone(invalid_profile.lodging)

    def test_poi_allowlist_rejects_each_invalid_entry_in_isolation(self) -> None:
        for invalid_poi_id in (CAFE, OTHER_DESTINATION_POI, "da-lat:poi:invented"):
            with self.subTest(invalid_poi_id=invalid_poi_id):
                plan = PlanChatInput(
                    requested_destination="Dalat",
                    destination_id="da-lat",
                    travelers=ExtractedTravelers(adults=2),
                    budget_vnd=BudgetVnd(total=5_000_000),
                    start_date=date(2027, 1, 10),
                    end_date=date(2027, 1, 11),
                    preferred_poi_ids=[CAFE, invalid_poi_id],
                    lodging=LodgingPreference(mode="none"),
                )

                resolved = resolve_plan(plan, UserPreferenceSnapshot(), self.registry, "vi", 1, 1)

                self.assertEqual(resolved.profile.preferred_poi_ids, [CAFE])

    async def test_lodging_is_dropped_without_a_valid_destination_catalog(self) -> None:
        request = PlanChatInput(
            lodging=LodgingPreference(mode="selected", accommodation_poi_id=ACCOMMODATION),
            preferred_poi_ids=[ACCOMMODATION],
        )

        resolved = resolve_plan(request, UserPreferenceSnapshot(), self.registry, "en", 1, 1)

        self.assertIsNone(resolved.profile.destination_id)
        self.assertEqual(resolved.profile.preferred_poi_ids, [])
        self.assertIsNone(resolved.profile.lodging)

    async def test_per_plan_pois_come_from_the_llm_without_named_poi_scraping(self) -> None:
        first = PlanChatInput(
            requested_destination="Da Lat",
            preferred_poi_ids=["da-lat:poi:003"],
        )
        second = PlanChatInput(
            requested_destination="Nha Trang", preferred_poi_ids=[OTHER_DESTINATION_POI]
        )
        decision = PlanChatDecision(intent="planning", plan_count=2, plans=(first, second))

        intake = await extract_plans(
            self.runtime(decision),
            self.registry,
            "Kế hoạch 1 đi Dinh Bảo Đại, đừng đi Hồ Xuân Hương. Kế hoạch 2 đi Tháp Bà Ponagar.",
            None,
        )

        self.assertEqual(intake.plans[0].preferred_poi_ids, ["da-lat:poi:003"])
        self.assertEqual(intake.plans[1].preferred_poi_ids, [OTHER_DESTINATION_POI])
        self.assertNotIn("da-lat:poi:009", intake.plans[0].preferred_poi_ids)

    async def test_removing_the_only_preferred_stop_clears_only_the_targeted_plan(self) -> None:
        previous = PlanChatExtraction(
            intent="planning",
            plan_count=2,
            plans=(
                PlanChatInput(requested_destination="Da Lat", preferred_poi_ids=["da-lat:poi:003"]),
                PlanChatInput(
                    requested_destination="Nha Trang", preferred_poi_ids=[OTHER_DESTINATION_POI]
                ),
            ),
        )
        decision = PlanChatDecision(
            intent="planning",
            proposal_action="revise",
            plans=(PlanChatInput(plan_index=1, preferred_poi_ids=[]),),
        )

        revised = await extract_plans(
            self.runtime(decision),
            self.registry,
            "Kế hoạch 1 bỏ hết các điểm muốn ghé nhé.",
            previous,
            "awaiting_approval_adjacent",
        )

        self.assertEqual(revised.plans[0].preferred_poi_ids, [])
        self.assertEqual(revised.plans[1].preferred_poi_ids, [OTHER_DESTINATION_POI])

    async def test_unrelated_revision_preserves_preferred_stops(self) -> None:
        previous = PlanChatExtraction(
            intent="planning", plans=(PlanChatInput(preferred_poi_ids=[CAFE]),)
        )
        decision = PlanChatDecision.model_validate(
            {
                "intent": "planning",
                "proposal_action": "revise",
                "plans": [{"budget_vnd": {"total": 4_000_000}, "preferred_poi_ids": None}],
            }
        )

        revised = await extract_plans(
            self.runtime(decision),
            self.registry,
            "đổi ngân sách thành 4 triệu",
            previous,
            "awaiting_approval_adjacent",
        )

        self.assertEqual(revised.plans[0].preferred_poi_ids, [CAFE])
        self.assertEqual(revised.plans[0].budget_vnd.total, 4_000_000)

    def test_poi_deltas_are_in_the_model_schema_but_not_serialized(self) -> None:
        plan_schema = strict_json_schema(PlanChatDecision)["$defs"]["PlanChatInput"]
        state = ChatPlanState(
            intake=PlanChatExtraction(
                intent="planning",
                plans=(PlanChatInput(added_poi_ids=[LAKE], removed_poi_ids=[PALACE]),),
            ),
            expires_at=datetime.now(UTC),
        )
        serialized = state.model_dump(mode="json")
        restored = ChatPlanState.model_validate(serialized)
        for field in ("added_poi_ids", "removed_poi_ids"):
            with self.subTest(field=field):
                self.assertIn(field, plan_schema["required"])
                self.assertNotIn(field, serialized["intake"]["plans"][0])
                self.assertEqual(getattr(restored.intake.plans[0], field), [])

    async def test_first_turn_combines_positive_stops_before_removals(self) -> None:
        decision = PlanChatDecision(
            intent="planning",
            plans=(
                PlanChatInput(
                    preferred_poi_ids=[PALACE, CAFE],
                    added_poi_ids=[CAFE, LAKE, PALACE],
                    removed_poi_ids=[PALACE],
                ),
            ),
        )

        intake = await extract_plans(
            self.runtime(decision),
            self.registry,
            "Ghé quán cà phê và Hồ Xuân Hương, đừng đi Dinh Bảo Đại.",
            None,
        )

        self.assertEqual(intake.plans[0].preferred_poi_ids, [CAFE, LAKE])
        self.assertEqual(intake.plans[0].added_poi_ids, [])
        self.assertEqual(intake.plans[0].removed_poi_ids, [])

    async def test_poi_revisions_only_change_the_target_plan(self) -> None:
        remove = "Sửa kế hoạch số 1: bỏ Dinh Bảo Đại khỏi các điểm muốn ghé nhé."
        for question, baseline, edit, expected in (
            (remove, [PALACE], PlanChatInput(plan_index=1, removed_poi_ids=[PALACE]), []),
            (remove, [PALACE, CAFE], PlanChatInput(plan_index=1, removed_poi_ids=[PALACE]), [CAFE]),
            (
                "Sửa kế hoạch số 1: bỏ Dinh Bảo Đại và thêm Hồ Xuân Hương.",
                [PALACE, CAFE],
                PlanChatInput(plan_index=1, added_poi_ids=[LAKE], removed_poi_ids=[PALACE]),
                [CAFE, LAKE],
            ),
            (
                "Kế hoạch số 1 ghé thêm Hồ Xuân Hương.",
                [PALACE, CAFE],
                PlanChatInput(plan_index=1, added_poi_ids=[LAKE]),
                [PALACE, CAFE, LAKE],
            ),
            (
                "Sửa kế hoạch số 1: chỉ đi Hồ Xuân Hương thôi.",
                [PALACE, CAFE],
                PlanChatInput(plan_index=1, preferred_poi_ids=[LAKE]),
                [LAKE],
            ),
            (
                "Bỏ hết các điểm ưu tiên ở kế hoạch số 1.",
                [PALACE, CAFE],
                PlanChatInput(plan_index=1, preferred_poi_ids=[]),
                [],
            ),
        ):
            with self.subTest(question=question, baseline=baseline):
                previous = PlanChatExtraction(
                    intent="planning",
                    plan_count=2,
                    plans=(
                        PlanChatInput(preferred_poi_ids=baseline),
                        PlanChatInput(preferred_poi_ids=[OTHER_DESTINATION_POI]),
                    ),
                )
                decision = PlanChatDecision(
                    intent="planning",
                    proposal_action="revise",
                    plans=(edit,),
                )

                revised = await extract_plans(
                    self.runtime(decision),
                    self.registry,
                    f"{question} Giữ nguyên kế hoạch số 2.",
                    previous,
                    "awaiting_approval_adjacent",
                )

                self.assertEqual(revised.plans[0].preferred_poi_ids, expected)
                self.assertEqual(revised.plans[1], previous.plans[1])
                self.assertEqual(revised.plans[0].added_poi_ids, [])
                self.assertEqual(revised.plans[0].removed_poi_ids, [])

    async def test_removal_delta_takes_precedence_over_conflicting_replacement(self) -> None:
        previous = PlanChatExtraction(
            intent="planning",
            plan_count=2,
            plans=(
                PlanChatInput(destination_id="da-lat", preferred_poi_ids=[PALACE, CAFE]),
                PlanChatInput(
                    destination_id="nha-trang", preferred_poi_ids=[OTHER_DESTINATION_POI]
                ),
            ),
        )
        decision = PlanChatDecision(
            intent="planning",
            proposal_action="revise",
            plans=(
                PlanChatInput(plan_index=1, preferred_poi_ids=[LAKE], removed_poi_ids=[PALACE]),
            ),
        )

        revised = await extract_plans(
            self.runtime(decision),
            self.registry,
            "Remove Bao Dai Palace from plan 1.",
            previous,
            "awaiting_approval_adjacent",
        )

        self.assertEqual(revised.plans[0].preferred_poi_ids, [CAFE])
        self.assertEqual(revised.plans[1], previous.plans[1])

    async def test_revision_checks_stop_limit_after_catalog_filtering_and_deduplication(
        self,
    ) -> None:
        stops = [
            poi["poi_id"] for poi in self.registry.list_pois("da-lat") if poi["poi_id"] != LAKE
        ]
        second_plan = PlanChatInput(
            destination_id="nha-trang", preferred_poi_ids=[OTHER_DESTINATION_POI]
        )
        for baseline_size, addition, removals, expected in (
            (19, LAKE, [], [*stops[:19], LAKE]),
            (20, LAKE, [], None),
            (20, LAKE, stops[:1], [*stops[1:20], LAKE]),
            (20, stops[0], [], stops[:20]),
            (20, OTHER_DESTINATION_POI, [], stops[:20]),
            (20, "invented", [], stops[:20]),
        ):
            with self.subTest(baseline_size=baseline_size, addition=addition, removals=removals):
                previous = PlanChatExtraction(
                    intent="planning",
                    plan_count=2,
                    plans=(
                        PlanChatInput(
                            destination_id="da-lat", preferred_poi_ids=stops[:baseline_size]
                        ),
                        second_plan,
                    ),
                )
                decision = PlanChatDecision(
                    intent="planning",
                    proposal_action="revise",
                    plans=(
                        PlanChatInput(
                            plan_index=1,
                            added_poi_ids=[addition],
                            removed_poi_ids=removals,
                        ),
                    ),
                )

                revised = await extract_plans(
                    self.runtime(decision),
                    self.registry,
                    "Update the preferred stops on plan 1.",
                    previous,
                    "awaiting_approval_adjacent",
                )

                if expected is None:
                    self.assertEqual(revised.preferred_poi_limit_plan_index, 1)
                    self.assertEqual(revised.plans, ())
                    self.assertNotIn("preferred_poi_limit_plan_index", revised.model_dump())
                else:
                    self.assertIsNone(revised.preferred_poi_limit_plan_index)
                    self.assertEqual(revised.plans[0].preferred_poi_ids, expected)
                    self.assertEqual(revised.plans[1], second_plan)

    async def test_single_token_destination_resolves_but_unspecified_stays_unresolved(self) -> None:
        named = await extract_plans(
            self.runtime(
                PlanChatDecision(
                    intent="planning", plans=(PlanChatInput(requested_destination="Dalat"),)
                )
            ),
            self.registry,
            "Dalat 2 ngày",
            None,
        )
        unspecified = await extract_plans(
            self.runtime(PlanChatDecision(intent="planning", plans=(PlanChatInput(),))),
            self.registry,
            "Lập kế hoạch du lịch 2 ngày cho 2 người",
            None,
        )

        self.assertEqual(named.plans[0].destination_id, "da-lat")
        self.assertIsNone(unspecified.plans[0].requested_destination)
        self.assertIsNone(unspecified.plans[0].destination_id)

    async def test_dates_lodging_and_title_keep_structured_values_without_regex_overrides(
        self,
    ) -> None:
        request = PlanChatInput(
            requested_destination="Đà Lạt",
            title="Romantic escape",
            start_date=date(2027, 2, 1),
            end_date=date(2027, 2, 4),
            stated_duration_days=4,
            lodging=LodgingPreference(mode="auto"),
        )

        intake = await extract_plans(
            self.runtime(PlanChatDecision(intent="planning", plans=(request,))),
            self.registry,
            "Lập kế hoạch từ 20/12/2026 đến 22/12/2026, tự đặt phòng",
            None,
        )

        plan = intake.plans[0]
        self.assertEqual((plan.start_date, plan.end_date), (date(2027, 2, 1), date(2027, 2, 4)))
        self.assertEqual(plan.stated_duration_days, 4)
        self.assertEqual(plan.title, "Romantic escape")
        assert plan.lodging is not None
        self.assertEqual(plan.lodging.mode, "auto")

    async def test_initial_prompt_collects_requested_stops_alongside_exclusions(self) -> None:
        await extract_plans(
            self.runtime(PlanChatDecision(intent="planning")),
            self.registry,
            "Muốn ghé Dinh III Bảo Đại và Vcafe, không ghé Hồ Xuân Hương.",
            None,
        )

        data = json.loads(self.model.messages[1].content)
        prompt = str(self.model.messages[0].content)
        self.assertIsNone(data["previous_user_requirements"])
        self.assertIn("every explicitly requested stop", prompt)
        self.assertIn("every negated or excluded stop", prompt)
        self.assertIn(f'preferred_poi_ids=["{PALACE}", "{CAFE}"]', prompt)
        self.assertIn(f'added_poi_ids=[], removed_poi_ids=["{LAKE}"]', prompt)
        self.assertNotIn("preferred_poi_ids null", prompt)
        self.assertNotIn("preferred_poi_ids=null", prompt)
        self.assertNotIn("incremental", prompt)

    async def test_prompt_contains_catalog_pending_status_and_llm_first_grounding(self) -> None:
        previous = PlanChatExtraction(
            intent="planning", plans=(PlanChatInput(requested_destination="Dalat"),)
        )
        await extract_plans(
            self.runtime(PlanChatDecision(intent="knowledge")),
            self.registry,
            "ok cảm ơn",
            previous,
            "awaiting_approval_interrupted",
        )

        data = json.loads(self.model.messages[1].content)
        prompt = str(self.model.messages[0].content)
        self.assertEqual(data["pending_proposal_status"], "awaiting_approval_interrupted")
        self.assertIn("da-lat", data["poi_catalog"])
        self.assertIn(ACCOMMODATION, [row[0] for row in data["poi_catalog"]["da-lat"]])
        self.assertIn("Use added_poi_ids for stops the user asks to add", prompt)
        self.assertIn("Use removed_poi_ids for named stops to remove", prompt)
        self.assertNotIn("every explicitly requested stop", prompt)
        self.assertIn("negated or excluded stops in preferred_poi_ids or added_poi_ids", prompt)
        self.assertIn("preferred_poi_ids=null, added_poi_ids=[]", prompt)
        self.assertIn('preferred_poi_ids=null, added_poi_ids=["da-lat:poi:009"]', prompt)
        self.assertIn('preferred_poi_ids=["da-lat:poi:009"], added_poi_ids=[]', prompt)
        self.assertIn("Leave requested_destination null if unspecified", prompt)
        self.assertIn("tự đặt phòng rồi", prompt)
        self.assertIn("không cần lưu trú", prompt)
