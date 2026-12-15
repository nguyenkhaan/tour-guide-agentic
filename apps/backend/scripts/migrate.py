import argparse
import asyncio
import logging
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.core.migrations import MigrationRunner
from src.core.setting import get_settings
from src.db import get_engine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("migrate")


async def run_async_command(args: argparse.Namespace) -> int:
    settings = get_settings()
    if not settings.database_url:
        logger.error("DATABASE_URL is not configured in backend environment.")
        return 1

    engine = get_engine()
    migrations_dir = BACKEND_ROOT / "migrations"
    # No --schema means the database connection's default schema (public).
    # TEST_DB_SCHEMA is only for isolated tests and must not redirect migrations.
    schema = getattr(args, "schema", None)

    runner = MigrationRunner(
        engine=engine,
        migrations_dir=migrations_dir,
        schema=schema,
    )

    try:
        if args.command == "status":
            statuses = await runner.status()
            logger.info("Found %d migrations:", len(statuses))
            for s in statuses:
                applied_str = (
                    f"APPLIED ({s.applied_at.isoformat()})"
                    if s.applied and s.applied_at
                    else ("APPLIED" if s.applied else "PENDING")
                )
                logger.info("  [%s] %s", applied_str, s.version)
            return 0

        elif args.command == "upgrade":
            target = getattr(args, "target", None)
            applied = await runner.upgrade(target_version=target)
            if applied:
                logger.info(
                    "Successfully applied %d migration(s): %s", len(applied), ", ".join(applied)
                )
            else:
                logger.info("Database is already up to date.")
            return 0

        elif args.command == "downgrade":
            steps = getattr(args, "steps", 1) or 1
            target = getattr(args, "target", None)
            rolled_back = await runner.downgrade(steps=steps, target_version=target)
            if rolled_back:
                logger.info(
                    "Successfully rolled back %d migration(s): %s",
                    len(rolled_back),
                    ", ".join(rolled_back),
                )
            else:
                logger.info("No migrations were rolled back.")
            return 0

        else:
            logger.error("Unknown command: %s", args.command)
            return 1

    except Exception as exc:
        logger.exception("Migration command failed: %s", exc)
        return 1


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tour Guide Agent database migration runner.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # status
    status_parser = subparsers.add_parser("status", help="Show migration status")
    status_parser.add_argument("--schema", help="Target database schema name", default=None)

    # upgrade
    upgrade_parser = subparsers.add_parser("upgrade", help="Apply pending migrations")
    upgrade_parser.add_argument(
        "--target", help="Target migration version to upgrade to", default=None
    )
    upgrade_parser.add_argument("--schema", help="Target database schema name", default=None)

    # downgrade
    downgrade_parser = subparsers.add_parser("downgrade", help="Rollback applied migrations")
    downgrade_parser.add_argument(
        "--steps", type=int, help="Number of migrations to rollback", default=1
    )
    downgrade_parser.add_argument(
        "--target", help="Target migration version to rollback to", default=None
    )
    downgrade_parser.add_argument("--schema", help="Target database schema name", default=None)

    args = parser.parse_args(argv)
    return asyncio.run(run_async_command(args))


if __name__ == "__main__":
    sys.exit(main_cli())
