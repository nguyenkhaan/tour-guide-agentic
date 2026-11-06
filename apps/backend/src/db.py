import re
import ssl
from collections.abc import AsyncIterator

from fastapi import HTTPException
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.sql import text

from src.configs.setting import Settings, get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None

# Supabase pooler (transaction mode) refuses named prepared statements.
_PGBouncer_STATEMENT_CACHE_SIZE = 0

_SSL_MODES_WITHOUT_CA_CHECK = {"require"}


def normalize_database_url(raw_url: str) -> str:
    """Rewrite libpq-style URLs for the asyncpg driver and strip query
    parameters it cannot accept.

    Supabase connection strings arrive as ``postgresql://`` or ``postgres://``
    (SQLAlchemy needs ``postgresql+asyncpg://``) and may carry libpq parameters
    such as ``sslmode`` and ``pgbouncer``; those are translated into asyncpg
    ``connect_args`` by :func:`build_connect_args` and must not remain in the
    URL, or ``asyncpg.connect`` rejects them as unknown keyword arguments.
    """
    url = make_url(raw_url)
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+asyncpg")
    query = {
        key: value
        for key, value in url.query.items()
        if key not in ("sslmode", "pgbouncer")
    }
    return url.set(query=query).render_as_string(hide_password=False)


_SCHEMA_NAME_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def build_connect_args(raw_url: str, *, schema: str | None = None) -> dict[str, object]:
    """Translate libpq-specific URL query parameters into asyncpg connect args,
    with optional server_settings for search_path schema isolation.
    """
    url = make_url(raw_url)
    query = dict(url.query)
    connect_args: dict[str, object] = {}

    sslmode = query.pop("sslmode", None)
    if sslmode and sslmode != "disable":
        context = ssl.create_default_context()
        if sslmode in _SSL_MODES_WITHOUT_CA_CHECK:
            # libpq "require" encrypts the channel without verifying the CA.
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        connect_args["ssl"] = context

    if query.pop("pgbouncer", None) in ("true", "1"):
        connect_args["statement_cache_size"] = _PGBouncer_STATEMENT_CACHE_SIZE

    if schema is not None:
        if not _SCHEMA_NAME_PATTERN.match(schema):
            raise ValueError(f"Invalid schema name: {schema!r}")
        connect_args["server_settings"] = {"search_path": f"{schema},extensions,public"}

    return connect_args


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        database_url = get_settings().database_url
        if not database_url:
            raise RuntimeError(
                "DATABASE_URL is not configured. Set it in the backend environment."
            )
        _engine = create_async_engine(
            normalize_database_url(database_url),
            connect_args=build_connect_args(database_url),
            pool_pre_ping=True,
        )
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _sessionmaker


def reset_engine() -> None:
    """Drop the cached engine/session factory; used by tests to reconfigure."""
    global _engine, _sessionmaker
    if _engine is not None:
        _engine.sync_engine.dispose()
    _engine = None
    _sessionmaker = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """Provide one request-scoped ``AsyncSession``; services own the transaction."""
    if not get_settings().database_url:
        raise HTTPException(
            status_code=503,
            detail="Database service is not configured",
        )
    session = get_sessionmaker()()
    try:
        yield session
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


def _redact_db_message(msg: str, secret: str | None = None) -> str:
    # Redact standard URL userinfo (postgresql://user:password@host)
    cleaned = re.sub(r"://([^/@]+)@", "://[REDACTED]@", msg)
    # Redact password / token / secret parameters
    cleaned = re.sub(
        r"(?i)(password|pwd|token|secret|key)=([^& \t\r\n]+)",
        r"\1=[REDACTED]",
        cleaned,
    )
    # Redact known password / secret value directly if provided
    if secret:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


async def check_database_connection(
    engine: AsyncEngine | None = None,
    settings: Settings | None = None,
) -> tuple[bool, str]:
    cfg = settings or get_settings()
    raw_url = cfg.database_url
    if engine is None and not raw_url:
        return False, "Database configuration error: DATABASE_URL is not configured"

    password: str | None = None
    if raw_url:
        try:
            parsed_url = make_url(raw_url)
            password = parsed_url.password
        except Exception:
            pass

    try:
        target_engine = engine or get_engine()
        async with target_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1"))
            scalar = result.scalar()
            return True, f"Connected successfully. Scalar result: {scalar}"
    except Exception as exc:
        safe_msg = _redact_db_message(str(exc), password)
        return False, f"Database connection failed: {safe_msg}"

