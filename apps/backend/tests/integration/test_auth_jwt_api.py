"""JWT auth over HTTP against the isolated Supabase test schema."""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

import httpx
import jwt
from sqlalchemy import text

from src.app import app
from src.core.setting import get_settings
from tests.auth_helpers import SYNTHETIC_ACCESS_MATERIAL, SYNTHETIC_REFRESH_MATERIAL, make_token
from tests.integration.base import IsolatedSupabaseIntegrationTestCase
from tests.integration.test_trip_profile_api import extraction_for, fake_runtime


class AuthJwtApiIntegrationTests(IsolatedSupabaseIntegrationTestCase):
    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        assert self.test_engine is not None
        async with self.test_engine.connect() as conn:
            await self._verify_schema_safety(conn)
            await conn.execute(text("TRUNCATE TABLE integration_test.audit_access_logs"))
            await conn.commit()
        settings = replace(
            get_settings(),
            access_secret=SYNTHETIC_ACCESS_MATERIAL,
            refresh_secret=SYNTHETIC_REFRESH_MATERIAL,
            app_env="production",
        )
        self.patches = [
            patch("src.modules.auth.auth_service.get_settings", return_value=settings),
        ]
        for item in self.patches:
            item.start()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        for item in reversed(self.patches):
            item.stop()
        await super().asyncTearDown()

    @staticmethod
    def headers(access_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {access_token}"}

    async def register(self, email: str) -> dict:
        response = await self.client.post(
            "/api/auth/register",
            json={"email": email, "password": "synthetic-password-123"},
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    async def test_register_login_refresh_logout_are_stateless(self) -> None:
        registered = await self.register("jwt-a@example.test")
        headers = self.headers(registered["access_token"])
        session = await self.client.get("/api/auth/session", headers=headers)
        self.assertEqual(session.status_code, 200, session.text)
        access = jwt.decode(
            registered["access_token"], SYNTHETIC_ACCESS_MATERIAL, algorithms=["HS256"]
        )
        self.assertEqual(session.json()["user_id"], access["sub"])
        self.assertEqual(access["role"], "user")
        self.assertTrue(access["jti"])
        self.assertNotIn("session_id", registered)

        wrong = await self.client.post(
            "/api/auth/login",
            json={"email": "jwt-a@example.test", "password": "wrong-password-123"},
        )
        self.assertEqual(wrong.status_code, 401)
        login = await self.client.post(
            "/api/auth/login",
            json={"email": "jwt-a@example.test", "password": "synthetic-password-123"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        logged_in = login.json()
        refreshed = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": logged_in["refresh_token"]}
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.text)
        rotated = refreshed.json()
        self.assertNotIn("refresh_token", rotated)
        self.assertEqual(
            (
                await self.client.get(
                    "/api/auth/session", headers=self.headers(rotated["access_token"])
                )
            ).status_code,
            200,
        )
        # An access token cannot be used as a refresh token and vice versa.
        self.assertEqual(
            (
                await self.client.post(
                    "/api/auth/refresh", json={"refresh_token": logged_in["access_token"]}
                )
            ).status_code,
            401,
        )
        self.assertEqual(
            (
                await self.client.get(
                    "/api/auth/session", headers=self.headers(logged_in["refresh_token"])
                )
            ).status_code,
            401,
        )
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            stored = (await db.execute(text("SELECT count(*) FROM user_sessions"))).scalar_one()
        self.assertEqual(stored, 0)

        logout = await self.client.post(
            "/api/auth/logout",
            headers=headers,
            json={"refresh_token": registered["refresh_token"]},
        )
        self.assertEqual(logout.status_code, 204, logout.text)

    async def test_rc12_foundation_journey_and_stateless_logout(self) -> None:
        registered = await self.register("foundation@example.test")
        login = await self.client.post(
            "/api/auth/login",
            json={"email": registered["email"], "password": "synthetic-password-123"},
        )
        self.assertEqual(login.status_code, 200)
        credentials = login.json()
        headers = self.headers(credentials["access_token"])

        async def request(method, path, expected=200, **kwargs):
            response = await self.client.request(method, path, headers=headers, **kwargs)
            self.assertEqual(response.status_code, expected, f"{method} {path}")
            return response.json() if expected != 204 else None

        identity = await request("GET", "/api/auth/session")
        profile = await request("PATCH", "/api/profile", json={"display_name": "RC traveler"})
        self.assertEqual(profile["display_name"], "RC traveler")
        self.assertEqual((await request("GET", "/api/profile"))["display_name"], "RC traveler")
        with patch(
            "src.modules.trip_profile.trip_profile_service.create_agent_runtime",
            side_effect=fake_runtime(extraction_for("plan", "da-lat")),
        ):
            trip = await request(
                "POST",
                "/api/trips",
                201,
                json={"destination_id": "da-lat", "request_text": "Synthetic foundation trip"},
            )
        trip_id = trip["trip_id"]
        self.assertEqual((await request("GET", f"/api/trips/{trip_id}"))["trip_id"], trip_id)
        self.assertIn(
            trip_id, [item["trip_id"] for item in (await request("GET", "/api/trips"))["items"]]
        )
        session = await request(
            "POST",
            "/api/agent-sessions",
            201,
            json={"destination_id": "da-lat", "title": "RC foundation"},
        )
        session_id = session["agent_session_id"]
        self.assertIn(
            session_id,
            [
                item["agent_session_id"]
                for item in (await request("GET", "/api/agent-sessions"))["items"]
            ],
        )
        message_path = f"/api/agent-sessions/{session_id}/messages"
        message = await request(
            "POST", message_path, 201, json={"content": "Synthetic public question"}
        )
        self.assertIn(
            message["message_id"],
            [item["message_id"] for item in (await request("GET", message_path))["items"]],
        )
        refreshed = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": credentials["refresh_token"]}
        )
        self.assertEqual(refreshed.status_code, 200)
        headers = self.headers(refreshed.json()["access_token"])
        self.assertEqual(await request("GET", "/api/auth/session"), identity)
        await request(
            "POST", "/api/auth/logout", 204, json={"refresh_token": credentials["refresh_token"]}
        )
        # D-18 clears client credentials; issued JWTs remain valid until expiry/reset.
        self.assertEqual(await request("GET", "/api/auth/session"), identity)
        refreshed_after_logout = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": credentials["refresh_token"]}
        )
        self.assertEqual(refreshed_after_logout.status_code, 200)

    async def test_rc12_password_reset_revokes_refresh_and_consumes_challenge(self) -> None:
        registered = await self.register("reset-rc@example.test")
        # Capture delivery at the mail boundary without sending email or logging its credential.
        with patch("src.modules.auth.auth_router.PasswordResetMailer") as mailer:
            requested = await self.client.post(
                "/api/auth/password-reset/request", json={"email": registered["email"]}
            )
        self.assertEqual(requested.status_code, 204)
        mailer.return_value.send.assert_called_once()
        email, otp = mailer.return_value.send.call_args.args
        verified = await self.client.post(
            "/api/auth/password-reset/verify", json={"email": email, "otp": otp}
        )
        self.assertEqual(verified.status_code, 200)
        body = {
            "email": email,
            "reset_token": verified.json()["reset_token"],
            "password": "synthetic-replacement-password-123",
        }
        confirmed = await self.client.post("/api/auth/password-reset/confirm", json=body)
        self.assertEqual(confirmed.status_code, 204)
        replay = await self.client.post("/api/auth/password-reset/confirm", json=body)
        self.assertEqual(replay.status_code, 401)
        stale = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": registered["refresh_token"]}
        )
        self.assertEqual(stale.status_code, 401)
        self.assertEqual(set(stale.json()), {"path", "timestamp", "detail"})
        old_password = await self.client.post(
            "/api/auth/login", json={"email": email, "password": "synthetic-password-123"}
        )
        self.assertEqual(old_password.status_code, 401)
        fresh = await self.client.post(
            "/api/auth/login", json={"email": email, "password": body["password"]}
        )
        self.assertEqual(fresh.status_code, 200)
        fresh_refresh = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": fresh.json()["refresh_token"]}
        )
        self.assertEqual(fresh_refresh.status_code, 200)

    async def test_role_owner_expiry_and_inactive_refresh(self) -> None:
        user_a = await self.register("jwt-a@example.test")
        user_b = await self.register("jwt-b@example.test")
        a_headers = self.headers(user_a["access_token"])
        b_headers = self.headers(user_b["access_token"])
        a_profile = await self.client.get("/api/profile", headers=a_headers)
        b_profile = await self.client.get("/api/profile", headers=b_headers)
        self.assertEqual(a_profile.status_code, 200, a_profile.text)
        self.assertEqual(b_profile.status_code, 200, b_profile.text)
        changed = await self.client.patch(
            "/api/profile", headers=a_headers, json={"display_name": "User A"}
        )
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["display_name"], "User A")
        unchanged = await self.client.get("/api/profile", headers=b_headers)
        self.assertIsNone(unchanged.json()["display_name"])
        self.assertEqual(
            (await self.client.get("/api/admin/configs", headers=a_headers)).status_code, 403
        )

        a_id = jwt.decode(user_a["access_token"], SYNTHETIC_ACCESS_MATERIAL, algorithms=["HS256"])[
            "sub"
        ]
        legacy = jwt.encode({"sub": a_id}, SYNTHETIC_ACCESS_MATERIAL, algorithm="HS256")
        expired = make_token(a_id, lifetime=-timedelta(seconds=1))
        for token in (legacy, expired, "malformed.jwt"):
            response = await self.client.get("/api/profile", headers=self.headers(token))
            self.assertEqual(response.status_code, 401)
            self.assertEqual(set(response.json()), {"path", "timestamp", "detail"})

        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            await db.execute(
                text("UPDATE users SET status = 'disabled' WHERE user_id = :uid"),
                {"uid": a_id},
            )
            await db.commit()
        disabled_refresh = await self.client.post(
            "/api/auth/refresh", json={"refresh_token": user_a["refresh_token"]}
        )
        self.assertEqual(disabled_refresh.status_code, 401)
        self.assertEqual(
            (await self.client.get("/api/profile", headers=b_headers)).status_code, 200
        )

    async def test_login_rate_limit_is_persisted_without_raw_email(self) -> None:
        await self.register("jwt-rate@example.test")
        payload = {"email": "jwt-rate@example.test", "password": "wrong-password-123"}
        for _ in range(5):
            response = await self.client.post("/api/auth/login", json=payload)
            self.assertEqual(response.status_code, 401, response.text)
        locked = await self.client.post(
            "/api/auth/login",
            json={"email": payload["email"], "password": "synthetic-password-123"},
        )
        self.assertEqual(locked.status_code, 429, locked.text)
        for _ in range(4):
            repeated = await self.client.post("/api/auth/login", json=payload)
            self.assertEqual(repeated.status_code, 429, repeated.text)
        assert self.test_sessionmaker is not None
        async with self.test_sessionmaker() as db:
            resources = (
                (
                    await db.execute(
                        text("SELECT resource_id FROM audit_access_logs WHERE action = 'login'")
                    )
                )
                .scalars()
                .all()
            )
        self.assertEqual(len(resources), 10)
        self.assertTrue(all("@" not in resource for resource in resources))
        async with self.test_sessionmaker() as db:
            await db.execute(
                text(
                    "UPDATE audit_access_logs SET created_at = now() - interval '16 minutes' "
                    "WHERE action = 'login' AND metadata->>'reason' IS DISTINCT FROM 'rate_limited'"
                )
            )
            await db.commit()
        unlocked = await self.client.post(
            "/api/auth/login",
            json={"email": payload["email"], "password": "synthetic-password-123"},
        )
        self.assertEqual(unlocked.status_code, 200, unlocked.text)
