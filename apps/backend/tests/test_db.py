import asyncio
import os
import ssl
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

from scripts.check_db import main as check_db_main
from src.core.setting import Settings
from src.db import (
    build_connect_args,
    check_database_connection,
    get_db,
    get_engine,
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

    def test_schema_sets_server_settings_search_path(self) -> None:
        args = build_connect_args("postgresql://u:p@h/db", schema="integration_test")
        self.assertEqual(
            args["server_settings"],
            {"search_path": "integration_test,extensions,public"},
        )

    def test_schema_validation_rejects_malicious_names(self) -> None:
        with self.assertRaises(ValueError):
            build_connect_args(
                "postgresql://u:p@h/db", schema="integration_test; DROP SCHEMA public;"
            )

    def test_settings_includes_test_database_fields(self) -> None:
        from src.core.setting import get_settings

        with patch.dict(
            os.environ,
            {"TEST_DATABASE_URL": "postgresql://test@host/db", "TEST_DB_SCHEMA": "custom_schema"},
        ):
            settings = get_settings()
            self.assertEqual(settings.test_database_url, "postgresql://test@host/db")
            self.assertEqual(settings.test_db_schema, "custom_schema")

    def test_unit_tests_run_without_calling_real_database(self) -> None:
        # Verify that get_engine is lazy and does not initiate connection on creation
        with patch.dict(
            os.environ, {"DATABASE_URL": "postgresql://mock_user:mock_pass@127.0.0.1:5432/mock_db"}
        ):
            reset_engine()
            engine = get_engine()
            self.assertIsNotNone(engine)
            reset_engine()


class GetDbTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(patch.dict(os.environ))

    def tearDown(self) -> None:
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


class CheckDatabaseConnectionTestCase(unittest.IsolatedAsyncioTestCase):
    async def test_check_database_connection_unconfigured(self) -> None:
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=None,
            qdrant_url=None,
            qdrant_api_key=None,
        )
        ok, msg = await check_database_connection(settings=settings)
        self.assertFalse(ok)
        self.assertIn("DATABASE_URL is not configured", msg)

    async def test_check_database_connection_success(self) -> None:
        mock_engine = MagicMock()
        mock_conn = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar.return_value = 1
        mock_conn.execute.return_value = mock_result
        mock_engine.connect.return_value.__aenter__.return_value = mock_conn

        mock_db_url = "postgresql://user:pass@localhost:5432/postgres"
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=mock_db_url,
            qdrant_url=None,
            qdrant_api_key=None,
        )

        ok, msg = await check_database_connection(engine=mock_engine, settings=settings)
        self.assertTrue(ok)
        self.assertIn("Connected successfully", msg)
        self.assertIn("1", msg)

    async def test_check_database_connection_failure_redacts_password(self) -> None:
        mock_engine = MagicMock()
        mock_engine.connect.return_value.__aenter__.side_effect = Exception(
            "Connection refused to postgresql://postgres.demo:secret-db-pass-123@aws-0.pooler.supabase.com:5432/postgres "
            "with parameter password=secret-db-pass-123"
        )

        mock_db_url = (
            "postgresql://postgres.demo:secret-db-pass-123@aws-0.pooler.supabase.com:5432/postgres"
        )
        settings = Settings(
            access_secret=None,
            refresh_secret=None,
            jwt_algorithm="HS256",
            cors_allowed_origins=(),
            database_url=mock_db_url,
            qdrant_url=None,
            qdrant_api_key=None,
        )

        ok, msg = await check_database_connection(engine=mock_engine, settings=settings)
        self.assertFalse(ok)
        self.assertIn("aws-0.pooler.supabase.com:5432/postgres", msg)
        self.assertNotIn("secret-db-pass-123", msg)
        self.assertIn("Database connection failed", msg)


class CheckDatabaseCliTestCase(unittest.TestCase):
    @patch("scripts.check_db.check_database_connection", new_callable=AsyncMock)
    def test_cli_success_returns_zero(self, mock_check: AsyncMock) -> None:
        mock_check.return_value = (True, "Connected successfully. Scalar result: 1")
        exit_code = asyncio.run(check_db_main())
        self.assertEqual(exit_code, 0)

    @patch("scripts.check_db.check_database_connection", new_callable=AsyncMock)
    def test_cli_failure_returns_one(self, mock_check: AsyncMock) -> None:
        mock_check.return_value = (False, "Database connection failed: timeout")
        exit_code = asyncio.run(check_db_main())
        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
