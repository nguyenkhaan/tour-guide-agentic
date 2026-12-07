import asyncio
import logging
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.db import get_sessionmaker
from src.services.retention_service import PurgeSummary, purge_expired_records

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("retention")


async def run() -> int:
    """Entry point for the retention purge job (D-08 skeleton).

    Scheduling is finalized in the data-ownership phase: on Supabase, pg_cron
    invokes the same SQL function daily (migrations/0002_supabase_rls_cron.sql);
    this script provides the manual / self-hosted fallback.
    """
    session = get_sessionmaker()()
    try:
        summary: PurgeSummary = await purge_expired_records(session)
        await session.commit()
        logger.info(
            "retention purge completed successfully: "
            "trips=%d memories=%d approvals=%d traces=%d sessions=%d",
            summary.purged_trips,
            summary.purged_memories,
            summary.purged_approvals,
            summary.purged_traces,
            summary.purged_sessions,
        )
        return 0
    except Exception as exc:
        await session.rollback()
        logger.error("retention purge failed: %s", exc, exc_info=True)
        return 1
    finally:
        await session.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
