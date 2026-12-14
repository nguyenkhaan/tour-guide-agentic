# Version 1.0: không đổi password sau mỗi lần chạy
import argparse
import asyncio
import logging
import re
import secrets
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from src.core.setting import get_settings
from src.db import build_connect_args, get_engine, normalize_database_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("setup_test_db")

TEST_SCHEMA = "integration_test"

# Migrations replayed into the isolated test schema, in order. 0002 (pg_cron +
# obsolete auth.uid() policies), 0003 (this isolation setup) and 0004 (empty)
# are intentionally excluded.
TEST_SCHEMA_MIGRATIONS: tuple[str, ...] = (
    "0001_init",
    "0005_application_schema",
    "0006_auth_conversation_hardening",
    "0007_trip_state_checkpoint",
    "0008_poi_images",
    "0009_trip_scoped_agent_sessions",
    "0010_agent_session_kind",
    "0011_password_reset",
    "0013_assistant_chat_session_kind",
)

P1_TABLES: tuple[str, ...] = ("trace_events", "approval_records", "memory_items", "trip_states")
TRIP_CHILD_TABLES: tuple[str, ...] = ("trip_alerts", "trip_summaries")

# Migrations that add owner checks over existing rows: 0006 (owner FKs to users)
# and 0007 (child rows must match their trip's owner/destination). Leftover
# test rows could make them abort, so these tables are cleared first.
OWNER_CHECK_MIGRATIONS: frozenset[str] = frozenset(
    {"0006_auth_conversation_hardening", "0007_trip_state_checkpoint"}
)
OWNER_CHECK_TABLES: tuple[str, ...] = (*TRIP_CHILD_TABLES, *P1_TABLES)

# Tables truncated between integration tests (users cascades to its owners).
TEST_SCHEMA_TABLES: tuple[str, ...] = (
    "users",
    "user_sessions",
    "user_profiles",
    "agent_sessions",
    "messages",
    "media_files",
    *OWNER_CHECK_TABLES,
)

PUBLIC_SCHEMA_HARDENING: tuple[str, ...] = (
    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_test_role;",
    "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM app_test_role;",
    "REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM app_test_role;",
    "REVOKE CREATE ON SCHEMA public FROM app_test_role;",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM app_test_role;",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM app_test_role;",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM app_test_role;",
)

# The isolated role exercises FastAPI writes without the production role's RLS bypass.
TEST_SCHEMA_POLICIES: tuple[str, ...] = (
    "DROP POLICY IF EXISTS test_backend_access ON integration_test.password_reset_challenges;",
    "CREATE POLICY test_backend_access ON integration_test.password_reset_challenges "
    "FOR ALL TO app_test_role USING (true) WITH CHECK (true);",
)


def pending_test_schema_migrations(applied: set[str]) -> list[str]:
    """Return the test-schema migrations not yet recorded, in apply order."""
    return [version for version in TEST_SCHEMA_MIGRATIONS if version not in applied]


def derive_test_database_url(raw_url: str, password: str) -> str:
    """Derive TEST_DATABASE_URL from an existing DATABASE_URL by replacing the
    user with app_test_role (preserving Supabase pooler project reference if present)
    and setting the test role password.
    """
    url = make_url(raw_url)
    user = url.username or "postgres"
    if "." in user:
        # Supabase pooler format: <role>.<project_ref>
        _, project_ref = user.split(".", 1)
        test_user = f"app_test_role.{project_ref}"
    else:
        test_user = "app_test_role"

    return url.set(username=test_user, password=password).render_as_string(hide_password=False)


def resolve_test_credentials(
    raw_url: str, existing_test_url: str | None, *, rotate_password: bool
) -> tuple[str, str | None]:
    """Return ``(TEST_DATABASE_URL, new_password)``; ``new_password`` is None when
    the shared app_test_role password must stay unchanged.

    The password is rotated only when TEST_DATABASE_URL is missing or the caller
    passes ``--rotate-password``. An existing URL is never written back as the
    role password: a stale copy would overwrite the team's current password.
    """
    if rotate_password or not existing_test_url:
        password = secrets.token_hex(24)
        return derive_test_database_url(raw_url, password), password

    expected = make_url(derive_test_database_url(raw_url, "unused"))
    existing = make_url(existing_test_url)
    if not existing.password or (
        existing.username,
        existing.host,
        existing.port,
        existing.database,
    ) != (expected.username, expected.host, expected.port, expected.database):
        raise ValueError(
            "TEST_DATABASE_URL does not target app_test_role on the DATABASE_URL server. "
            "Set the team's shared TEST_DATABASE_URL, or rerun with --rotate-password."
        )
    return existing_test_url, None


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL into individual statements, respecting dollar-quoted blocks ($$ ... $$)
    and stripping line comments.
    """
    statements: list[str] = []
    lines: list[str] = []
    for line in sql.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--"):
            continue
        lines.append(line)
    text_content = "\n".join(lines)

    current_token: list[str] = []
    in_dollar_quote = False
    dollar_tag = ""
    pos = 0
    length = len(text_content)

    while pos < length:
        if not in_dollar_quote:
            if text_content[pos] == "$":
                match = re.match(r"\$[a-zA-Z0-9_]*\$", text_content[pos:])
                if match:
                    dollar_tag = match.group(0)
                    in_dollar_quote = True
                    current_token.append(dollar_tag)
                    pos += len(dollar_tag)
                    continue
            if text_content[pos] == ";":
                stmt = "".join(current_token).strip()
                if stmt:
                    statements.append(stmt)
                current_token = []
                pos += 1
                continue
            current_token.append(text_content[pos])
            pos += 1
        else:
            if text_content[pos:].startswith(dollar_tag):
                in_dollar_quote = False
                current_token.append(dollar_tag)
                pos += len(dollar_tag)
                continue
            current_token.append(text_content[pos])
            pos += 1

    last = "".join(current_token).strip()
    if last:
        statements.append(last)
    return statements


def _read_sql_file(relative_path: str) -> str:
    base_dir = Path(__file__).resolve().parent.parent
    path = base_dir / relative_path
    if not path.is_file():
        raise FileNotFoundError(f"SQL file not found at {path}")
    return path.read_text(encoding="utf-8")


def _update_env_file(test_db_url: str, schema_name: str = "integration_test") -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.is_file():
        logger.warning(".env file not found at %s; skipping .env update", env_path)
        return

    content = env_path.read_text(encoding="utf-8")

    # Update or append TEST_DATABASE_URL
    if re.search(r"^TEST_DATABASE_URL=.*$", content, flags=re.MULTILINE):
        content = re.sub(
            r"^TEST_DATABASE_URL=.*$",
            f"TEST_DATABASE_URL={test_db_url}",
            content,
            flags=re.MULTILINE,
        )
    else:
        content = content.rstrip() + f"\nTEST_DATABASE_URL={test_db_url}\n"

    # Update or append TEST_DB_SCHEMA
    if re.search(r"^TEST_DB_SCHEMA=.*$", content, flags=re.MULTILINE):
        content = re.sub(
            r"^TEST_DB_SCHEMA=.*$",
            f"TEST_DB_SCHEMA={schema_name}",
            content,
            flags=re.MULTILINE,
        )
    else:
        content = content.rstrip() + f"\nTEST_DB_SCHEMA={schema_name}\n"

    env_path.write_text(content, encoding="utf-8")
    logger.info("Updated TEST_DATABASE_URL and TEST_DB_SCHEMA in %s", env_path)


async def setup_test_db(*, rotate_password: bool = False) -> int:
    settings = get_settings()
    raw_url = settings.database_url
    if not raw_url:
        logger.error("DATABASE_URL is not configured in backend environment.")
        return 1

    try:
        test_db_url, test_password = resolve_test_credentials(
            raw_url, settings.test_database_url, rotate_password=rotate_password
        )
    except ValueError as exc:
        logger.error("%s", exc)
        return 1
    if test_password is None:
        logger.info("Keeping the current app_test_role password (no --rotate-password).")
    else:
        logger.warning(
            "Rotating the shared app_test_role password: every other TEST_DATABASE_URL "
            "stops working until it is replaced with the new value."
        )

    admin_engine = get_engine()

    logger.info("Connecting to Supabase using admin credentials to configure test isolation...")
    try:
        async with admin_engine.connect() as conn:
            # 1. Execute 0003_supabase_test_isolation.sql
            migration_0003_sql = _read_sql_file("migrations/0003_supabase_test_isolation.sql")
            for stmt in split_sql_statements(migration_0003_sql):
                await conn.execute(text(stmt))

            # 2. Set the app_test_role password only when rotating
            if test_password is not None:
                await conn.execute(
                    text(f"ALTER ROLE app_test_role WITH LOGIN PASSWORD '{test_password}';")
                )

            # 3. Apply the approved schema into integration_test (search_path puts
            #    the test schema first, so unqualified DDL lands there). Applied
            #    versions are recorded in integration_test.schema_migrations so a
            #    re-run only applies what is missing.
            await conn.execute(text("SET search_path TO integration_test, extensions, public;"))
            await conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS integration_test.schema_migrations ("
                    "version VARCHAR(255) PRIMARY KEY, "
                    "applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP);"
                )
            )
            result = await conn.execute(
                text("SELECT version FROM integration_test.schema_migrations;")
            )
            applied = {row[0] for row in result.fetchall()}
            for version in pending_test_schema_migrations(applied):
                if version in OWNER_CHECK_MIGRATIONS:
                    qualified = ", ".join(f"{TEST_SCHEMA}.{table}" for table in OWNER_CHECK_TABLES)
                    await conn.execute(text(f"TRUNCATE TABLE {qualified} CASCADE;"))
                logger.info("Applying %s to schema %s", version, TEST_SCHEMA)
                for stmt in split_sql_statements(_read_sql_file(f"migrations/{version}.sql")):
                    await conn.execute(text(stmt))
                await conn.execute(
                    text("INSERT INTO integration_test.schema_migrations (version) VALUES (:ver);"),
                    {"ver": version},
                )

            # 3b. Keep public unwritable for the test role, including objects
            #     created later in public.
            for stmt in PUBLIC_SCHEMA_HARDENING:
                await conn.execute(text(stmt))

            for stmt in TEST_SCHEMA_POLICIES:
                await conn.execute(text(stmt))

            # 4. Grant privileges on integration_test to app_test_role
            await conn.execute(text("GRANT ALL ON SCHEMA integration_test TO app_test_role;"))
            await conn.execute(
                text(
                    "GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA integration_test TO app_test_role;"
                )
            )
            await conn.execute(
                text(
                    "GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA integration_test TO app_test_role;"
                )
            )
            await conn.execute(
                text(
                    "GRANT ALL PRIVILEGES ON ALL ROUTINES IN SCHEMA integration_test TO app_test_role;"
                )
            )
            await conn.execute(
                text(
                    "ALTER DEFAULT PRIVILEGES IN SCHEMA integration_test GRANT ALL PRIVILEGES ON TABLES TO app_test_role;"
                )
            )
            await conn.commit()
            logger.info(
                "Schema integration_test and role app_test_role successfully created and migrated."
            )

        # 5. Update local .env only when a new password was issued
        if test_password is not None:
            _update_env_file(test_db_url, "integration_test")

        # 6. Verify connection as app_test_role
        logger.info("Verifying connectivity as app_test_role on Supabase...")
        test_engine = create_async_engine(
            normalize_database_url(test_db_url),
            connect_args=build_connect_args(test_db_url),
            pool_pre_ping=True,
        )
        try:
            async with test_engine.connect() as conn:
                res = await conn.execute(text("SELECT current_user, current_schema();"))
                row = res.fetchone()
                if not row:
                    logger.error("Failed to query current user and schema.")
                    return 1
                current_user, current_schema = row[0], row[1]
                logger.info("Connected verified: user=%s, schema=%s", current_user, current_schema)
                if current_user != "app_test_role" or current_schema != "integration_test":
                    logger.error(
                        "Safety validation failed: expected (app_test_role, integration_test), got (%s, %s)",
                        current_user,
                        current_schema,
                    )
                    return 1
        finally:
            await test_engine.dispose()

        logger.info("Supabase test database isolation setup completed successfully!")
        return 0

    except Exception as exc:
        logger.exception("Failed to setup test database: %s", exc)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create or upgrade the isolated integration_test schema and app_test_role."
    )
    parser.add_argument(
        "--rotate-password",
        action="store_true",
        help=(
            "Issue a new shared app_test_role password and write it to .env. "
            "Every other TEST_DATABASE_URL stops working until it is replaced."
        ),
    )
    args = parser.parse_args()
    return asyncio.run(setup_test_db(rotate_password=args.rotate_password))


if __name__ == "__main__":
    sys.exit(main())
