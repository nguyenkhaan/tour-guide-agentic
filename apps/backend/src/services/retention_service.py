from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PurgeSummary:
    purged_trips: int
    purged_memories: int
    purged_approvals: int
    purged_traces: int
    purged_sessions: int


async def purge_expired_records(
    session: AsyncSession, *, now: datetime | None = None
) -> PurgeSummary:
    """Retention job (D-08).

    Calls the ``purge_expired_records`` SQL function (current version from
    ``migrations/0006_auth_conversation_hardening.sql``), which also deletes
    ``user_sessions`` past ``expires_at``. Tables without an approved retention
    decision (messages, agent_sessions, media_files, ...) are never purged. ``now`` is injectable so integration tests can
    pin a fixed clock instead of waiting for TTLs to elapse.

    TODO(data-ownership phase):
    - Wire a scheduler entry point (pg_cron on Supabase already schedules it
      via migrations/0002_supabase_rls_cron.sql; decide the fallback for
      self-hosted deployments).
    - Add redaction audit before delete when trace payloads gain new PII fields.
    - Emit an observability event/log per purge run with the PurgeSummary.
    """
    result = await session.execute(
        text("SELECT * FROM purge_expired_records(:p_now)"),
        {"p_now": now or datetime.now(UTC)},
    )
    row = result.mappings().one()
    return PurgeSummary(
        purged_trips=row["purged_trips"],
        purged_memories=row["purged_memories"],
        purged_approvals=row["purged_approvals"],
        purged_traces=row["purged_traces"],
        purged_sessions=row["purged_sessions"],
    )
