"""SQLAlchemy 2.0 Async Engine & Tenant Row-Level Security (RLS) Session Manager.

Every tenant-scoped DB query runs inside `tenant_session(org_id)` which executes:
    SET LOCAL app.current_tenant_id = :org_id
so PostgreSQL RLS enforces isolation at the database engine level.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .config import get_settings

_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def get_async_engine() -> Optional[AsyncEngine]:
    """Lazily initialize async PostgreSQL engine when DATABASE_URL is configured."""
    global _engine, _session_factory
    url = get_settings().database_url
    if not url:
        return None
    if _engine is None:
        _engine = create_async_engine(
            url,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,
            pool_recycle=1800,
            echo=False,
        )
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False, class_=AsyncSession)
    return _engine


@asynccontextmanager
async def tenant_session(org_id: str) -> AsyncIterator[AsyncSession]:
    """Yield an AsyncSession bound strictly to one tenant via PostgreSQL RLS."""
    if get_async_engine() is None or _session_factory is None:
        raise RuntimeError("DATABASE_URL is not configured; cannot open PostgreSQL RLS session.")
    async with _session_factory() as session:
        async with session.begin():
            await session.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(org_id)},
            )
            yield session


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
