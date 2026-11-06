import asyncio
import logging
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.db import check_database_connection

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("db_check")


async def main() -> int:
    """CLI script to verify Supabase / Postgres database connection without exposing secrets."""
    ok, message = await check_database_connection()
    if ok:
        logger.info("Database health check PASSED: %s", message)
        return 0
    else:
        logger.error("Database health check FAILED: %s", message)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
