import asyncio
import os
import ssl
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

from src.db import (
    build_connect_args,
    get_db,
    normalize_database_url,
    reset_engine,
)


class NormalizeDatabaseUrlTestCase(unittest.TestCase):
    def test_plain_postgresql_scheme_gains_the_asyncpg_driver(self) -> None:
        self.assertEqual(
            normalize_database_url("postgresql://user:pass@db.example.com:5432/postgres"),
            "postgresql+asyncpg://user:pass@db.example.com:5432/postgres",
        )

    def test_legacy_postgres_scheme_is_rewritten(self) -> None:
        self.assertEqual(
            normalize_database_url("postgres://user:pass@db.example.com:5432/postgres"),
            "postgresql+asyncpg://user:pass@db.example.com:5432/postgres",
        )

    def test_an_explicit_driver_is_left_untouched(self) -> None:
        self.assertEqual(
            normalize_database_url("postgresql+asyncpg://user@host/db"),
            "postgresql+asyncpg://user@host/db",
        )

    def test_query_parameters_are_preserved(self) -> None:
        normalized = normalize_database_url(
            "postgresql://user:pass@pool.supabase.com:6543/postgres?pgbouncer=true"
        )
        self.assertTrue(normalized.startswith("postgresql+asyncpg://"))
        self.assertNotIn("pgbouncer=", normalized)

    def test_libpq_params_are_stripped_after_translation_to_connect_args(self) -> None:
        raw = (
            "postgresql://user:pass@aws-0-ap-southeast-1.pooler.supabase.com:6543/"
            "postgres?sslmode=require&pgbouncer=true&connect_timeout=10"
        )
        normalized = normalize_database_url(raw)
        self.assertNotIn("sslmode=", normalized)
        self.assertNotIn("pgbouncer=", normalized)
        self.assertIn("connect_timeout=10", normalized)
        self.assertTrue(normalized.startswith("postgresql+asyncpg://"))


class BuildConnectArgsTestCase(unittest.TestCase):
    def test_sslmode_require_maps_to_a_context_without_ca_verification(self) -> None:
        args = build_connect_args("postgresql://u:p@h/db?sslmode=require")
        context = args["ssl"]
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertEqual(context.verify_mode, ssl.CERT_NONE)

    def test_sslmode_disable_adds_no_ssl_argument(self) -> None:
        self.assertNotIn("ssl", build_connect_args("postgresql://u:p@h/db?sslmode=disable"))

    def test_pgbouncer_disables_prepared_statement_caching(self) -> None:
        args = build_connect_args("postgresql://u:p@h/db?pgbouncer=true")
        self.assertEqual(args["statement_cache_size"], 0)

    def test_a_plain_url_produces_no_connect_args(self) -> None:
        self.assertEqual(build_connect_args("postgresql://u:p@h/db"), {})


class GetDbTestCase(unittest.TestCase):
    def tearDown(self) -> None:
        os.environ.pop("DATABASE_URL", None)
        reset_engine()

    def test_get_db_rejects_requests_when_the_database_is_not_configured(self) -> None:
        os.environ.pop("DATABASE_URL", None)
        reset_engine()

        async def drive() -> HTTPException:
            generator = get_db()
            try:
                await generator.__anext__()
            except HTTPException as exc:
                return exc
            self.fail("get_db must not yield without a configured DATABASE_URL")
            raise AssertionError  # pragma: no cover

        exc = asyncio.run(drive())
        self.assertEqual(exc.status_code, 503)
        self.assertEqual(exc.detail, "Database service is not configured")

    def test_get_db_yields_a_session_and_closes_it_after_the_request(self) -> None:
        os.environ["DATABASE_URL"] = "postgresql://user:pass@localhost:5432/postgres"
        reset_engine()

        session = MagicMock()
        session.close = AsyncMock()
        session.rollback = AsyncMock()

        async def drive() -> None:
            generator = get_db()
            with patch("src.db.get_sessionmaker") as factory:
                factory.return_value.return_value = session
                yielded = await generator.__anext__()
                self.assertIs(yielded, session)
            await generator.aclose()

        asyncio.run(drive())

        session.close.assert_awaited_once()
        session.rollback.assert_not_awaited()
        reset_engine()


if __name__ == "__main__":
    unittest.main()
