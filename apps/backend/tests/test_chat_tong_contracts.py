"""Phase 1 RED contracts for Chat tong approvals, trip lookup and budget staging."""

import unittest
from dataclasses import fields
from datetime import UTC, datetime, timedelta
from importlib import util
from inspect import signature
from types import SimpleNamespace
from typing import get_args
from uuid import uuid4

from pydantic import ValidationError

from src.agentic.skills.registry import SkillRegistry, render_skill_prompt_catalog
from src.agentic.tools.adjust_itinerary.contract import (
    AdjustItineraryChatbotToolInput,
    AdjustItineraryToolInput,
    AdjustItineraryToolOutput,
)
from src.agentic.tools.create_itinerary.contract import CreateItineraryToolOutput
from src.agentic.workflows.assistant_chat import contract as chat_contract
from src.app import app
from src.middlewares.auth_middleware import AuthenticatedUser
from src.modules.assistant_chat import assistant_chat_dto, assistant_chat_service
from src.modules.conversation import message_dto
from src.modules.trip.trip_dto import ReplanItineraryRequest


class ChatTongApprovalDtoContractTests(unittest.TestCase):
    def test_standardized_approval_and_trip_selection_dtos_are_published(self) -> None:
        expected = {
            "ApprovalReferenceDTO": {
                "destination_id",
                "trip_id",
                "expected_version",
                "memory_proposal_id",
            },
            "ApprovalRequestDTO": {
                "approval_id",
                "action_type",
                "status",
                "title",
                "summary",
                "references",
                "itinerary_preview",
                "adjustment_preview",
                "memory_preview",
                "expires_at",
            },
            "TripSelectionDTO": {"selection_id", "status", "selected_trip_id", "items"},
            "TripSelectionItemDTO": {
                "trip_id",
                "title",
                "destination_id",
                "start_date",
                "end_date",
                "status",
            },
            "ItineraryApprovalPreviewDTO": {"days", "costs", "warnings", "review_findings"},
            "AdjustmentApprovalPreviewDTO": {
                "days",
                "diff",
                "costs",
                "warnings",
                "review_findings",
            },
            "MemoryApprovalPreviewDTO": {"statement", "requires_sensitive_consent"},
        }
        for name, required_fields in expected.items():
            with self.subTest(dto=name):
                model = getattr(assistant_chat_dto, name, None)
                self.assertIsNotNone(model, f"{name} is missing from assistant_chat_dto")
                self.assertTrue(required_fields <= set(model.model_fields), model.model_fields)

    def test_approval_status_and_action_literals_cover_the_unified_card(self) -> None:
        approval = getattr(assistant_chat_dto, "ApprovalRequestDTO", None)
        self.assertIsNotNone(approval, "ApprovalRequestDTO is missing")
        action_values = set(get_args(approval.model_fields["action_type"].annotation))
        status_values = set(get_args(approval.model_fields["status"].annotation))
        self.assertEqual(action_values, {"create_itinerary", "adjust_itinerary", "memory_save"})
        self.assertTrue(
            {"pending", "approved", "cancelled", "superseded", "expired", "conflict"}
            <= status_values
        )

    def test_confirm_request_requires_a_single_valid_idempotency_key(self) -> None:
        request = getattr(assistant_chat_dto, "ConfirmAssistantApprovalRequest", None)
        self.assertIsNotNone(request, "ConfirmAssistantApprovalRequest is missing")
        self.assertEqual(
            set(request.model_fields), {"idempotency_key", "consent_to_sensitive_storage"}
        )
        self.assertIn("idempotency_key", request.model_fields)
        self.assertEqual(request(idempotency_key="approve-0001").idempotency_key, "approve-0001")
        for invalid in ("short", "UPPERCASE-0001", "approve_0001", "x" * 65):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                request(idempotency_key=invalid)
        self.assertFalse(request(idempotency_key="approve-0001").consent_to_sensitive_storage)

    def test_trip_selection_literals_cover_active_selected_superseded_and_expired(self) -> None:
        selection = getattr(assistant_chat_dto, "TripSelectionDTO", None)
        self.assertIsNotNone(selection, "TripSelectionDTO is missing")
        status_values = set(get_args(selection.model_fields["status"].annotation))
        self.assertEqual(status_values, {"active", "selected", "superseded", "expired"})

    def test_message_and_graph_results_carry_approvals_and_selection(self) -> None:
        message_fields = message_dto.MessageResponse.model_fields
        for field in ("approval_requests", "trip_selection"):
            self.assertIn(field, message_fields)
        result_fields = {item.name for item in fields(chat_contract.AssistantChatResult)}
        self.assertIn("approval_requests", result_fields)
        self.assertIn("trip_selection", result_fields)
        result = chat_contract.AssistantChatResult(answer="Nothing to save yet.")
        self.assertEqual(tuple(result.approval_requests), ())
        self.assertIsNone(result.trip_selection)

    def test_openapi_publishes_approval_cancel_and_trip_selection_entrypoints(self) -> None:
        paths = app.openapi()["paths"]
        base = "/api/assistant-chat/sessions/{agent_session_id}"
        routes = (
            (base + "/approvals/{approval_id}/confirm", "post"),
            (base + "/approvals/{approval_id}/cancel", "post"),
            (base + "/trip-selections/{selection_id}/select", "post"),
        )
        missing = [path for path, _method in routes if path not in paths]
        self.assertEqual(missing, [], "approval and trip-selection routes are missing")
        if missing:
            return
        for path, method in routes:
            with self.subTest(path=path):
                operation = paths[path][method]
                self.assertIn("requestBody", operation)
                self.assertIn("401", operation["responses"])
                self.assertIn("404", operation["responses"])
                self.assertIn("422", operation["responses"])
        confirm = paths[base + "/approvals/{approval_id}/confirm"]["post"]
        schema_ref = confirm["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        schema_name = schema_ref.rsplit("/", 1)[-1]
        confirm_schema = app.openapi()["components"]["schemas"][schema_name]
        self.assertIn("idempotency_key", confirm_schema["properties"])
        self.assertIn("idempotency_key", confirm_schema["required"])
        select = paths[base + "/trip-selections/{selection_id}/select"]["post"]
        select_ref = select["requestBody"]["content"]["application/json"]["schema"]["$ref"]
        select_name = select_ref.rsplit("/", 1)[-1]
        select_schema = app.openapi()["components"]["schemas"][select_name]
        self.assertIn("trip_id", select_schema["properties"])
        self.assertIn("trip_id", select_schema["required"])


class ChatTongApprovalStageStoreContractTests(unittest.TestCase):
    def test_stage_store_is_owner_scoped_with_a_fifteen_minute_ttl(self) -> None:
        module_name = "src.modules.assistant_chat.approval_stage_store"
        self.assertIsNotNone(util.find_spec(module_name), f"{module_name} is missing")
        module = __import__(module_name, fromlist=["InMemoryApprovalStageStore"])
        store_class = getattr(module, "InMemoryApprovalStageStore", None)
        self.assertIsNotNone(store_class, "InMemoryApprovalStageStore is missing")
        store = store_class()
        approval_id = uuid4()
        session_id = uuid4()
        now = datetime.now(UTC)
        entry = SimpleNamespace(
            approval_id=approval_id,
            user_id="owner-a",
            session_id=session_id,
            action_type="create_itinerary",
            status="pending",
            expires_at=now + timedelta(minutes=14),
            preview={"days": 2},
        )
        store.put(entry)
        self.assertIs(store.get(approval_id, "owner-a", session_id, now), entry)
        self.assertIsNone(store.get(approval_id, "owner-b", session_id, now))
        self.assertIsNone(store.get(approval_id, "owner-a", uuid4(), now))
        self.assertIsNone(
            store.get(approval_id, "owner-a", session_id, now + timedelta(minutes=15, seconds=1))
        )

    def test_supersede_pending_replaces_only_matching_actions_for_the_same_owner_session(
        self,
    ) -> None:
        module_name = "src.modules.assistant_chat.approval_stage_store"
        self.assertIsNotNone(util.find_spec(module_name), f"{module_name} is missing")
        module = __import__(module_name, fromlist=["InMemoryApprovalStageStore"])
        store = module.InMemoryApprovalStageStore()
        now = datetime.now(UTC)
        owner, session_id = "owner-a", uuid4()
        old_create = SimpleNamespace(
            approval_id=uuid4(),
            user_id=owner,
            session_id=session_id,
            action_type="create_itinerary",
            status="pending",
            expires_at=now + timedelta(minutes=10),
        )
        old_adjust = SimpleNamespace(
            approval_id=uuid4(),
            user_id=owner,
            session_id=session_id,
            action_type="adjust_itinerary",
            status="pending",
            expires_at=now + timedelta(minutes=10),
        )
        memory = SimpleNamespace(
            approval_id=uuid4(),
            user_id=owner,
            session_id=session_id,
            action_type="memory_save",
            status="pending",
            expires_at=now + timedelta(minutes=10),
        )
        foreign = SimpleNamespace(
            approval_id=uuid4(),
            user_id="owner-b",
            session_id=session_id,
            action_type="create_itinerary",
            status="pending",
            expires_at=now + timedelta(minutes=10),
        )
        for entry in (old_create, old_adjust, memory, foreign):
            store.put(entry)
        superseded = store.supersede_pending(
            owner, session_id, ("create_itinerary", "adjust_itinerary")
        )
        self.assertCountEqual(superseded, [old_create.approval_id, old_adjust.approval_id])
        self.assertIsNone(store.get(old_create.approval_id, owner, session_id, now))
        self.assertIsNone(store.get(old_adjust.approval_id, owner, session_id, now))
        self.assertIs(store.get(memory.approval_id, owner, session_id, now), memory)
        self.assertIs(store.get(foreign.approval_id, "owner-b", session_id, now), foreign)

    def test_trip_selection_store_is_declared_with_the_stage_store(self) -> None:
        module_name = "src.modules.assistant_chat.approval_stage_store"
        self.assertIsNotNone(util.find_spec(module_name), f"{module_name} is missing")
        module = __import__(module_name, fromlist=["TripSelectionStore"])
        self.assertTrue(
            hasattr(module, "TripSelectionStore") or hasattr(module, "InMemoryTripSelectionStore"),
            "Approval stage module must expose the server-bound TripSelectionStore",
        )


class ChatTongServiceAndBudgetContractTests(unittest.TestCase):
    def test_service_receives_authenticated_user_and_exposes_approval_entrypoints(self) -> None:
        service = assistant_chat_service.AssistantChatService
        constructor = signature(service).parameters
        for name in ("approval_stage_store", "memory_proposals"):
            self.assertIn(name, constructor)
        send = signature(service.send_message).parameters
        self.assertIn("user", send)
        annotation = send["user"].annotation
        self.assertIn(annotation, (AuthenticatedUser, "AuthenticatedUser"))
        for method_name in ("confirm_approval", "cancel_approval", "select_trip"):
            with self.subTest(method=method_name):
                self.assertTrue(hasattr(service, method_name), f"{method_name} is missing")
                params = signature(getattr(service, method_name)).parameters
                self.assertIn("user", params)

    def test_replan_and_chatbot_tools_accept_budget_changes_and_preview_statuses(self) -> None:
        self.assertIn("budget_total_vnd", ReplanItineraryRequest.model_fields)
        request = ReplanItineraryRequest(expected_version=3, budget_total_vnd=8_000_000)
        self.assertEqual(request.budget_total_vnd, 8_000_000)
        self.assertIn("budget_total_vnd", AdjustItineraryToolInput.model_fields)
        self.assertIn("budget_total_vnd", AdjustItineraryChatbotToolInput.model_fields)
        create_statuses = set(get_args(CreateItineraryToolOutput.model_fields["status"].annotation))
        adjust_statuses = set(get_args(AdjustItineraryToolOutput.model_fields["status"].annotation))
        self.assertIn("preview_ready", create_statuses)
        self.assertIn("preview_ready", adjust_statuses)

    def test_read_only_trip_lookup_packages_are_declared(self) -> None:
        for module_name, class_name in (
            ("src.agentic.tools.list_user_trips.tool", "ListUserTripsTool"),
            ("src.agentic.tools.get_user_trip_detail.tool", "GetUserTripDetailTool"),
        ):
            with self.subTest(module=module_name):
                try:
                    spec = util.find_spec(module_name)
                except ModuleNotFoundError:
                    spec = None
                self.assertIsNotNone(spec, f"{module_name} is missing")
                module = __import__(module_name, fromlist=[class_name])
                self.assertTrue(hasattr(module, class_name), f"{class_name} is missing")


class ChatTongSkillCatalogContractTests(unittest.TestCase):
    def test_catalog_includes_description_and_when_to_use(self) -> None:
        contracts = SkillRegistry().check_all()
        catalog = render_skill_prompt_catalog(contracts)
        for contract in contracts:
            with self.subTest(skill=contract.name):
                self.assertIn(contract.description, catalog)
                self.assertIn(contract.when_to_use, catalog)


if __name__ == "__main__":
    unittest.main()
