import asyncio
import logging
import os
from pathlib import Path
import re
import secrets
import sys

from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from src.configs.setting import get_settings
from src.db import build_connect_args, get_engine, normalize_database_url

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("setup_test_db")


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


async def setup_test_db() -> int:
    settings = get_settings()
    raw_url = settings.database_url
    if not raw_url:
        logger.error("DATABASE_URL is not configured in backend environment.")
        return 1

    admin_engine = get_engine()
    test_password = secrets.token_urlsafe(24)
    test_db_url = derive_test_database_url(raw_url, test_password)

    logger.info("Connecting to Supabase using admin credentials to configure test isolation...")
    try:
        async with admin_engine.connect() as conn:
            # 1. Execute 0003_supabase_test_isolation.sql
            migration_0003_sql = _read_sql_file("migrations/0003_supabase_test_isolation.sql")
            # Remove line comments and split on semicolons
            clean_migration_0003 = "\n".join(
                line for line in migration_0003_sql.splitlines()
                if not line.strip().startswith("--")
            )
            for stmt in clean_migration_0003.split(";"):
                stmt = stmt.strip()
                if stmt:
                    await conn.execute(text(stmt))

            # 2. Set password for app_test_role
            await conn.execute(
                text(f"ALTER ROLE app_test_role WITH LOGIN PASSWORD '{test_password}';")
            )

            # 3. Apply schema tables into integration_test by setting search_path during DDL
            migration_0001_sql = _read_sql_file("migrations/0001_init.sql")
            clean_migration_0001 = "\n".join(
                line for line in migration_0001_sql.splitlines()
                if not line.strip().startswith("--")
            )
            await conn.execute(text("SET search_path TO integration_test, extensions, public;"))
            for stmt in clean_migration_0001.split(";"):
                stmt = stmt.strip()
                if stmt:
                    await conn.execute(text(stmt))

            # 4. Grant privileges on integration_test to app_test_role
            await conn.execute(text("GRANT ALL ON SCHEMA integration_test TO app_test_role;"))
            await conn.execute(
                text("GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA integration_test TO app_test_role;")
            )
            await conn.execute(
                text("GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA integration_test TO app_test_role;")
            )
            await conn.execute(
                text("GRANT ALL PRIVILEGES ON ALL ROUTINES IN SCHEMA integration_test TO app_test_role;")
            )
            await conn.execute(
                text("ALTER DEFAULT PRIVILEGES IN SCHEMA integration_test GRANT ALL PRIVILEGES ON TABLES TO app_test_role;")
            )
            await conn.commit()
            logger.info("Schema integration_test and role app_test_role successfully created and migrated.")

        # 5. Update local .env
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
    return asyncio.run(setup_test_db())


if __name__ == "__main__":
    sys.exit(main())
