"""Database configuration, engine lifecycle, and sync/async session management.

Defaults to SQLite (``sqlite+aiosqlite:///./data/aegis.db``) so Aegis runs
persistently with zero external setup, and switches seamlessly to PostgreSQL
when ``DB_DRIVER=postgresql+asyncpg`` or ``DB_URL`` is configured.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from src.core.config import get_settings
from src.core.db_models import Base
from src.core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


def _ensure_sqlite_dir(url: str) -> None:
    """Create parent directory for file-backed SQLite URLs."""
    if not url.startswith("sqlite") or ":memory:" in url:
        return
    # Strip sqlite+aiosqlite:/// or sqlite:///
    raw_path = url.split("///", 1)[-1]
    if raw_path and raw_path != ":memory:":
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def _async_engine_kwargs(url: str) -> dict[str, Any]:
    current = get_settings()
    if url.startswith("sqlite"):
        return {
            "echo": current.database.echo,
            "poolclass": NullPool,
            "connect_args": {"check_same_thread": False},
        }
    kwargs: dict[str, Any] = {
        "echo": current.database.echo,
        "pool_pre_ping": True,
    }
    if current.environment == "test":
        kwargs["poolclass"] = NullPool
    else:
        kwargs.update(
            {
                "pool_size": current.database.pool_size,
                "max_overflow": current.database.max_overflow,
                "pool_timeout": current.database.pool_timeout,
                "pool_recycle": current.database.pool_recycle,
            }
        )
    return kwargs


def _sync_engine_kwargs(url: str) -> dict[str, Any]:
    current = get_settings()
    if url.startswith("sqlite"):
        return {
            "echo": current.database.echo,
            "poolclass": NullPool,
            "connect_args": {"check_same_thread": False},
        }
    return {"echo": current.database.echo, "pool_pre_ping": True}


_ensure_sqlite_dir(settings.database.url)

engine: AsyncEngine = create_async_engine(
    settings.database.url,
    **_async_engine_kwargs(settings.database.url),
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

sync_engine: Engine = create_engine(
    settings.database.sync_url,
    **_sync_engine_kwargs(settings.database.sync_url),
)

sync_session_maker = sessionmaker(
    bind=sync_engine,
    class_=Session,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

_initialized = False


def init_sync_db() -> None:
    """Create all tables synchronously (idempotent)."""
    global _initialized
    _ensure_sqlite_dir(str(sync_engine.url))
    Base.metadata.create_all(bind=sync_engine)
    _initialized = True


async def init_db() -> None:
    """Create all tables asynchronously (idempotent)."""
    global _initialized
    _ensure_sqlite_dir(settings.database.url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    _initialized = True
    logger.info("Database initialized", url=settings.database.sync_url)


def check_sync_db_ready() -> bool:
    """Return True if database accepts a lightweight ping query."""
    try:
        init_sync_db()
        with sync_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database readiness check failed", error=str(exc))
        return False


def reconfigure_database(sync_url: str, async_url: str | None = None) -> None:
    """Swap engines (primarily for isolated test suites using tmp_path)."""
    global engine, async_session_maker, sync_engine, sync_session_maker, _initialized
    resolved_async = async_url or sync_url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    _ensure_sqlite_dir(sync_url)
    sync_engine.dispose()
    sync_engine = create_engine(sync_url, **_sync_engine_kwargs(sync_url))
    sync_session_maker = sessionmaker(
        bind=sync_engine,
        class_=Session,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    engine = create_async_engine(resolved_async, **_async_engine_kwargs(resolved_async))
    async_session_maker = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
        autocommit=False,
    )
    _initialized = False
    init_sync_db()


@contextmanager
def get_sync_db():
    """Yield a transactional synchronous SQLAlchemy session."""
    if not _initialized:
        init_sync_db()
    session = sync_session_maker()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for getting an async database session."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for getting an async database session outside FastAPI."""
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
