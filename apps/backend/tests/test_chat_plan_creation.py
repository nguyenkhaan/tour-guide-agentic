import unittest
from uuid import uuid4

from pydantic import ValidationError

from src.app import app
from src.modules.narration.narration_dto import NarrationRequest


class ChatPlanningContractTests(unittest.TestCase):
    def test_explicit_actions_carry_the_server_proposal_uuid(self):
        proposal_id = uuid4()
        for action in ("approve_plan", "cancel_plan"):
            with self.subTest(action=action):
                request = NarrationRequest.model_validate(
                    {
                        "agent_session_id": str(uuid4()),
                        "destination_id": "da-lat",
                        "intent": "auto",
                        "question": "Đồng ý tạo kế hoạch" if action == "approve_plan" else "Huỷ",
                        "action": action,
                        "proposal_id": str(proposal_id),
                    }
                )
                self.assertEqual(request.model_dump()["action"], action)
                self.assertEqual(request.model_dump()["proposal_id"], proposal_id)

    def test_approval_dto_rejects_only_the_malformed_proposal_id(self):
        with self.assertRaises(ValidationError) as caught:
            NarrationRequest.model_validate(
                {
                    "agent_session_id": str(uuid4()),
                    "destination_id": "da-lat",
                    "intent": "auto",
                    "question": "Đồng ý tạo kế hoạch",
                    "action": "approve_plan",
                    "proposal_id": "not-a-uuid",
                }
            )
        self.assertEqual([error["loc"] for error in caught.exception.errors()], [("proposal_id",)])

    def test_approval_dto_rejects_only_an_unknown_action(self):
        with self.assertRaises(ValidationError) as caught:
            NarrationRequest.model_validate(
                {
                    "agent_session_id": str(uuid4()),
                    "destination_id": "da-lat",
                    "intent": "auto",
                    "question": "Đồng ý tạo kế hoạch",
                    "action": "create_without_approval",
                    "proposal_id": str(uuid4()),
                }
            )
        self.assertEqual([error["loc"] for error in caught.exception.errors()], [("action",)])

    def test_sync_and_async_http_publish_the_same_proposal_contract(self):
        contract = app.openapi()
        routes = contract["paths"]
        schemas = contract["components"]["schemas"]
        for path in ("/api/narration", "/api/narration/runs"):
            with self.subTest(path=path):
                self.assertEqual(
                    routes[path]["post"]["requestBody"]["content"]["application/json"]["schema"][
                        "$ref"
                    ],
                    "#/components/schemas/NarrationRequest",
                )
                request_properties = schemas["NarrationRequest"]["properties"]
                self.assertIn("action", request_properties)
                self.assertIn("proposal_id", request_properties)
        for name in ("NarrationResponse", "NarrationRunResponse"):
            with self.subTest(schema=name):
                self.assertIn("plan_proposal", schemas[name]["properties"])
                self.assertIn("created_plans", schemas[name]["properties"])

    def test_poll_contract_exposes_planning_stages_and_per_plan_progress(self):
        contract = app.openapi()
        poll = contract["paths"]["/api/narration/runs/{run_id}"]["get"]
        self.assertEqual(
            poll["responses"]["200"]["content"]["application/json"]["schema"]["$ref"],
            "#/components/schemas/NarrationRunResponse",
        )
        properties = contract["components"]["schemas"]["NarrationRunResponse"]["properties"]
        stages = next(
            item["enum"] for item in properties["current_stage"]["anyOf"] if "enum" in item
        )
        self.assertTrue(
            {
                "retrieving_preferences",
                "clarifying",
                "proposing_plan",
                "planning_itinerary",
                "reviewing_itinerary",
            }.issubset(stages),
            stages,
        )
        self.assertIn("plan_progress", properties)
