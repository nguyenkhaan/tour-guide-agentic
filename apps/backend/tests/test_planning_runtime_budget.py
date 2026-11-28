import unittest
from unittest.mock import Mock, patch

from src.agentic.model.config import AgentModelConfig
from src.agentic.runtime.context import AuthenticatedRunContext
from src.agentic.runtime.dependencies import create_agent_runtime


class PlanningRuntimeBudgetTests(unittest.TestCase):
    def test_planner_budget_does_not_change_narration_or_companion_budget(self):
        original = AgentModelConfig("openai", "synthetic-model", "synthetic", 10000, 1, 0, 1024)
        context = AuthenticatedRunContext(
            user_id="synthetic", trip_id=None, destination_id="da-lat"
        )
        with patch(
            "src.agentic.runtime.dependencies.get_agent_model_config", return_value=original
        ):
            normal = create_agent_runtime(context=context, session=Mock(), trace_sink=Mock())
            planner = create_agent_runtime(
                context=context, session=Mock(), trace_sink=Mock(), purpose="planning"
            )
        self.assertEqual(normal.model.call_limits()["timeout_ms"], 10000)
        self.assertEqual(normal.model.call_limits()["output_token_limit"], 1024)
        self.assertEqual(planner.model.call_limits()["timeout_ms"], 60000)
        self.assertEqual(planner.model.call_limits()["output_token_limit"], 4096)
        self.assertEqual(planner.model.call_limits()["retry_limit"], 1)
        self.assertEqual(original.timeout_ms, 10000)

    def test_larger_configured_limits_are_not_reduced(self):
        config = AgentModelConfig("openai", "synthetic-model", "synthetic", 90000, 0, 0, 8192)
        with patch("src.agentic.runtime.dependencies.get_agent_model_config", return_value=config):
            runtime = create_agent_runtime(
                context=AuthenticatedRunContext(
                    user_id="synthetic", trip_id=None, destination_id="da-lat"
                ),
                session=Mock(),
                trace_sink=Mock(),
                purpose="planning",
            )
        self.assertEqual(
            runtime.model.call_limits(),
            {"timeout_ms": 90000, "output_token_limit": 8192, "retry_limit": 0},
        )
