import ssl
from collections.abc import AsyncIterator

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.engine.url import make_url

from src.configs.setting import get_settings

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


def build_connect_args(raw_url: str) -> dict[str, object]:
    """Translate libpq-specific URL query parameters into asyncpg connect args."""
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
