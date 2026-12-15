"""Database engine and async session factory supporting MySQL (aiomysql) and PostgreSQL (asyncpg)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Any, Dict

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings, normalize_async_database_url


def build_async_engine(database_url: str | None = None, *, echo: bool | None = None) -> AsyncEngine:
    """Create a SQLAlchemy 2.0 AsyncEngine configured for the target async DB driver."""
    settings = get_settings()
    resolved_url = normalize_async_database_url(database_url or settings.DATABASE_URL)
    resolved_echo = settings.DB_ECHO if echo is None else echo

    engine_kwargs: Dict[str, Any] = {
        "echo": resolved_echo,
        "future": True,
    }

    if resolved_url.startswith("sqlite+aiosqlite"):
        if ":memory:" in resolved_url:
            engine_kwargs["poolclass"] = StaticPool
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        # Pool recycling prevents stale connections on MySQL 8.0 wait_timeout and PG firewalls
        engine_kwargs["pool_pre_ping"] = True
        engine_kwargs["pool_recycle"] = 1800
        engine_kwargs["pool_size"] = settings.DB_POOL_SIZE
        engine_kwargs["max_overflow"] = settings.DB_MAX_OVERFLOW

    return create_async_engine(resolved_url, **engine_kwargs)


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily initialize and return the global AsyncEngine."""
    global _engine
    if _engine is None:
        _engine = build_async_engine()
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the global async_sessionmaker bound to the active engine."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def reset_db_state(engine: AsyncEngine | None = None) -> None:
    """Override or reset global engine/sessionmaker (useful for test isolation)."""
    global _engine, _session_factory
    _engine = engine
    if engine is not None:
        _session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    else:
        _session_factory = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session
