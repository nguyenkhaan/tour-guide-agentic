import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from src.db import get_sessionmaker
from src.services.retention_service import PurgeSummary, purge_expired_records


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
    finally:
        await session.close()
    print(
        "retention purge done: "
        f"trips={summary.purged_trips} memories={summary.purged_memories} "
        f"approvals={summary.purged_approvals} traces={summary.purged_traces}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
