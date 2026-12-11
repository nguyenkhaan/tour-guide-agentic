"""PS3.1.9 OpenAPI, generated client, and DTO contract tests for Community & Operations."""

import json
import unittest
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

import src.modules.community.community_dto as community_dtos
import src.modules.operations.operations_dto as operations_dtos
from src.app import app
from src.modules.community.community_dto import (
    CreatePlaceReviewRequest,
    CreateReviewReportRequest,
    ModerateReviewRequest,
    ModerationLogListResponse,
    ModerationLogResponse,
    PlaceReviewListResponse,
    PlaceReviewResponse,
    ReviewReportListResponse,
    ReviewReportResponse,
    UpdatePlaceReviewRequest,
    UpdateReviewReportStatusRequest,
)
from src.modules.operations.operations_dto import (
    AuditAccessLogListResponse,
    AuditAccessLogResponse,
    CreateOperatorProposalRequest,
    OperatorProposalListResponse,
    OperatorProposalResponse,
    ReviewOperatorProposalRequest,
    SystemConfigListResponse,
    SystemConfigResponse,
    SystemConfigUpsertRequest,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
MOBILE_OPENAPI_PATH = REPO_ROOT / "apps" / "mobile" / "openapi.json"
MOBILE_SCHEMA_TS_PATH = REPO_ROOT / "apps" / "mobile" / "src" / "api" / "generated" / "schema.ts"

EXPECTED_COMMUNITY_OPS_OPERATIONS: list[tuple[str, str, str, str | None, str, bool]] = [
    # (path, method, status_code, request_schema_name, response_schema_name, requires_auth)
    ("/api/reviews", "post", "201", "CreatePlaceReviewRequest", "PlaceReviewResponse", True),
    ("/api/reviews/me", "get", "200", None, "PlaceReviewListResponse", True),
    ("/api/reviews/public", "get", "200", None, "PlaceReviewListResponse", False),
    (
        "/api/reviews/{place_review_id}",
        "patch",
        "200",
        "UpdatePlaceReviewRequest",
        "PlaceReviewResponse",
        True,
    ),
    (
        "/api/reviews/{place_review_id}/reports",
        "post",
        "201",
        "CreateReviewReportRequest",
        "ReviewReportResponse",
        True,
    ),
    (
        "/api/moderation/reviews/{place_review_id}",
        "post",
        "200",
        "ModerateReviewRequest",
        "PlaceReviewResponse",
        True,
    ),
    (
        "/api/moderation/reviews/{place_review_id}/logs",
        "get",
        "200",
        None,
        "ModerationLogListResponse",
        True,
    ),
    ("/api/moderation/reports", "get", "200", None, "ReviewReportListResponse", True),
    (
        "/api/moderation/reports/{review_report_id}",
        "patch",
        "200",
        "UpdateReviewReportStatusRequest",
        "ReviewReportResponse",
        True,
    ),
    (
        "/api/operator/proposals",
        "post",
        "201",
        "CreateOperatorProposalRequest",
        "OperatorProposalResponse",
        True,
    ),
    ("/api/operator/proposals", "get", "200", None, "OperatorProposalListResponse", True),
    (
        "/api/operator/proposals/{proposal_id}/review",
        "post",
        "200",
        "ReviewOperatorProposalRequest",
        "OperatorProposalResponse",
        True,
    ),
    ("/api/admin/configs", "get", "200", None, "SystemConfigListResponse", True),
    (
        "/api/admin/configs/{config_key}",
        "put",
        "200",
        "SystemConfigUpsertRequest",
        "SystemConfigResponse",
        True,
    ),
    ("/api/admin/audit-logs", "get", "200", None, "AuditAccessLogListResponse", True),
]


def _canonical_schema_enums(value):
    """JSON Schema enum members are unordered; preserve all other contract details."""
    if isinstance(value, dict):
        return {
            key: sorted(item, key=lambda member: json.dumps(member, sort_keys=True))
            if key == "enum" and isinstance(item, list)
            else _canonical_schema_enums(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_canonical_schema_enums(item) for item in value]
    return value


class CommunityOpsOpenApiContractTests(unittest.TestCase):
    def test_all_endpoints_expose_locked_dtos_security_and_error_envelopes(self) -> None:
        schema = app.openapi()
        paths = schema["paths"]

        for (
            path,
            method,
            success_code,
            request_schema,
            response_schema,
            requires_auth,
        ) in EXPECTED_COMMUNITY_OPS_OPERATIONS:
            with self.subTest(path=path, method=method):
                self.assertIn(path, paths)
                self.assertIn(method, paths[path])
                operation = paths[path][method]

                if requires_auth:
                    self.assertTrue(operation.get("security"))
                    for err_code in ("401", "403", "404", "409", "422", "503"):
                        self.assertIn(err_code, operation["responses"])
                        err_ref = operation["responses"][err_code]["content"]["application/json"][
                            "schema"
                        ]["$ref"]
                        self.assertEqual(err_ref, "#/components/schemas/ErrorEnvelope")
                else:
                    self.assertFalse(operation.get("security"))
                    for err_code in ("422", "503"):
                        self.assertIn(err_code, operation["responses"])
                        err_ref = operation["responses"][err_code]["content"]["application/json"][
                            "schema"
                        ]["$ref"]
                        self.assertEqual(err_ref, "#/components/schemas/ErrorEnvelope")

                if request_schema is not None:
                    req_ref = operation["requestBody"]["content"]["application/json"]["schema"][
                        "$ref"
                    ]
                    self.assertEqual(req_ref.rsplit("/", 1)[-1], request_schema)

                resp_ref = operation["responses"][success_code]["content"]["application/json"][
                    "schema"
                ]["$ref"]
                self.assertEqual(resp_ref.rsplit("/", 1)[-1], response_schema)

    def test_public_reviews_endpoint_requires_destination_and_poi_query_params(self) -> None:
        schema = app.openapi()
        params = {p["name"]: p for p in schema["paths"]["/api/reviews/public"]["get"]["parameters"]}
        self.assertIn("destination_id", params)
        self.assertIn("poi_id", params)
        self.assertTrue(params["destination_id"]["required"])
        self.assertTrue(params["poi_id"]["required"])

    def test_request_schemas_never_accept_ownership_or_server_controlled_fields(self) -> None:
        schemas = app.openapi()["components"]["schemas"]
        forbidden_by_schema = {
            "CreatePlaceReviewRequest": {"user_id", "status", "place_review_id"},
            "UpdatePlaceReviewRequest": {
                "user_id",
                "destination_id",
                "poi_id",
                "status",
                "place_review_id",
            },
            "CreateReviewReportRequest": {
                "reporter_user_id",
                "user_id",
                "status",
                "review_report_id",
                "resolved_at",
            },
            "CreateOperatorProposalRequest": {
                "submitted_by_user_id",
                "user_id",
                "status",
                "reviewed_by_user_id",
                "reviewed_at",
            },
            "ReviewOperatorProposalRequest": {"reviewed_by_user_id", "user_id", "reviewed_at"},
            "SystemConfigUpsertRequest": {"updated_by_user_id", "user_id", "updated_at"},
        }
        for schema_name, forbidden_fields in forbidden_by_schema.items():
            with self.subTest(schema_name=schema_name):
                props = set(schemas[schema_name]["properties"].keys())
                self.assertFalse(props & forbidden_fields, f"Leaked fields in {schema_name}")

    def test_audit_and_moderation_logs_are_strictly_immutable_on_api_surface(self) -> None:
        paths = app.openapi()["paths"]
        audit_paths = [path for path in paths if "audit-logs" in path]
        self.assertEqual(audit_paths, ["/api/admin/audit-logs"])
        self.assertEqual(set(paths["/api/admin/audit-logs"].keys()), {"get"})

        moderation_log_paths = [path for path in paths if "moderation" in path and "logs" in path]
        self.assertEqual(moderation_log_paths, ["/api/moderation/reviews/{place_review_id}/logs"])
        self.assertEqual(
            set(paths["/api/moderation/reviews/{place_review_id}/logs"].keys()), {"get"}
        )

    def test_enum_canonicalization_keeps_real_contract_differences(self) -> None:
        exported = {"anyOf": [{"enum": ["none", "auto"]}], "title": "Mode"}
        reordered = {"anyOf": [{"enum": ["auto", "none"]}], "title": "Mode"}
        changed = {"anyOf": [{"enum": ["auto", "other"]}], "title": "Mode"}
        self.assertEqual(_canonical_schema_enums(exported), _canonical_schema_enums(reordered))
        self.assertNotEqual(_canonical_schema_enums(exported), _canonical_schema_enums(changed))
        self.assertNotEqual(
            _canonical_schema_enums(exported),
            _canonical_schema_enums(reordered | {"title": "Other"}),
        )
        self.assertEqual(exported["anyOf"][0]["enum"], ["none", "auto"])

    def test_mobile_openapi_and_generated_ts_schema_match_backend_contract(self) -> None:
        self.assertTrue(MOBILE_OPENAPI_PATH.is_file(), "apps/mobile/openapi.json missing")
        self.assertTrue(
            MOBILE_SCHEMA_TS_PATH.is_file(), "apps/mobile/src/api/generated/schema.ts missing"
        )

        exported_openapi = json.loads(MOBILE_OPENAPI_PATH.read_text(encoding="utf-8"))
        # Shared Literal schemas may reuse cached enum ordering depending on
        # import order. Different members or any other schema drift still fail.
        self.assertEqual(
            _canonical_schema_enums(exported_openapi), _canonical_schema_enums(app.openapi())
        )

        ts_text = MOBILE_SCHEMA_TS_PATH.read_text(encoding="utf-8")
        unique_paths = {entry[0] for entry in EXPECTED_COMMUNITY_OPS_OPERATIONS}
        for path in unique_paths:
            with self.subTest(ts_path=path):
                self.assertIn(f'"{path}":', ts_text)

        expected_schemas = {
            "CreatePlaceReviewRequest",
            "UpdatePlaceReviewRequest",
            "PlaceReviewResponse",
            "PlaceReviewListResponse",
            "CreateReviewReportRequest",
            "ReviewReportResponse",
            "ReviewReportListResponse",
            "UpdateReviewReportStatusRequest",
            "ModerateReviewRequest",
            "ModerationLogResponse",
            "ModerationLogListResponse",
            "CreateOperatorProposalRequest",
            "ReviewOperatorProposalRequest",
            "OperatorProposalResponse",
            "OperatorProposalListResponse",
            "SystemConfigUpsertRequest",
            "SystemConfigResponse",
            "SystemConfigListResponse",
            "AuditAccessLogResponse",
            "AuditAccessLogListResponse",
        }
        for schema_name in expected_schemas:
            with self.subTest(ts_schema=schema_name):
                self.assertIn(f"{schema_name}:", ts_text)


class CommunityOpsDtoTests(unittest.TestCase):
    def test_module_dtos_expose_all_community_and_operations_dtos(self) -> None:
        expected_exports = {
            "CreatePlaceReviewRequest",
            "UpdatePlaceReviewRequest",
            "PlaceReviewResponse",
            "PlaceReviewListResponse",
            "CreateReviewReportRequest",
            "ReviewReportResponse",
            "ReviewReportListResponse",
            "UpdateReviewReportStatusRequest",
            "ModerateReviewRequest",
            "ModerationLogResponse",
            "ModerationLogListResponse",
            "CreateOperatorProposalRequest",
            "ReviewOperatorProposalRequest",
            "OperatorProposalResponse",
            "OperatorProposalListResponse",
            "SystemConfigUpsertRequest",
            "SystemConfigResponse",
            "SystemConfigListResponse",
            "AuditAccessLogResponse",
            "AuditAccessLogListResponse",
        }
        available_exports = set(dir(community_dtos)) | set(dir(operations_dtos))
        self.assertTrue(expected_exports.issubset(available_exports))

    def test_place_review_dto_validation_and_frozen_immutability(self) -> None:
        req = CreatePlaceReviewRequest(
            destination_id="da-lat",
            poi_id="da-lat:poi:001",
            rating=5,
            body="Great waterfall!",
        )
        self.assertEqual(req.rating, 5)
        with self.assertRaises(ValidationError):
            req.body = "mutated"  # type: ignore[misc]

        for bad_payload in (
            {"destination_id": "   ", "poi_id": "da-lat:poi:001", "body": "ok"},
            {"destination_id": "da-lat", "poi_id": "  ", "body": "ok"},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "   "},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "x" * 5001},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "ok", "rating": 0},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "ok", "rating": 6},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "ok", "rating": "5"},
            {
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:001",
                "body": "ok",
                "user_id": "spoof",
            },
        ):
            with self.subTest(bad_payload=bad_payload), self.assertRaises(ValidationError):
                CreatePlaceReviewRequest.model_validate(bad_payload)

    def test_update_review_dto_requires_at_least_one_field_and_non_null_body(self) -> None:
        with self.assertRaises(ValidationError):
            UpdatePlaceReviewRequest.model_validate({})
        with self.assertRaises(ValidationError):
            UpdatePlaceReviewRequest.model_validate({"body": None})
        with self.assertRaises(ValidationError):
            UpdatePlaceReviewRequest.model_validate({"body": "   "})
        with self.assertRaises(ValidationError):
            UpdatePlaceReviewRequest.model_validate({"body": "Valid", "status": "public"})

        clear_rating = UpdatePlaceReviewRequest.model_validate({"rating": None})
        self.assertIsNone(clear_rating.rating)
        self.assertIn("rating", clear_rating.model_fields_set)

    def test_report_moderation_and_operations_dto_validation(self) -> None:
        with self.assertRaises(ValidationError):
            CreateReviewReportRequest.model_validate({"reason": "invalid_reason"})
        with self.assertRaises(ValidationError):
            CreateReviewReportRequest.model_validate({"reason": "spam", "status": "resolved"})
        with self.assertRaises(ValidationError):
            UpdateReviewReportStatusRequest.model_validate({"status": "open"})
        with self.assertRaises(ValidationError):
            ModerateReviewRequest.model_validate({"action": "delete"})
        with self.assertRaises(ValidationError):
            CreateOperatorProposalRequest.model_validate(
                {"proposal_type": " ", "payload": {}, "rationale": "ok"}
            )
        with self.assertRaises(ValidationError):
            ReviewOperatorProposalRequest.model_validate({"action": "pending"})
        with self.assertRaises(ValidationError):
            SystemConfigUpsertRequest.model_validate({"value_json": {}, "description": "   "})

        now = datetime.now(UTC)
        log = AuditAccessLogResponse(
            audit_access_log_id=uuid4(),
            actor_user_id="admin-1",
            subject_user_id="user-1",
            action="upsert_system_config",
            resource_type="system_configs",
            resource_id="ui_theme",
            outcome="allowed",
            metadata={"created": True},
            created_at=now,
        )
        listing = AuditAccessLogListResponse(items=[log], total=1, limit=50, offset=0)
        self.assertEqual(listing.total, 1)

        # Ensure response DTO classes instantiate and enforce extra="forbid"
        review_resp = PlaceReviewResponse(
            place_review_id=uuid4(),
            user_id="u1",
            destination_id="da-lat",
            poi_id="da-lat:poi:001",
            rating=4,
            body="Nice",
            status="pending",
            created_at=now,
            updated_at=now,
        )
        self.assertEqual(len(PlaceReviewListResponse(items=[review_resp]).items), 1)
        report_resp = ReviewReportResponse(
            review_report_id=uuid4(),
            place_review_id=review_resp.place_review_id,
            reporter_user_id="u2",
            reason="spam",
            detail=None,
            status="open",
            created_at=now,
            resolved_at=None,
        )
        self.assertEqual(len(ReviewReportListResponse(items=[report_resp]).items), 1)
        mod_resp = ModerationLogResponse(
            review_moderation_log_id=uuid4(),
            place_review_id=review_resp.place_review_id,
            moderator_user_id="op1",
            action="approve",
            reason="ok",
            created_at=now,
        )
        self.assertEqual(len(ModerationLogListResponse(items=[mod_resp]).items), 1)
        prop_resp = OperatorProposalResponse(
            operator_proposal_id=uuid4(),
            submitted_by_user_id="op1",
            destination_id="da-lat",
            proposal_type="poi_hours_update",
            payload={"poi_id": "da-lat:poi:001"},
            rationale="Verified",
            status="pending",
            reviewed_by_user_id=None,
            created_at=now,
            reviewed_at=None,
        )
        self.assertEqual(len(OperatorProposalListResponse(items=[prop_resp]).items), 1)
        cfg_resp = SystemConfigResponse(
            config_key="ui_theme",
            value_json={"theme": "dark"},
            description="Theme",
            updated_by_user_id="admin-1",
            updated_at=now,
        )
        self.assertEqual(len(SystemConfigListResponse(items=[cfg_resp]).items), 1)


if __name__ == "__main__":
    unittest.main()
