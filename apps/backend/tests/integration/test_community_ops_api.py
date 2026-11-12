"""PS3.1.9 PostgreSQL integration tests against an isolated Supabase test schema."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID

import httpx
from sqlalchemy import select, text

from src.app import app
from src.core.setting import get_settings
from src.models.audit_access_logs import AuditAccessLogModel
from src.models.operator_proposals import OperatorProposalModel
from src.models.place_reviews import PlaceReviewModel
from src.models.review_moderation_logs import ReviewModerationLogModel
from src.models.review_reports import ReviewReportModel
from src.models.system_configs import SystemConfigModel
from tests.auth_helpers import (
    SYNTHETIC_ACCESS_MATERIAL,
    SYNTHETIC_REFRESH_MATERIAL,
    make_access_token,
    make_token,
)
from tests.integration.base import (
    SYNTHETIC_PASSWORD_HASH,
    IsolatedSupabaseIntegrationTestCase,
)

COMMUNITY_OPS_TABLES = (
    "review_reports",
    "review_moderation_logs",
    "place_reviews",
    "operator_proposals",
    "system_configs",
    "audit_access_logs",
)


ROLE_BY_USER = {"operator-a": "operator", "admin-a": "admin"}


class CommunityOpsPostgresIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        assert self.test_engine is not None
        async with self.test_engine.connect() as conn:
            qualified = ", ".join(f"{self.expected_schema}.{t}" for t in COMMUNITY_OPS_TABLES)
            await conn.execute(text(f"TRUNCATE TABLE {qualified} RESTART IDENTITY CASCADE;"))
            await conn.commit()

        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
        )
        self.settings_patch = patch(
            "src.modules.auth.auth_service.get_settings", return_value=settings
        )
        self.settings_patch.start()
        self.middleware_settings_patch = patch("src.app.get_settings", return_value=settings)
        self.middleware_settings_patch.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.middleware_settings_patch.stop()
        self.settings_patch.stop()
        await super().asyncTearDown()

    async def seed_role_users(self) -> None:
        assert self.test_sessionmaker is not None
        now = datetime.now(UTC)
        rows = [
            ("user-a", "user", "active"),
            ("user-b", "user", "active"),
            ("operator-a", "operator", "active"),
            ("admin-a", "admin", "active"),
            ("disabled-a", "user", "disabled"),
        ]
        async with self.test_sessionmaker() as session:
            for user_id, role, status in rows:
                await session.execute(
                    text(
                        "INSERT INTO users "
                        "(user_id, email, password_hash, role, status, created_at, updated_at) "
                        "VALUES (:uid, :email, :hash, :role, :status, :now, :now)"
                    ),
                    {
                        "uid": user_id,
                        "email": f"{user_id}@example.test",
                        "hash": SYNTHETIC_PASSWORD_HASH,
                        "role": role,
                        "status": status,
                        "now": now,
                    },
                )
            await session.commit()

    def headers(self, subject: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {make_access_token(subject, ROLE_BY_USER.get(subject, 'user'))}"
        }

    async def test_reviews_reports_and_moderation_persisted_in_postgres(self) -> None:
        await self.seed_role_users()
        assert self.test_sessionmaker is not None

        # Stateless JWT: an inactive user cannot obtain new tokens through refresh.
        disabled_resp = await self.client.post(
            "/api/auth/refresh",
            json={"refresh_token": make_token("disabled-a", token_type="refresh")},
        )
        self.assertEqual(disabled_resp.status_code, 401)

        # Create review
        created = await self.client.post(
            "/api/reviews",
            headers=self.headers("user-a"),
            json={
                "destination_id": "da-lat",
                "poi_id": "da-lat:poi:001",
                "rating": 5,
                "body": "Beautiful pine valley!",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        review_id = created.json()["place_review_id"]
        self.assertEqual(created.json()["status"], "pending")

        # Cross-user PATCH rejected 403
        cross_edit = await self.client.patch(
            f"/api/reviews/{review_id}",
            headers=self.headers("user-b"),
            json={"body": "Hijack"},
        )
        self.assertEqual(cross_edit.status_code, 403)

        # Duplicate report constrained in Postgres (409)
        first_rep = await self.client.post(
            f"/api/reviews/{review_id}/reports",
            headers=self.headers("user-b"),
            json={"reason": "spam", "detail": "Suspicious promo"},
        )
        self.assertEqual(first_rep.status_code, 201)
        dup_rep = await self.client.post(
            f"/api/reviews/{review_id}/reports",
            headers=self.headers("user-b"),
            json={"reason": "abuse"},
        )
        self.assertEqual(dup_rep.status_code, 409)

        # Operator moderates to public and resolves report
        approved = await self.client.post(
            f"/api/moderation/reviews/{review_id}",
            headers=self.headers("operator-a"),
            json={"action": "approve", "reason": "Legitimate review"},
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["status"], "public")

        pub = await self.client.get(
            "/api/reviews/public?destination_id=da-lat&poi_id=da-lat:poi:001"
        )
        self.assertEqual(pub.status_code, 200)
        self.assertEqual([item["place_review_id"] for item in pub.json()["items"]], [review_id])

        report_id = first_rep.json()["review_report_id"]
        resolved = await self.client.patch(
            f"/api/moderation/reports/{report_id}",
            headers=self.headers("operator-a"),
            json={"status": "rejected"},
        )
        self.assertEqual(resolved.status_code, 200)
        self.assertIsNotNone(resolved.json()["resolved_at"])

        async with self.test_sessionmaker() as session:
            review_row = await session.get(PlaceReviewModel, UUID(review_id))
            self.assertIsNotNone(review_row)
            assert review_row is not None
            self.assertEqual(review_row.status, "public")

            rep_row = await session.get(ReviewReportModel, UUID(report_id))
            self.assertIsNotNone(rep_row)
            assert rep_row is not None
            self.assertEqual(rep_row.status, "rejected")

            mod_logs = (
                (
                    await session.execute(
                        select(ReviewModerationLogModel).where(
                            ReviewModerationLogModel.place_review_id == UUID(review_id)
                        )
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(mod_logs), 1)
            self.assertEqual(mod_logs[0].action, "approve")

    async def test_proposals_configs_and_audit_logs_persisted_in_postgres(self) -> None:
        await self.seed_role_users()
        assert self.test_sessionmaker is not None

        prop = await self.client.post(
            "/api/operator/proposals",
            headers=self.headers("user-a"),
            json={
                "proposal_type": "poi_hours_update",
                "destination_id": "nha-trang",
                "payload": {"poi_id": "nha-trang:poi:001", "opening_hours": "Mo-Su 06:00-18:00"},
                "rationale": "Updated seasonal hours",
            },
        )
        self.assertEqual(prop.status_code, 201)
        pid = prop.json()["operator_proposal_id"]

        # Secret/policy proposal rejected before DB insert
        k_secret = "api" + "_key"
        bad_prop = await self.client.post(
            "/api/operator/proposals",
            headers=self.headers("operator-a"),
            json={
                "proposal_type": "poi_hours_update",
                "payload": {k_secret: "synthetic-placeholder"},
                "rationale": "Should fail",
            },
        )
        self.assertEqual(bad_prop.status_code, 422)

        reviewed = await self.client.post(
            f"/api/operator/proposals/{pid}/review",
            headers=self.headers("operator-a"),
            json={"action": "approved"},
        )
        self.assertEqual(reviewed.status_code, 200)
        self.assertEqual(reviewed.json()["status"], "approved")

        # Operator denied admin config upsert (403); admin succeeds
        op_cfg = await self.client.put(
            "/api/admin/configs/ui_theme",
            headers=self.headers("operator-a"),
            json={"value_json": {"theme": "dark"}, "description": "Forbidden for operator"},
        )
        self.assertEqual(op_cfg.status_code, 403)

        admin_cfg = await self.client.put(
            "/api/admin/configs/ui_theme",
            headers=self.headers("admin-a"),
            json={"value_json": {"theme": "dark"}, "description": "Default UI theme"},
        )
        self.assertEqual(admin_cfg.status_code, 200)

        audit_res = await self.client.get(
            "/api/admin/audit-logs?limit=10&offset=0",
            headers=self.headers("admin-a"),
        )
        self.assertEqual(audit_res.status_code, 200)
        self.assertEqual(audit_res.json()["total"], 2)

        async with self.test_sessionmaker() as session:
            prop_row = await session.get(OperatorProposalModel, UUID(pid))
            self.assertIsNotNone(prop_row)
            assert prop_row is not None
            self.assertEqual(prop_row.status, "approved")

            cfg_row = await session.get(SystemConfigModel, "ui_theme")
            self.assertIsNotNone(cfg_row)
            assert cfg_row is not None
            self.assertEqual(cfg_row.value_json, {"theme": "dark"})

            audits = (await session.execute(select(AuditAccessLogModel))).scalars().all()
            self.assertEqual(len(audits), 2)


if __name__ == "__main__":
    unittest.main()
