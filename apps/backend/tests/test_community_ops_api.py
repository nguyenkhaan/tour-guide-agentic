"""PS3.1.9 comprehensive offline API, RBAC, isolation, and validation tests."""

import copy
import json
import operator
import tempfile
import unittest
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import operators as sql_operators
from sqlalchemy.sql.elements import BinaryExpression, BooleanClauseList, UnaryExpression
from sqlalchemy.sql.functions import FunctionElement

from src.app import app
from src.db import get_db
from src.middlewares.auth_middleware import AuthenticatedUser
from src.middlewares.role_middleware import role_middleware
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.base_model import UserRole
from src.models.operator_proposals import OperatorProposalModel
from src.models.place_reviews import PlaceReviewModel
from src.models.review_moderation_logs import ReviewModerationLogModel
from src.models.review_reports import ReviewReportModel
from src.models.system_configs import SystemConfigModel
from src.models.users import UserModel
from tests.auth_helpers import make_access_token, use_synthetic_auth

SYNTHETIC_PASSWORD_HASH = "synthetic-password-hash-" + "0" * 40


class _InMemoryScalarResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None

    def one(self) -> Any:
        if len(self._rows) != 1:
            raise AssertionError(f"Expected 1 row, got {len(self._rows)}")
        return self._rows[0]

    def scalar_one(self) -> Any:
        return self.one()

    def scalar_one_or_none(self) -> Any | None:
        if len(self._rows) > 1:
            raise AssertionError(f"Expected at most 1 row, got {len(self._rows)}")
        return self._rows[0] if self._rows else None


class _InMemoryExecuteResult:
    def __init__(self, rows: list[Any], *, scalar_value: Any | None = None) -> None:
        self._rows = rows
        self._has_scalar = scalar_value is not None
        self._scalar_value = scalar_value

    def scalars(self) -> _InMemoryScalarResult:
        return _InMemoryScalarResult(self._rows)

    def scalar_one(self) -> Any:
        if self._has_scalar:
            return self._scalar_value
        return _InMemoryScalarResult(self._rows).one()

    def scalar_one_or_none(self) -> Any | None:
        if self._has_scalar:
            return self._scalar_value
        return _InMemoryScalarResult(self._rows).scalar_one_or_none()


class InMemoryDatabase:
    """In-memory relational store supporting SQLAlchemy Select queries & constraints."""

    MODEL_BY_TABLE: dict[str, type[Any]] = {
        "users": UserModel,
        "place_reviews": PlaceReviewModel,
        "review_reports": ReviewReportModel,
        "review_moderation_logs": ReviewModerationLogModel,
        "operator_proposals": OperatorProposalModel,
        "system_configs": SystemConfigModel,
        "audit_access_logs": AuditAccessLogModel,
    }

    PK_ATTR_BY_MODEL: dict[type[Any], str] = {
        UserModel: "user_id",
        PlaceReviewModel: "place_review_id",
        ReviewReportModel: "review_report_id",
        ReviewModerationLogModel: "review_moderation_log_id",
        OperatorProposalModel: "operator_proposal_id",
        SystemConfigModel: "config_key",
        AuditAccessLogModel: "audit_access_log_id",
    }

    def __init__(self) -> None:
        self.tables: dict[type[Any], list[dict[str, Any]]] = {
            model: [] for model in self.MODEL_BY_TABLE.values()
        }
        self.fail_next_commit: Exception | None = None

    @staticmethod
    def _col_to_attr_map(model_cls: type[Any]) -> dict[str, str]:
        mapper = inspect(model_cls)
        return {col.name: prop.key for prop in mapper.column_attrs for col in prop.columns}

    @classmethod
    def _serialize(cls, instance: Any) -> dict[str, Any]:
        mapper = inspect(type(instance))
        return {
            prop.key: copy.deepcopy(getattr(instance, prop.key)) for prop in mapper.column_attrs
        }

    @classmethod
    def _hydrate(cls, model_cls: type[Any], row_data: dict[str, Any]) -> Any:
        return model_cls(**copy.deepcopy(row_data))

    def seed_user(
        self,
        user_id: str,
        *,
        role: str = "user",
        status: str = "active",
    ) -> UserModel:
        now = datetime.now(UTC)
        user = UserModel(
            user_id=user_id,
            email=f"{user_id}@example.test",
            password_hash=SYNTHETIC_PASSWORD_HASH,
            role=role,
            status=status,
            created_at=now,
            updated_at=now,
        )
        self.tables[UserModel].append(self._serialize(user))
        return user

    def rows_for(self, model_cls: type[Any]) -> list[Any]:
        return [self._hydrate(model_cls, row) for row in self.tables[model_cls]]


class InMemoryAsyncSession:
    """AsyncSession stand-in that evaluates SQLAlchemy Select ASTs and enforces constraints."""

    def __init__(self, db: InMemoryDatabase) -> None:
        self._db = db
        self._pending_adds: list[Any] = []
        self._tracked_loaded: list[tuple[type[Any], Any, Any]] = []

    def add(self, instance: Any) -> None:
        self._pending_adds.append(instance)

    async def commit(self) -> None:
        if self._db.fail_next_commit is not None:
            exc = self._db.fail_next_commit
            self._db.fail_next_commit = None
            raise exc

        # Build candidate snapshot of all tables to validate constraints before committing
        staged: dict[type[Any], list[dict[str, Any]]] = {
            model: copy.deepcopy(rows) for model, rows in self._db.tables.items()
        }

        # Apply updates to tracked loaded objects
        for model_cls, pk_val, instance in self._tracked_loaded:
            pk_attr = self._db.PK_ATTR_BY_MODEL[model_cls]
            serialized = self._db._serialize(instance)
            for idx, existing in enumerate(staged[model_cls]):
                if existing[pk_attr] == pk_val:
                    staged[model_cls][idx] = serialized
                    break

        # Apply pending additions
        for instance in self._pending_adds:
            model_cls = type(instance)
            if model_cls not in staged:
                raise AssertionError(f"Unsupported model in InMemoryAsyncSession: {model_cls}")
            staged[model_cls].append(self._db._serialize(instance))

        self._validate_constraints(staged)
        self._db.tables = staged
        self._pending_adds.clear()
        self._tracked_loaded.clear()

    async def rollback(self) -> None:
        self._pending_adds.clear()
        self._tracked_loaded.clear()

    async def close(self) -> None:
        self._pending_adds.clear()
        self._tracked_loaded.clear()

    @staticmethod
    def _validate_constraints(staged: dict[type[Any], list[dict[str, Any]]]) -> None:
        user_ids = {row["user_id"] for row in staged[UserModel]}
        review_ids = {row["place_review_id"] for row in staged[PlaceReviewModel]}

        for r in staged[PlaceReviewModel]:
            if r["user_id"] not in user_ids:
                raise IntegrityError("fk_place_reviews_user", {}, Exception("FK violation"))
            if r["rating"] is not None and not (1 <= r["rating"] <= 5):
                raise IntegrityError("ck_place_reviews_rating", {}, Exception("Check violation"))
            if r["status"] not in {"private", "pending", "public", "rejected", "hidden"}:
                raise IntegrityError("ck_place_reviews_status", {}, Exception("Check violation"))

        seen_reports: set[tuple[Any, Any]] = set()
        for rep in staged[ReviewReportModel]:
            if rep["place_review_id"] not in review_ids:
                raise IntegrityError("fk_review_reports_review", {}, Exception("FK violation"))
            if rep["reporter_user_id"] not in user_ids:
                raise IntegrityError("fk_review_reports_reporter", {}, Exception("FK violation"))
            pair = (rep["place_review_id"], rep["reporter_user_id"])
            if pair in seen_reports:
                raise IntegrityError(
                    "uq_review_reports_review_reporter", {}, Exception("Unique violation")
                )
            seen_reports.add(pair)

        for mod in staged[ReviewModerationLogModel]:
            if mod["place_review_id"] not in review_ids:
                raise IntegrityError("fk_mod_logs_review", {}, Exception("FK violation"))
            if mod["moderator_user_id"] not in user_ids:
                raise IntegrityError("fk_mod_logs_moderator", {}, Exception("FK violation"))
            if mod["action"] not in {"approve", "reject", "hide", "restore"}:
                raise IntegrityError("ck_review_moderation_logs_action", {}, Exception("Check"))

        for prop in staged[OperatorProposalModel]:
            if prop["submitted_by_user_id"] not in user_ids:
                raise IntegrityError("fk_operator_proposals_submitter", {}, Exception("FK"))
            if prop["status"] not in {"pending", "approved", "rejected", "withdrawn"}:
                raise IntegrityError("ck_operator_proposals_status", {}, Exception("Check"))

        seen_cfg_keys: set[str] = set()
        for cfg in staged[SystemConfigModel]:
            if cfg["updated_by_user_id"] not in user_ids:
                raise IntegrityError("fk_system_configs_updater", {}, Exception("FK violation"))
            if cfg["config_key"] in seen_cfg_keys:
                raise IntegrityError("pk_system_configs", {}, Exception("Duplicate config_key"))
            seen_cfg_keys.add(cfg["config_key"])

        for audit in staged[AuditAccessLogModel]:
            if audit["outcome"] not in {"allowed", "denied", "error"}:
                raise IntegrityError("ck_audit_access_logs_outcome", {}, Exception("Check"))

    @staticmethod
    def _extract_rhs_value(node: Any) -> Any:
        if hasattr(node, "value"):
            return node.value
        if node.__class__.__name__ == "Null":
            return None
        return node

    @classmethod
    def _eval_expr(cls, expr: Any, row_data: dict[str, Any], col_to_attr: dict[str, str]) -> bool:
        if isinstance(expr, BooleanClauseList):
            results = [cls._eval_expr(c, row_data, col_to_attr) for c in expr.clauses]
            if expr.operator is sql_operators.and_:
                return all(results)
            if expr.operator is sql_operators.or_:
                return any(results)
            raise AssertionError(f"Unsupported boolean op: {expr.operator}")

        if isinstance(expr, BinaryExpression):
            col_name = expr.left.name
            attr_name = col_to_attr[col_name]
            lhs_val = row_data[attr_name]
            rhs_val = cls._extract_rhs_value(expr.right)
            op = expr.operator
            if op is operator.eq or op is sql_operators.eq:
                return bool(lhs_val == rhs_val)
            if op is operator.ne or op is sql_operators.ne:
                return bool(lhs_val != rhs_val)
            if op is sql_operators.is_:
                return lhs_val is rhs_val
            if op is sql_operators.is_not:
                return lhs_val is not rhs_val
            if op is sql_operators.in_op:
                return lhs_val in rhs_val
            raise AssertionError(f"Unsupported binary op: {op}")

        raise AssertionError(f"Unsupported SQLAlchemy expression: {type(expr)}")

    async def execute(self, stmt: Any) -> _InMemoryExecuteResult:
        raw_cols = getattr(stmt, "_raw_columns", [])
        is_count = any(isinstance(c, FunctionElement) and c.name == "count" for c in raw_cols)

        if is_count:
            froms = stmt.get_final_froms()
            table_name = froms[0].name
        else:
            table_name = raw_cols[0].name

        model_cls = self._db.MODEL_BY_TABLE[table_name]
        col_to_attr = self._db._col_to_attr_map(model_cls)

        rows = copy.deepcopy(self._db.tables[model_cls])
        for expr in getattr(stmt, "_where_criteria", ()):
            rows = [r for r in rows if self._eval_expr(expr, r, col_to_attr)]

        if is_count:
            return _InMemoryExecuteResult([], scalar_value=len(rows))

        order_clauses = list(getattr(stmt, "_order_by_clauses", ()))
        for clause in reversed(order_clauses):
            if isinstance(clause, UnaryExpression):
                attr_name = col_to_attr[clause.element.name]
                reverse = getattr(clause.modifier, "__name__", "") == "desc_op"
            else:
                attr_name = col_to_attr[clause.name]
                reverse = False
            rows.sort(
                key=lambda r, attr=attr_name: (r[attr] is None, r[attr]),
                reverse=reverse,
            )

        offset_clause = getattr(stmt, "_offset_clause", None)
        if offset_clause is not None:
            offset_val = int(self._extract_rhs_value(offset_clause))
            rows = rows[offset_val:]

        limit_clause = getattr(stmt, "_limit_clause", None)
        if limit_clause is not None:
            limit_val = int(self._extract_rhs_value(limit_clause))
            rows = rows[:limit_val]

        pk_attr = self._db.PK_ATTR_BY_MODEL[model_cls]
        hydrated = []
        for row_data in rows:
            instance = self._db._hydrate(model_cls, row_data)
            self._tracked_loaded.append((model_cls, row_data[pk_attr], instance))
            hydrated.append(instance)
        return _InMemoryExecuteResult(hydrated)


class CommunityOpsApiIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        use_synthetic_auth(self)
        self.db = InMemoryDatabase()
        self.db.seed_user("user-123", role="user", status="active")
        self.db.seed_user("user-456", role="user", status="active")
        self.db.seed_user("operator-1", role="operator", status="active")
        self.db.seed_user("admin-1", role="admin", status="active")
        self.db.seed_user("admin-2", role="admin", status="active")
        self.db.seed_user("disabled-user", role="user", status="disabled")
        self.db.seed_user("banned-user", role="operator", status="banned")

        async def _override_get_db() -> AsyncIterator[AsyncSession]:
            session = InMemoryAsyncSession(self.db)
            try:
                yield session  # type: ignore[misc]
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

        app.dependency_overrides[get_db] = _override_get_db
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        app.dependency_overrides.pop(get_db, None)

    def auth_headers(self, subject: str) -> dict[str, str]:
        """Sign a token carrying the seeded user's role, as login would."""
        users = {row["user_id"]: row for row in self.db.tables[UserModel]}
        role = users[subject]["role"] if subject in users else "user"
        return {"Authorization": f"Bearer {make_access_token(subject, role)}"}

    async def test_eval_dashboard_requires_admin_and_projects_latest_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            results = Path(directory)
            (results / "latest.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "mode": "offline",
                        "finished_at": "2026-12-01T10:00:00Z",
                        "summary": {"cases_total": 2, "cases_passed": 1},
                        "suites": [
                            {
                                "suite_id": "uc01-intake",
                                "uc": "UC-01",
                                "title": "Intake",
                                "status": "failed",
                                "metrics": {"case_count": 2, "passed": 1, "pass_rate": 0.5},
                                "cases": [{"private": "never return"}],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (results / "copied-older.json").write_text(
                json.dumps(
                    {
                        "schema_version": "1.0.0",
                        "mode": "offline",
                        "finished_at": "2026-11-01T10:00:00Z",
                        "summary": {"cases_total": 0, "cases_passed": 0},
                        "suites": [],
                    }
                ),
                encoding="utf-8",
            )
            with patch("src.modules.operations.operations_service.EVAL_RESULTS_DIR", results):
                self.assertEqual(
                    (await self.client.get("/api/admin/evals/latest")).status_code, 401
                )
                self.assertEqual(
                    (
                        await self.client.get(
                            "/api/admin/evals/latest", headers=self.auth_headers("user-123")
                        )
                    ).status_code,
                    403,
                )
                response = await self.client.get(
                    "/api/admin/evals/latest", headers=self.auth_headers("admin-1")
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["finished_at"], "2026-12-01T10:00:00Z")
                self.assertEqual(response.json()["suites"][0]["metrics"]["pass_rate"], 0.5)
                self.assertNotIn("cases", response.json()["suites"][0])
            with patch(
                "src.modules.operations.operations_service.EVAL_RESULTS_DIR", results / "missing"
            ):
                empty_response = await self.client.get(
                    "/api/admin/evals/latest", headers=self.auth_headers("admin-1")
                )
                self.assertEqual(empty_response.status_code, 200)
                self.assertIsNone(empty_response.json()["finished_at"])
            page = await self.client.get("/admin/evals")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Eval Control", page.text)
            self.assertIn("tab-overview", page.text)
            self.assertIn("tab-monitor", page.text)

    async def test_admin_eval_catalog_and_single_case_run_monitor(self) -> None:
        import asyncio

        from src.modules.operations.operations_service import _EVAL_JOB_MANAGER

        _EVAL_JOB_MANAGER.reset()

        # Auth & RBAC checks
        self.assertEqual((await self.client.get("/api/admin/evals/catalog")).status_code, 401)
        self.assertEqual(
            (
                await self.client.get(
                    "/api/admin/evals/catalog", headers=self.auth_headers("user-123")
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.post(
                    "/api/admin/evals/runs",
                    json={"mode": "offline", "suite_id": "uc02-itinerary"},
                    headers=self.auth_headers("user-123"),
                )
            ).status_code,
            403,
        )

        # Catalog returns ready suites and their fixture cases
        cat_resp = await self.client.get(
            "/api/admin/evals/catalog", headers=self.auth_headers("admin-1")
        )
        self.assertEqual(cat_resp.status_code, 200)
        suites = cat_resp.json()["suites"]
        uc02 = next(item for item in suites if item["suite_id"] == "uc02-itinerary")
        self.assertEqual(uc02["status"], "ready")
        self.assertGreaterEqual(len(uc02["cases"]), 1)
        first_case_id = uc02["cases"][0]["case_id"]

        # Validation error checks
        bad_no_suite = await self.client.post(
            "/api/admin/evals/runs",
            json={"mode": "offline", "case_ids": [first_case_id]},
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(bad_no_suite.status_code, 422)

        bad_suite = await self.client.post(
            "/api/admin/evals/runs",
            json={"mode": "offline", "suite_id": "nonexistent-suite"},
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(bad_suite.status_code, 404)

        bad_case = await self.client.post(
            "/api/admin/evals/runs",
            json={
                "mode": "offline",
                "suite_id": "uc02-itinerary",
                "case_ids": ["nonexistent-case"],
            },
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(bad_case.status_code, 422)

        missing_job = await self.client.get(
            "/api/admin/evals/runs/does-not-exist", headers=self.auth_headers("admin-1")
        )
        self.assertEqual(missing_job.status_code, 404)

        # Start a single-case offline run and wait for completion
        start_resp = await self.client.post(
            "/api/admin/evals/runs",
            json={
                "mode": "offline",
                "suite_id": "uc02-itinerary",
                "case_ids": [first_case_id],
                "write_report": False,
            },
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(start_resp.status_code, 202)
        job = start_resp.json()
        job_id = job["job_id"]
        self.assertEqual(job["total_cases"], 1)
        self.assertEqual(job["cases"][0]["case_id"], first_case_id)

        final_job = job
        for _ in range(100):
            poll = await self.client.get(
                f"/api/admin/evals/runs/{job_id}", headers=self.auth_headers("admin-1")
            )
            self.assertEqual(poll.status_code, 200)
            final_job = poll.json()
            if final_job["status"] in {"completed", "failed"}:
                break
            await asyncio.sleep(0.1)

        self.assertEqual(final_job["status"], "completed")
        self.assertEqual(final_job["completed_cases"], 1)
        self.assertIn(final_job["cases"][0]["status"], {"pass", "fail"})
        self.assertIsNotNone(final_job["cases"][0]["latency_ms"])

        runs_resp = await self.client.get(
            "/api/admin/evals/runs", headers=self.auth_headers("admin-1")
        )
        self.assertEqual(runs_resp.status_code, 200)
        self.assertTrue(any(item["job_id"] == job_id for item in runs_resp.json()["items"]))
        _EVAL_JOB_MANAGER.reset()

    @staticmethod
    def assert_error_envelope(response: httpx.Response, expected_path: str) -> dict[str, Any]:
        body = response.json()
        assert isinstance(body, dict)
        assert set(body.keys()) == {"path", "timestamp", "detail"}
        assert body["path"] == expected_path
        assert isinstance(body["detail"], str) and body["detail"]
        return body

    # ------------------------------------------------------------------
    # Authentication & RBAC Dependencies
    # ------------------------------------------------------------------

    async def test_auth_middleware_rejects_missing_invalid_and_refresh_tokens(self) -> None:
        unauth = await self.client.post(
            "/api/reviews",
            json={"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "Nice"},
        )
        self.assertEqual(unauth.status_code, 401)
        self.assert_error_envelope(unauth, "/api/reviews")

        bad_tokens = (
            "not-a-valid-jwt",
            make_access_token("user-123", token_type="refresh"),
            make_access_token("user-123", secret="wrong-signing-material-for-tests-only-00"),
            make_access_token("user-123", jti=None),
        )
        for token in bad_tokens:
            resp = await self.client.post(
                "/api/reviews",
                headers={"Authorization": f"Bearer {token}"},
                json={"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "Nice"},
            )
            self.assertEqual(resp.status_code, 401)
            self.assert_error_envelope(resp, "/api/reviews")

    async def test_role_middleware_validates_arguments_and_allows_any_listed_role(self) -> None:
        with self.assertRaises(ValueError):
            role_middleware()
        with self.assertRaises(ValueError):
            role_middleware("superuser")

        guard = role_middleware(UserRole.ADMIN, UserRole.OPERATOR)
        for role in ("admin", "operator"):
            user = AuthenticatedUser(user_id="u", role=role, jti="j")
            self.assertIs(await guard(user), user)
        with self.assertRaises(HTTPException) as exc:
            await guard(AuthenticatedUser(user_id="u", role="user", jti="j"))
        self.assertEqual(exc.exception.status_code, 403)

        # The JWT role claim is authoritative: a user token for an admin account is denied.
        resp = await self.client.get(
            "/api/admin/configs",
            headers={"Authorization": f"Bearer {make_access_token('admin-1', 'user')}"},
        )
        self.assertEqual(resp.status_code, 403)
        self.assert_error_envelope(resp, "/api/admin/configs")

    # ------------------------------------------------------------------
    # AC 1: Place Reviews CRUD & Ownership Isolation
    # ------------------------------------------------------------------

    async def test_ac1_create_review_happy_path_boundaries_and_poi_validation(self) -> None:
        # AC 1.1: Valid create (da-lat + rating=5, and optional rating=None, and nha-trang)
        created = await self.client.post(
            "/api/reviews",
            headers=self.auth_headers("user-123"),
            json={
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:001",
                "rating": 5,
                "body": "Great waterfall!",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        data = created.json()
        self.assertEqual(data["status"], "pending")
        self.assertEqual(data["user_id"], "user-123")
        self.assertEqual(data["destination_id"], "da-lat")
        self.assertEqual(data["poi_id"], "da-lat:poi:001")
        self.assertEqual(data["rating"], 5)
        self.assertEqual(data["body"], "Great waterfall!")
        UUID(data["place_review_id"])

        created_no_rating = await self.client.post(
            "/api/reviews",
            headers=self.auth_headers("user-123"),
            json={
                "destination_id": "nha-trang",
                "poi_id": "nha-trang:poi:001",
                "body": "Beautiful Cham heritage site",
            },
        )
        self.assertEqual(created_no_rating.status_code, 201)
        self.assertIsNone(created_no_rating.json()["rating"])
        self.assertEqual(created_no_rating.json()["status"], "pending")

        # Boundaries: rating 1, 5, max body length 5000 succeed
        max_body = await self.client.post(
            "/api/reviews",
            headers=self.auth_headers("user-123"),
            json={
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:002",
                "rating": 1,
                "body": "a" * 5000,
            },
        )
        self.assertEqual(max_body.status_code, 201)

        # Invalid payloads (rating 0/6/str/bool, blank body, 5001 chars, spoofed user_id/status)
        for bad in (
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "rating": 0, "body": "x"},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "rating": 6, "body": "x"},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "rating": "5", "body": "x"},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "rating": True, "body": "x"},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "   "},
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:001", "body": "a" * 5001},
            {
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:001",
                "body": "x",
                "user_id": "user-456",
            },
            {
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:001",
                "body": "x",
                "status": "public",
            },
        ):
            resp = await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json=bad,
            )
            self.assertEqual(resp.status_code, 422, f"Expected 422 for {bad}")
            self.assert_error_envelope(resp, "/api/reviews")

        # AC 1.2: Invalid POI / cross-destination mismatch / invalid destination
        for invalid_geo in (
            {"destination_id": "da-lat", "poi_id": "da-lat:poi:non-existent", "body": "ok"},
            {"destination_id": "da-lat", "poi_id": "nha-trang:poi:001", "body": "ok"},
            {"destination_id": "bangkok", "poi_id": "da-lat:poi:001", "body": "ok"},
        ):
            resp = await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json=invalid_geo,
            )
            self.assertEqual(resp.status_code, 422)
            self.assert_error_envelope(resp, "/api/reviews")

        self.assertEqual(len(self.db.rows_for(PlaceReviewModel)), 3)

    async def test_ac1_create_review_accepts_hotel_pois_031_to_040_and_rejects_cross_destination(
        self,
    ) -> None:
        for destination_id, poi_id in (
            ("da-lat", "da-lat:poi:035"),
            ("nha-trang", "nha-trang:poi:035"),
        ):
            with self.subTest(destination_id=destination_id, poi_id=poi_id):
                resp = await self.client.post(
                    "/api/reviews",
                    headers=self.auth_headers("user-123"),
                    json={
                        "destination_id": destination_id,
                        "poi_id": poi_id,
                        "rating": 4,
                        "body": "Clean hotel stay",
                    },
                )
                self.assertEqual(resp.status_code, 201, resp.text)
                self.assertEqual(resp.json()["poi_id"], poi_id)

        mismatch = await self.client.post(
            "/api/reviews",
            headers=self.auth_headers("user-123"),
            json={
                "destination_id": "da-lat",
                "poi_id": "nha-trang:poi:035",
                "body": "Wrong city",
            },
        )
        self.assertEqual(mismatch.status_code, 422)
        self.assert_error_envelope(mismatch, "/api/reviews")

    async def test_ac1_list_own_edit_ownership_isolation_and_public_filtering(self) -> None:
        # Create reviews for user-123 and user-456
        r1 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 5,
                    "body": "u123 pending",
                },
            )
        ).json()
        r2 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 4,
                    "body": "u123 will be public",
                },
            )
        ).json()
        r3 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 2,
                    "body": "u123 will be rejected",
                },
            )
        ).json()
        r4 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 3,
                    "body": "u123 will be hidden",
                },
            )
        ).json()
        r_other_poi = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-456"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:002",
                    "rating": 5,
                    "body": "u456 poi 002 public",
                },
            )
        ).json()
        r_other_dest = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-456"),
                json={
                    "destination_id": "nha-trang",
                    "poi_id": "nha-trang:poi:001",
                    "rating": 5,
                    "body": "u456 nha trang public",
                },
            )
        ).json()

        # Moderate to populate pending, public, rejected, hidden
        await self.client.post(
            f"/api/moderation/reviews/{r2['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "approve"},
        )
        await self.client.post(
            f"/api/moderation/reviews/{r3['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "reject", "reason": "Off-topic"},
        )
        await self.client.post(
            f"/api/moderation/reviews/{r4['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "hide", "reason": "Spam"},
        )
        await self.client.post(
            f"/api/moderation/reviews/{r_other_poi['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "approve"},
        )
        await self.client.post(
            f"/api/moderation/reviews/{r_other_dest['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "approve"},
        )

        # AC 1.3: GET /api/reviews/me returns only user-123 reviews across all statuses
        me_resp = await self.client.get("/api/reviews/me", headers=self.auth_headers("user-123"))
        self.assertEqual(me_resp.status_code, 200)
        me_items = me_resp.json()["items"]
        self.assertEqual(len(me_items), 4)
        self.assertTrue(all(item["user_id"] == "user-123" for item in me_items))

        me_u456_dalat = await self.client.get(
            "/api/reviews/me?destination_id=da-lat",
            headers=self.auth_headers("user-456"),
        )
        self.assertEqual(me_u456_dalat.status_code, 200)
        self.assertEqual(
            [item["place_review_id"] for item in me_u456_dalat.json()["items"]],
            [r_other_poi["place_review_id"]],
        )
        bad_me_filter = await self.client.get(
            "/api/reviews/me?destination_id=invalid-city",
            headers=self.auth_headers("user-123"),
        )
        self.assertEqual(bad_me_filter.status_code, 422)

        # AC 1.4: Owner edit updates body/rating/updated_at without mutating immutable fields
        edited = await self.client.patch(
            f"/api/reviews/{r1['place_review_id']}",
            headers=self.auth_headers("user-123"),
            json={"body": "Updated waterfall review", "rating": 4},
        )
        self.assertEqual(edited.status_code, 200)
        ed_json = edited.json()
        self.assertEqual(ed_json["body"], "Updated waterfall review")
        self.assertEqual(ed_json["rating"], 4)
        self.assertEqual(ed_json["destination_id"], "da-lat")
        self.assertEqual(ed_json["poi_id"], "da-lat:poi:001")
        self.assertEqual(ed_json["user_id"], "user-123")
        self.assertEqual(ed_json["status"], "pending")
        self.assertGreaterEqual(
            datetime.fromisoformat(ed_json["updated_at"]),
            datetime.fromisoformat(r1["updated_at"]),
        )

        # Clearing rating explicitly sets rating to None without touching body or status
        cleared_rating = await self.client.patch(
            f"/api/reviews/{r1['place_review_id']}",
            headers=self.auth_headers("user-123"),
            json={"rating": None},
        )
        self.assertEqual(cleared_rating.status_code, 200)
        self.assertIsNone(cleared_rating.json()["rating"])
        self.assertEqual(cleared_rating.json()["body"], "Updated waterfall review")
        self.assertEqual(cleared_rating.json()["status"], "pending")

        # Immutable fields rejected if passed in PATCH
        for immutable_attempt in (
            {"status": "public"},
            {"user_id": "user-456"},
            {"destination_id": "nha-trang"},
            {"poi_id": "da-lat:poi:002"},
            {},
            {"body": None},
        ):
            bad_patch = await self.client.patch(
                f"/api/reviews/{r1['place_review_id']}",
                headers=self.auth_headers("user-123"),
                json=immutable_attempt,
            )
            self.assertEqual(bad_patch.status_code, 422)

        # AC 1.5: Non-owner edit rejected with 403 and data untouched
        forbidden_edit = await self.client.patch(
            f"/api/reviews/{r1['place_review_id']}",
            headers=self.auth_headers("user-456"),
            json={"body": "Tampered by user-456"},
        )
        self.assertEqual(forbidden_edit.status_code, 403)
        self.assert_error_envelope(forbidden_edit, f"/api/reviews/{r1['place_review_id']}")
        persisted_r1 = next(
            row
            for row in self.db.rows_for(PlaceReviewModel)
            if str(row.place_review_id) == r1["place_review_id"]
        )
        self.assertEqual(persisted_r1.body, "Updated waterfall review")

        # Missing review -> 404
        missing_edit = await self.client.patch(
            f"/api/reviews/{uuid4()}",
            headers=self.auth_headers("user-123"),
            json={"body": "Missing"},
        )
        self.assertEqual(missing_edit.status_code, 404)

        # AC 1.6: Public review list returns ONLY status == "public" for exact destination & poi
        pub_resp = await self.client.get(
            "/api/reviews/public?destination_id=da-lat&poi_id=da-lat:poi:001"
        )
        self.assertEqual(pub_resp.status_code, 200)
        pub_items = pub_resp.json()["items"]
        self.assertEqual(len(pub_items), 1)
        self.assertEqual(pub_items[0]["place_review_id"], r2["place_review_id"])
        self.assertEqual(pub_items[0]["status"], "public")

        # Cross-POI isolation within same destination and cross-destination isolation
        pub_poi2 = await self.client.get(
            "/api/reviews/public?destination_id=da-lat&poi_id=da-lat:poi:002"
        )
        self.assertEqual(pub_poi2.status_code, 200)
        self.assertEqual(
            [item["place_review_id"] for item in pub_poi2.json()["items"]],
            [r_other_poi["place_review_id"]],
        )
        pub_nt = await self.client.get(
            "/api/reviews/public?destination_id=nha-trang&poi_id=nha-trang:poi:001"
        )
        self.assertEqual(pub_nt.status_code, 200)
        self.assertEqual(
            [item["place_review_id"] for item in pub_nt.json()["items"]],
            [r_other_dest["place_review_id"]],
        )

        # Malformed UUID path parameters rejected with 422 ErrorEnvelope
        bad_uuid = await self.client.patch(
            "/api/reviews/not-a-uuid",
            headers=self.auth_headers("user-123"),
            json={"body": "Bad UUID"},
        )
        self.assertEqual(bad_uuid.status_code, 422)
        self.assert_error_envelope(bad_uuid, "/api/reviews/not-a-uuid")

        # Missing or invalid query params -> 422
        for query in (
            "",
            "?destination_id=da-lat",
            "?poi_id=da-lat:poi:001",
            "?destination_id=da-lat&poi_id=%20%20",
            "?destination_id=unknown-city&poi_id=da-lat:poi:001",
        ):
            bad_pub = await self.client.get(f"/api/reviews/public{query}")
            self.assertEqual(bad_pub.status_code, 422)
            self.assert_error_envelope(bad_pub, "/api/reviews/public")

    # ------------------------------------------------------------------
    # AC 2: Review Reporting & Duplicate Protection
    # ------------------------------------------------------------------

    async def test_ac2_reporting_duplicate_prevention_and_status_protection(self) -> None:
        r1 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 5,
                    "body": "Review 1",
                },
            )
        ).json()
        r2 = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:002",
                    "rating": 4,
                    "body": "Review 2",
                },
            )
        ).json()
        r1_id = r1["place_review_id"]
        r2_id = r2["place_review_id"]

        # AC 2.1: Submit report
        rep = await self.client.post(
            f"/api/reviews/{r1_id}/reports",
            headers=self.auth_headers("user-123"),
            json={"reason": "spam", "detail": "Commercial spam"},
        )
        self.assertEqual(rep.status_code, 201)
        rep_json = rep.json()
        self.assertEqual(rep_json["status"], "open")
        self.assertEqual(rep_json["reporter_user_id"], "user-123")
        self.assertEqual(rep_json["reason"], "spam")
        self.assertEqual(rep_json["detail"], "Commercial spam")
        self.assertIsNone(rep_json["resolved_at"])

        # Missing review -> 404
        missing_rep = await self.client.post(
            f"/api/reviews/{uuid4()}/reports",
            headers=self.auth_headers("user-123"),
            json={"reason": "spam"},
        )
        self.assertEqual(missing_rep.status_code, 404)

        # AC 2.2: Duplicate report by same user on same review -> 409 Conflict
        dup = await self.client.post(
            f"/api/reviews/{r1_id}/reports",
            headers=self.auth_headers("user-123"),
            json={"reason": "abuse", "detail": "Duplicate attempt"},
        )
        self.assertEqual(dup.status_code, 409)
        self.assert_error_envelope(dup, f"/api/reviews/{r1_id}/reports")

        # Another user can report the same review; same user can report a different review
        other_user_rep = await self.client.post(
            f"/api/reviews/{r1_id}/reports",
            headers=self.auth_headers("user-456"),
            json={"reason": "false_information"},
        )
        self.assertEqual(other_user_rep.status_code, 201)
        same_user_other_review = await self.client.post(
            f"/api/reviews/{r2_id}/reports",
            headers=self.auth_headers("user-123"),
            json={"reason": "irrelevant"},
        )
        self.assertEqual(same_user_other_review.status_code, 201)

        # Simulate DB IntegrityError race on commit -> mapped to 409 cleanly
        self.db.fail_next_commit = IntegrityError(
            "uq_review_reports_review_reporter", {}, Exception("race duplicate")
        )
        race_rep = await self.client.post(
            f"/api/reviews/{r2_id}/reports",
            headers=self.auth_headers("user-456"),
            json={"reason": "other"},
        )
        self.assertEqual(race_rep.status_code, 409)

        # AC 2.3: Client cannot set status on creation or mutate report status as regular user
        for bad_create in (
            {"reason": "spam", "status": "resolved"},
            {"reason": "spam", "reporter_user_id": "user-456"},
        ):
            res = await self.client.post(
                f"/api/reviews/{r2_id}/reports",
                headers=self.auth_headers("operator-1"),
                json=bad_create,
            )
            self.assertEqual(res.status_code, 422)

        report_id = rep_json["review_report_id"]
        user_list_reports = await self.client.get(
            "/api/moderation/reports",
            headers=self.auth_headers("user-123"),
        )
        self.assertEqual(user_list_reports.status_code, 403)
        user_mutate_report = await self.client.patch(
            f"/api/moderation/reports/{report_id}",
            headers=self.auth_headers("user-123"),
            json={"status": "resolved"},
        )
        self.assertEqual(user_mutate_report.status_code, 403)

        # Operator can list and update report status (with audit log)
        op_list = await self.client.get(
            f"/api/moderation/reports?status=open&place_review_id={r1_id}",
            headers=self.auth_headers("operator-1"),
        )
        self.assertEqual(op_list.status_code, 200)
        self.assertEqual(len(op_list.json()["items"]), 2)

        reviewing = await self.client.patch(
            f"/api/moderation/reports/{report_id}",
            headers=self.auth_headers("operator-1"),
            json={"status": "reviewing"},
        )
        self.assertEqual(reviewing.status_code, 200)
        self.assertEqual(reviewing.json()["status"], "reviewing")
        self.assertIsNone(reviewing.json()["resolved_at"])

        resolved = await self.client.patch(
            f"/api/moderation/reports/{report_id}",
            headers=self.auth_headers("admin-1"),
            json={"status": "resolved"},
        )
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(resolved.json()["status"], "resolved")
        self.assertIsNotNone(resolved.json()["resolved_at"])

    # ------------------------------------------------------------------
    # AC 3: Review Moderation & Audit History
    # ------------------------------------------------------------------

    async def test_ac3_moderation_rbac_actions_and_immutable_logs(self) -> None:
        r = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 5,
                    "body": "Great view",
                },
            )
        ).json()
        rid = r["place_review_id"]

        # AC 3.1: Regular user blocked with 403
        for method, path, payload in (
            ("POST", f"/api/moderation/reviews/{rid}", {"action": "approve"}),
            ("GET", f"/api/moderation/reviews/{rid}/logs", None),
        ):
            res = await self.client.request(
                method,
                path,
                headers=self.auth_headers("user-123"),
                json=payload,
            )
            self.assertEqual(res.status_code, 403)
            self.assert_error_envelope(res, path)

        # AC 3.2 & 3.3: Operator & Admin execute all 4 moderation actions sequentially
        transitions = [
            ("operator-1", "approve", "Verified stay", "public"),
            ("operator-1", "hide", "Flagged temporarily", "hidden"),
            ("admin-1", "restore", "False positive", "public"),
            ("admin-1", "reject", "Policy violation", "rejected"),
        ]
        for actor, action, reason, expected_status in transitions:
            mod_res = await self.client.post(
                f"/api/moderation/reviews/{rid}",
                headers=self.auth_headers(actor),
                json={"action": action, "reason": reason},
            )
            self.assertEqual(mod_res.status_code, 200, mod_res.text)
            self.assertEqual(mod_res.json()["status"], expected_status)

        # Verify 4 separate immutable moderation log rows
        mod_logs = self.db.rows_for(ReviewModerationLogModel)
        self.assertEqual(len(mod_logs), 4)
        self.assertEqual([m.action for m in mod_logs], ["approve", "hide", "restore", "reject"])
        self.assertEqual(
            [m.moderator_user_id for m in mod_logs],
            ["operator-1", "operator-1", "admin-1", "admin-1"],
        )

        # Verify audit_access_logs recorded for every moderation action
        audits = self.db.rows_for(AuditAccessLogModel)
        self.assertEqual(len(audits), 4)
        for audit, (actor, action, _, expected_status) in zip(audits, transitions, strict=True):
            self.assertEqual(audit.actor_user_id, actor)
            self.assertEqual(audit.subject_user_id, "user-123")
            self.assertEqual(audit.action, f"moderate_review:{action}")
            self.assertEqual(audit.resource_type, "place_reviews")
            self.assertEqual(audit.resource_id, rid)
            self.assertEqual(audit.outcome, "allowed")
            self.assertEqual(audit.metadata_json["new_status"], expected_status)

        # Operator can inspect moderation logs (records audit log too)
        logs_res = await self.client.get(
            f"/api/moderation/reviews/{rid}/logs",
            headers=self.auth_headers("operator-1"),
        )
        self.assertEqual(logs_res.status_code, 200)
        self.assertEqual(len(logs_res.json()["items"]), 4)

        # Missing review -> 404
        missing_mod = await self.client.post(
            f"/api/moderation/reviews/{uuid4()}",
            headers=self.auth_headers("operator-1"),
            json={"action": "approve"},
        )
        self.assertEqual(missing_mod.status_code, 404)

        # AC 3.4: No update/delete methods exist for moderation logs
        for method in ("PUT", "PATCH", "DELETE"):
            res = await self.client.request(
                method,
                f"/api/moderation/reviews/{rid}/logs",
                headers=self.auth_headers("admin-1"),
                json={},
            )
            self.assertEqual(res.status_code, 405)

    # ------------------------------------------------------------------
    # AC 4: Operator Proposals & Secret Rejection
    # ------------------------------------------------------------------

    async def test_ac4_operator_proposals_secret_rejection_and_review(self) -> None:
        # AC 4.1: Submit valid proposal (as user and as operator, with and without destination_id)
        p_user = await self.client.post(
            "/api/operator/proposals",
            headers=self.auth_headers("user-123"),
            json={
                "proposal_type": "poi_hours_update",
                "destination_id": "da-lat",
                "payload": {"poi_id": "da-lat:poi:002", "opening_hours": "Mo-Su 07:30-17:00"},
                "rationale": "Confirmed on official notice board",
            },
        )
        self.assertEqual(p_user.status_code, 201)
        p_user_json = p_user.json()
        self.assertEqual(p_user_json["status"], "pending")
        self.assertEqual(p_user_json["submitted_by_user_id"], "user-123")
        self.assertIsNone(p_user_json["reviewed_by_user_id"])
        self.assertIsNone(p_user_json["reviewed_at"])

        p_op = await self.client.post(
            "/api/operator/proposals",
            headers=self.auth_headers("operator-1"),
            json={
                "proposal_type": "catalog_tag_cleanup",
                "destination_id": None,
                "payload": {"tags_to_merge": ["cafes", "coffee"]},
                "rationale": "Consistent tag naming",
            },
        )
        self.assertEqual(p_op.status_code, 201)

        # Invalid destination_id -> 422
        bad_dest = await self.client.post(
            "/api/operator/proposals",
            headers=self.auth_headers("operator-1"),
            json={
                "proposal_type": "poi_hours_update",
                "destination_id": "unknown-city",
                "payload": {"poi_id": "x"},
                "rationale": "Test",
            },
        )
        self.assertEqual(bad_dest.status_code, 422)

        # Regular user sees only own proposals (no audit log); operator sees all (audit logged)
        user_list = await self.client.get(
            "/api/operator/proposals",
            headers=self.auth_headers("user-123"),
        )
        self.assertEqual(user_list.status_code, 200)
        self.assertEqual(
            [item["operator_proposal_id"] for item in user_list.json()["items"]],
            [p_user_json["operator_proposal_id"]],
        )
        self.assertEqual(len(self.db.rows_for(AuditAccessLogModel)), 0)

        op_list = await self.client.get(
            "/api/operator/proposals",
            headers=self.auth_headers("operator-1"),
        )
        self.assertEqual(op_list.status_code, 200)
        self.assertEqual(len(op_list.json()["items"]), 2)
        op_audits = self.db.rows_for(AuditAccessLogModel)
        self.assertEqual(len(op_audits), 1)
        self.assertEqual(op_audits[0].action, "list_operator_proposals")
        self.assertEqual(op_audits[0].actor_user_id, "operator-1")

        # AC 4.2: Secret & locked-policy payloads rejected with 422 and never persisted
        k_api_key = "api" + "_key"
        k_secret = "secret"
        k_password = "password"
        k_token = "token"
        k_credential = "credential"
        k_jwt_secret = "jwt" + "_secret"
        k_supabase_key = "supabase" + "_key"
        k_retention = "retention" + "_days"
        k_decisions = "decisions"
        k_policy_override = "policy" + "_override"
        placeholder = "synthetic-placeholder"

        forbidden_proposals: list[dict[str, Any]] = [
            {
                "proposal_type": "poi_update",
                "payload": {k_api_key: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_secret: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_password: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_token: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_credential: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_jwt_secret: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_supabase_key: placeholder},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_retention: 90},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {k_decisions: {"D-01": "override"}},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"nested": {"deep": [{"clientSecret": placeholder}]}},
                "rationale": "bad",
            },
            {
                "proposal_type": k_policy_override,
                "payload": {"note": "try override"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"header": "Bearer " + "synthetic12345678"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"dsn": "postgresql://" + "user:placeholder@host:5432/db"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"val": "sk-" + "synthetic1234567890"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"val": "AIza" + "SyntheticValue1234567890"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"val": "-----BEGIN " + "PRIVATE KEY-----"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"val": "eyJ" + "aaaaaaaaa.bbbbbbbbb.ccccccccc"},
                "rationale": "bad",
            },
            {
                "proposal_type": "poi_update",
                "payload": {"note": "Edit decisions.md rule"},
                "rationale": "bad",
            },
        ]
        for bad_prop in forbidden_proposals:
            res = await self.client.post(
                "/api/operator/proposals",
                headers=self.auth_headers("operator-1"),
                json=bad_prop,
            )
            self.assertEqual(res.status_code, 422, f"Should reject {bad_prop}")
            self.assertIn("secret or locked policy", res.json()["detail"].lower())

        # Still only the 2 valid proposals persisted
        self.assertEqual(len(self.db.rows_for(OperatorProposalModel)), 2)

        # AC 4.3: Reviewing proposal
        pid = p_user_json["operator_proposal_id"]
        pid2 = p_op.json()["operator_proposal_id"]

        user_review_attempt = await self.client.post(
            f"/api/operator/proposals/{pid}/review",
            headers=self.auth_headers("user-123"),
            json={"action": "approved"},
        )
        self.assertEqual(user_review_attempt.status_code, 403)

        approved = await self.client.post(
            f"/api/operator/proposals/{pid}/review",
            headers=self.auth_headers("operator-1"),
            json={"action": "approved", "rationale": "Matches verified hours"},
        )
        self.assertEqual(approved.status_code, 200)
        app_json = approved.json()
        self.assertEqual(app_json["status"], "approved")
        self.assertEqual(app_json["reviewed_by_user_id"], "operator-1")
        self.assertIsNotNone(app_json["reviewed_at"])

        # Re-reviewing an already reviewed proposal -> 409 Conflict
        re_review = await self.client.post(
            f"/api/operator/proposals/{pid}/review",
            headers=self.auth_headers("admin-1"),
            json={"action": "rejected"},
        )
        self.assertEqual(re_review.status_code, 409)

        # Admin can reject second proposal
        rejected = await self.client.post(
            f"/api/operator/proposals/{pid2}/review",
            headers=self.auth_headers("admin-1"),
            json={"action": "rejected", "rationale": "Not needed"},
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.json()["status"], "rejected")

        # Missing proposal -> 404
        missing_prop = await self.client.post(
            f"/api/operator/proposals/{uuid4()}/review",
            headers=self.auth_headers("operator-1"),
            json={"action": "approved"},
        )
        self.assertEqual(missing_prop.status_code, 404)

    # ------------------------------------------------------------------
    # AC 5: Admin System Configs & Non-Sensitive Enforcement
    # ------------------------------------------------------------------

    async def test_ac5_admin_configs_rbac_upsert_and_secret_rejection(self) -> None:
        # AC 5.1: Both user and operator rejected with 403
        for role_uid in ("user-123", "operator-1"):
            get_res = await self.client.get(
                "/api/admin/configs", headers=self.auth_headers(role_uid)
            )
            self.assertEqual(get_res.status_code, 403)
            self.assert_error_envelope(get_res, "/api/admin/configs")

            put_res = await self.client.put(
                "/api/admin/configs/ui_theme",
                headers=self.auth_headers(role_uid),
                json={"value_json": {"theme": "dark"}, "description": "Default UI theme"},
            )
            self.assertEqual(put_res.status_code, 403)
            self.assert_error_envelope(put_res, "/api/admin/configs/ui_theme")

        # AC 5.2: Admin create + upsert
        created = await self.client.put(
            "/api/admin/configs/ui_theme",
            headers=self.auth_headers("admin-1"),
            json={"value_json": {"theme": "dark"}, "description": "Default UI theme"},
        )
        self.assertEqual(created.status_code, 200)
        c_json = created.json()
        self.assertEqual(c_json["config_key"], "ui_theme")
        self.assertEqual(c_json["value_json"], {"theme": "dark"})
        self.assertEqual(c_json["description"], "Default UI theme")
        self.assertEqual(c_json["updated_by_user_id"], "admin-1")

        # Upsert existing key by admin-2
        updated = await self.client.put(
            "/api/admin/configs/ui_theme",
            headers=self.auth_headers("admin-2"),
            json={"value_json": {"theme": "light"}, "description": "Updated UI theme"},
        )
        self.assertEqual(updated.status_code, 200)
        u_json = updated.json()
        self.assertEqual(u_json["value_json"], {"theme": "light"})
        self.assertEqual(u_json["updated_by_user_id"], "admin-2")
        self.assertGreaterEqual(
            datetime.fromisoformat(u_json["updated_at"]),
            datetime.fromisoformat(c_json["updated_at"]),
        )

        # GET returns single updated config
        listed = await self.client.get("/api/admin/configs", headers=self.auth_headers("admin-1"))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()["items"]), 1)
        self.assertEqual(listed.json()["items"][0]["value_json"], {"theme": "light"})

        # AC 5.3: Secret & locked policy config keys and payloads rejected with 422
        forbidden_keys = (
            "supabase" + "_key",
            "jwt" + "_secret",
            "gemini_" + "api_key",
            "retention" + "_days",
            "decisions",
            "locked" + "_policy",
            "database" + "_url",
            "bad key",
            "k" * 129,
        )
        for bad_key in forbidden_keys:
            res = await self.client.put(
                f"/api/admin/configs/{bad_key}",
                headers=self.auth_headers("admin-1"),
                json={"value_json": {"enabled": True}, "description": "Should fail"},
            )
            self.assertEqual(res.status_code, 422, f"Expected 422 for key {bad_key!r}")

        k_gemini = "gemini_" + "api_key"
        k_jwt = "jwt" + "_secret"
        k_sb = "supabase" + "_key"
        forbidden_values: list[dict[str, Any]] = [
            {k_sb: "placeholder"},
            {"nested": {k_jwt: "placeholder"}},
            {k_gemini: "placeholder"},
            {"retention" + "_days": 30},
            {"override": "decisions.md"},
            {"rule": "disable_audit"},
            {"conn": "postgresql://" + "u:p@h/db"},
        ]
        for bad_val in forbidden_values:
            res = await self.client.put(
                "/api/admin/configs/feature_flags",
                headers=self.auth_headers("admin-1"),
                json={"value_json": bad_val, "description": "Should fail"},
            )
            self.assertEqual(res.status_code, 422, f"Expected 422 for value {bad_val!r}")

        # Verify rejected configs were never saved
        configs_after = self.db.rows_for(SystemConfigModel)
        self.assertEqual([c.config_key for c in configs_after], ["ui_theme"])

    # ------------------------------------------------------------------
    # AC 6: Immutable Audit Access Logs
    # ------------------------------------------------------------------

    async def test_ac6_audit_logs_recording_pagination_filtering_and_immutability(self) -> None:
        # Generate multiple distinct audited actions with slight timestamps differences
        review = (
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 5,
                    "body": "Great!",
                },
            )
        ).json()
        await self.client.post(
            f"/api/moderation/reviews/{review['place_review_id']}",
            headers=self.auth_headers("operator-1"),
            json={"action": "approve"},
        )
        prop = (
            await self.client.post(
                "/api/operator/proposals",
                headers=self.auth_headers("user-456"),
                json={
                    "proposal_type": "poi_note",
                    "destination_id": "da-lat",
                    "payload": {"poi_id": "da-lat:poi:001", "note": "Parking nearby"},
                    "rationale": "Field check",
                },
            )
        ).json()
        await self.client.post(
            f"/api/operator/proposals/{prop['operator_proposal_id']}/review",
            headers=self.auth_headers("operator-1"),
            json={"action": "approved"},
        )
        await self.client.put(
            "/api/admin/configs/max_reviews_per_page",
            headers=self.auth_headers("admin-1"),
            json={"value_json": {"value": 20}, "description": "Page size"},
        )

        # AC 6.2: Non-admins get 403
        for uid in ("user-123", "operator-1"):
            forbidden = await self.client.get(
                "/api/admin/audit-logs", headers=self.auth_headers(uid)
            )
            self.assertEqual(forbidden.status_code, 403)
            self.assert_error_envelope(forbidden, "/api/admin/audit-logs")

        # Admin pagination check
        page1 = await self.client.get(
            "/api/admin/audit-logs?limit=2&offset=0",
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(page1.status_code, 200)
        p1 = page1.json()
        self.assertEqual(p1["total"], 3)
        self.assertEqual(p1["limit"], 2)
        self.assertEqual(p1["offset"], 0)
        self.assertEqual(len(p1["items"]), 2)

        page2 = await self.client.get(
            "/api/admin/audit-logs?limit=2&offset=2",
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(page2.status_code, 200)
        p2 = page2.json()
        self.assertEqual(p2["total"], 3)
        self.assertEqual(len(p2["items"]), 1)

        seen_ids = {item["audit_access_log_id"] for item in p1["items"] + p2["items"]}
        self.assertEqual(len(seen_ids), 3)

        # Filtering by actor, subject, resource_type, action
        filtered = await self.client.get(
            "/api/admin/audit-logs?actor_user_id=admin-1&resource_type=system_configs",
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(filtered.status_code, 200)
        f_json = filtered.json()
        self.assertEqual(f_json["total"], 1)
        self.assertEqual(f_json["items"][0]["action"], "upsert_system_config")
        self.assertEqual(f_json["items"][0]["outcome"], "allowed")

        by_subject = await self.client.get(
            "/api/admin/audit-logs?subject_user_id=user-456&action=review_operator_proposal:approved",
            headers=self.auth_headers("admin-1"),
        )
        self.assertEqual(by_subject.status_code, 200)
        self.assertEqual(by_subject.json()["total"], 1)
        self.assertEqual(by_subject.json()["items"][0]["subject_user_id"], "user-456")

        # Invalid pagination parameters -> 422
        for query in ("?limit=0", "?limit=201", "?offset=-1"):
            bad = await self.client.get(
                f"/api/admin/audit-logs{query}",
                headers=self.auth_headers("admin-1"),
            )
            self.assertEqual(bad.status_code, 422)

        # AC 6.3: No mutation endpoints exist on audit logs
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            res = await self.client.request(
                method,
                "/api/admin/audit-logs",
                headers=self.auth_headers("admin-1"),
                json={},
            )
            self.assertEqual(res.status_code, 405)

    # ------------------------------------------------------------------
    # Transaction Rollback & CORS
    # ------------------------------------------------------------------

    async def test_db_failure_rolls_back_and_leaves_no_partial_state(self) -> None:
        self.db.fail_next_commit = RuntimeError("Simulated DB failure")
        with self.assertRaises(RuntimeError):
            await self.client.post(
                "/api/reviews",
                headers=self.auth_headers("user-123"),
                json={
                    "destination_id": "da-lat",
                    "poi_id": "da-lat:poi:001",
                    "rating": 5,
                    "body": "Should roll back",
                },
            )
        self.assertEqual(len(self.db.rows_for(PlaceReviewModel)), 0)

        # Config upsert failure leaves neither config nor audit log
        self.db.fail_next_commit = RuntimeError("Simulated DB failure")
        with self.assertRaises(RuntimeError):
            await self.client.put(
                "/api/admin/configs/ui_theme",
                headers=self.auth_headers("admin-1"),
                json={"value_json": {"theme": "dark"}, "description": "Should roll back"},
            )
        self.assertEqual(len(self.db.rows_for(SystemConfigModel)), 0)
        self.assertEqual(len(self.db.rows_for(AuditAccessLogModel)), 0)

    async def test_cors_allows_put_and_patch_preflight(self) -> None:
        for method, path in (
            ("PUT", "/api/admin/configs/ui_theme"),
            ("PATCH", f"/api/reviews/{uuid4()}"),
        ):
            preflight = await self.client.options(
                path,
                headers={
                    "Origin": "http://localhost:8081",
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "Authorization,Content-Type",
                },
            )
            self.assertEqual(preflight.status_code, 200)
            self.assertEqual(
                preflight.headers.get("access-control-allow-origin"), "http://localhost:8081"
            )
            allow_methods = preflight.headers.get("access-control-allow-methods", "")
            self.assertIn(method, allow_methods)

    async def test_destination_catalog_unavailable_maps_to_503(self) -> None:
        from src.modules.community.community_dto import CreatePlaceReviewRequest
        from src.modules.community.community_service import CommunityService

        service = CommunityService(db=InMemoryAsyncSession(self.db))  # type: ignore[arg-type]
        with patch(
            "src.modules.community.community_service.DestinationRegistry",
            side_effect=OSError("missing manifest"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await service.create_review(
                    CreatePlaceReviewRequest(
                        destination_id="da-lat",
                        poi_id="da-lat:poi:001",
                        body="Test",
                    ),
                    "user-123",
                )
            self.assertEqual(ctx.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
