# Kiểm tra skill allowlist, contract checker và runner không mở rộng quyền thực thi.
import shutil
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.skills.registry import DEFAULT_SKILLS_ROOT, SkillRegistry
from src.agentic.skills.runner import SkillRunner
from src.agentic.tools.shared.contract import ToolError
from src.agentic.trace.event_recorder import TraceRecorder
from src.agentic.trace.events import TraceEvent


def _context(actor: str = "planner") -> AuthenticatedRunContext:
    return AuthenticatedRunContext(
        user_id="user-a",
        trip_id=uuid4(),
        destination_id="da-lat",
        actor=actor,
    )


class SkillRegistryTests(unittest.TestCase):
    def test_only_reviewed_declarative_skill_is_loaded(self) -> None:
        contracts = SkillRegistry().check_all()
        self.assertEqual(
            [contract.name for contract in contracts],
            ["itinerary-adjustment", "itinerary-planning", "location-qa"],
        )
        expected_tools = (
            "search_poi",
            "get_poi",
            "get_opening_hours",
            "check_restricted_area",
            "get_weather_forecast",
            "get_travel_time",
            "get_user_preferences",
            "get_trip_context",
            "validate_itinerary_candidate",
            "retrieve_knowledge",
        )
        for contract in contracts:
            tools = ("retrieve_knowledge",) if contract.name == "location-qa" else expected_tools
            self.assertEqual(contract.allowed_tools, tools)
        for name in ("other", "../itinerary-planning", "/tmp/skill"):
            with self.subTest(name=name), self.assertRaises(ToolError) as raised:
                SkillRegistry().load(name)
            self.assertEqual(raised.exception.code, "permission_denied")

    def test_extra_or_executable_skill_content_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "itinerary-planning"
            shutil.copytree(DEFAULT_SKILLS_ROOT / "itinerary-planning", directory)
            (directory / "run.py").write_text("print('unsafe')", encoding="utf-8")
            with self.assertRaises(ToolError) as raised:
                SkillRegistry(root).load("itinerary-planning")
        self.assertEqual(raised.exception.code, "invalid_data")


class SkillRunnerTests(unittest.IsolatedAsyncioTestCase):
    async def test_chatbot_can_require_location_qa(self) -> None:
        context = _context("chatbot")

        async def sink(event: TraceEvent) -> None:
            self.fail(f"Unexpected trace event: {event.event_type}")

        runner = SkillRunner(context, SkillRegistry(), TraceRecorder(context, sink))
        contract = await runner.require("location-qa", node="load_skill")
        self.assertEqual(contract.name, "location-qa")

    async def test_runner_records_skill_and_rejects_reviewer(self) -> None:
        events: list[TraceEvent] = []

        async def sink(event: TraceEvent) -> None:
            events.append(event)

        planner_context = _context()
        recorder = TraceRecorder(planner_context, sink)
        runner = SkillRunner(planner_context, SkillRegistry(), recorder)
        contract = await runner.require("itinerary-planning", node="load_skill")
        seen_parent: list[object] = []

        async def operation(skill_event_id: object) -> str:
            seen_parent.append(skill_event_id)
            return "prepared"

        result = await runner.run(contract, operation, node="prepare_facts")
        self.assertEqual(result, "prepared")
        self.assertEqual([event.event_type for event in events], ["skill_call"])
        self.assertEqual(events[0].node, "prepare_facts")
        self.assertEqual(events[0].event_id, seen_parent[0])
        self.assertEqual(events[0].payload.skill_name, "itinerary-planning")
        self.assertEqual(events[0].payload.skill_version, "1.2.0")

    async def test_denied_skill_is_recorded_as_guardrail(self) -> None:
        cases = (
            ("safety_reviewer", "itinerary-planning", "skill_actor_permission"),
            ("planner", "unlisted-skill", "skill_allowlist"),
        )
        for actor, name, rule in cases:
            with self.subTest(actor=actor, name=name):
                events: list[TraceEvent] = []

                async def sink(event: TraceEvent) -> None:
                    events.append(event)

                context = _context(actor)
                runner = SkillRunner(context, SkillRegistry(), TraceRecorder(context, sink))
                with self.assertRaises(ToolError) as raised:
                    await runner.require(name, node="load_skill")
                self.assertEqual(raised.exception.code, "permission_denied")
                self.assertEqual([event.event_type for event in events], ["guardrail"])
                self.assertEqual(events[0].payload.rule, rule)
                self.assertEqual(events[0].payload.decision, "denied")
                self.assertNotIn(name, events[0].model_dump_json().replace("itinerary", ""))


## Kết quả: chứng minh skill chỉ là contract allowlisted và reviewer không thể chạy planning skill.
