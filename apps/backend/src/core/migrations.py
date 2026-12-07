import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger("migrations")


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL text into individual executable statements,
    respecting dollar-quoted blocks ($$ ... $$) and stripping line comments.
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


@dataclass(frozen=True)
class Migration:
    version: str
    up_file: Path
    down_file: Path | None = None


@dataclass(frozen=True)
class MigrationStatus:
    version: str
    applied: bool
    applied_at: datetime | None = None


def discover_migrations(directory: Path) -> list[Migration]:
    """Discover all forward migrations in directory and associate optional
    rollback files (<stem>.down.sql).
    """
    if not directory.is_dir():
        return []

    up_files: list[Path] = []
    for path in directory.iterdir():
        if path.is_file() and path.suffix == ".sql":
            if not path.name.endswith(".down.sql"):
                up_files.append(path)

    up_files.sort(key=lambda p: p.name)

    migrations: list[Migration] = []
    for up_path in up_files:
        stem = up_path.stem
        candidate_down = directory / f"{stem}.down.sql"
        down_path: Path | None = candidate_down if candidate_down.is_file() else None

        migrations.append(
            Migration(
                version=stem,
                up_file=up_path,
                down_file=down_path,
            )
        )
    return migrations


class MigrationRunner:
    """Async migration runner tracking applied migrations in `schema_migrations`."""

    def __init__(
        self,
        engine: AsyncEngine,
        migrations_dir: Path,
        schema: str | None = None,
    ) -> None:
        self.engine = engine
        self.migrations_dir = migrations_dir
        self.schema = schema

    async def _set_search_path_if_needed(self, conn: AsyncConnection) -> None:
        if self.schema and self.engine.dialect.name == "postgresql":
            await conn.execute(text(f'SET search_path TO "{self.schema}", public;'))

    async def _ensure_migrations_table(self, conn: AsyncConnection) -> None:
        await self._set_search_path_if_needed(conn)
        create_table_sql = """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(255) PRIMARY KEY,
            applied_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
        await conn.execute(text(create_table_sql))

    async def get_applied_versions(self, conn: AsyncConnection) -> dict[str, datetime]:
        await self._ensure_migrations_table(conn)
        result = await conn.execute(
            text("SELECT version, applied_at FROM schema_migrations ORDER BY applied_at ASC;")
        )
        applied: dict[str, datetime] = {}
        for row in result.fetchall():
            applied[row[0]] = row[1]
        return applied

    async def status(self) -> list[MigrationStatus]:
        migrations = discover_migrations(self.migrations_dir)
        async with self.engine.connect() as conn:
            applied = await self.get_applied_versions(conn)

        statuses: list[MigrationStatus] = []
        for m in migrations:
            is_applied = m.version in applied
            statuses.append(
                MigrationStatus(
                    version=m.version,
                    applied=is_applied,
                    applied_at=applied.get(m.version),
                )
            )
        return statuses

    async def upgrade(self, target_version: str | None = None) -> list[str]:
        migrations = discover_migrations(self.migrations_dir)
        applied_versions: list[str] = []

        async with self.engine.begin() as conn:
            await self._ensure_migrations_table(conn)
            applied = await self.get_applied_versions(conn)

            for m in migrations:
                if target_version and m.version > target_version:
                    break
                if m.version in applied:
                    continue

                logger.info("Applying migration: %s", m.version)
                sql_content = m.up_file.read_text(encoding="utf-8")
                statements = split_sql_statements(sql_content)

                for stmt in statements:
                    await conn.execute(text(stmt))

                now = datetime.now(UTC)
                await conn.execute(
                    text("INSERT INTO schema_migrations (version, applied_at) VALUES (:ver, :at);"),
                    {"ver": m.version, "at": now},
                )
                applied_versions.append(m.version)

                if target_version and m.version == target_version:
                    break

        return applied_versions

    async def downgrade(
        self,
        steps: int = 1,
        target_version: str | None = None,
    ) -> list[str]:
        migrations = discover_migrations(self.migrations_dir)

        rolled_back: list[str] = []

        async with self.engine.begin() as conn:
            await self._ensure_migrations_table(conn)
            applied = await self.get_applied_versions(conn)

            # Collect applied migrations in descending order of definition
            applied_in_order = [m for m in reversed(migrations) if m.version in applied]

            to_rollback: list[Migration] = []
            if target_version is not None:
                for m in applied_in_order:
                    if m.version == target_version:
                        break
                    to_rollback.append(m)
            else:
                to_rollback = applied_in_order[:steps]

            for m in to_rollback:
                if m.down_file is None or not m.down_file.is_file():
                    raise FileNotFoundError(
                        f"Downgrade script not found for migration '{m.version}'"
                    )

                logger.info("Reverting migration: %s", m.version)
                sql_content = m.down_file.read_text(encoding="utf-8")
                statements = split_sql_statements(sql_content)

                for stmt in statements:
                    await conn.execute(text(stmt))

                await conn.execute(
                    text("DELETE FROM schema_migrations WHERE version = :ver;"),
                    {"ver": m.version},
                )
                rolled_back.append(m.version)

        return rolled_back
