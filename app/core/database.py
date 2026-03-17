"""
Database configuration.

Dual engine setup:
  - Async engine (asyncpg) for FastAPI request handlers
  - Sync engine (psycopg2) for Celery workers

Both share the same PostgreSQL database.
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


def _is_sqlite(url: str) -> bool:
    """Check if a database URL is for SQLite."""
    return "sqlite" in url.lower()


def _get_async_engine():
    """Create async engine for FastAPI."""
    settings = get_settings()
    kwargs = {
        "echo": not settings.is_production,
    }
    # SQLite doesn't support pool_size/max_overflow (uses NullPool)
    if not _is_sqlite(settings.database_url):
        kwargs.update(
            pool_size=20,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
    return create_async_engine(settings.database_url, **kwargs)


def _get_sync_engine():
    """Create sync engine for Celery workers."""
    settings = get_settings()
    kwargs = {
        "echo": False,
    }
    if not _is_sqlite(settings.database_url_sync):
        kwargs.update(
            pool_size=10,
            max_overflow=5,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
    return create_engine(settings.database_url_sync, **kwargs)


# --- Engine singletons (lazy) ---
_async_engine = None
_sync_engine = None


def get_async_engine():
    global _async_engine
    if _async_engine is None:
        _async_engine = _get_async_engine()
    return _async_engine


def get_sync_engine():
    global _sync_engine
    if _sync_engine is None:
        _sync_engine = _get_sync_engine()
    return _sync_engine


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    """Session factory for FastAPI dependency injection."""
    return async_sessionmaker(
        bind=get_async_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )


def get_sync_session_factory() -> sessionmaker[Session]:
    """Session factory for Celery tasks."""
    return sessionmaker(
        bind=get_sync_engine(),
        expire_on_commit=False,
    )


async def get_async_session():
    """
    FastAPI dependency that yields an async database session.

    Usage:
        @router.get("/endpoint")
        async def handler(db: AsyncSession = Depends(get_async_session)):
            ...
    """
    session_factory = get_async_session_factory()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def get_sync_session():
    """
    Get a sync session for Celery tasks.

    Usage:
        with get_sync_session() as session:
            ...
    """
    session_factory = get_sync_session_factory()
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def init_db():
    """
    Create all tables on startup.
    Called from FastAPI lifespan.
    """
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_db():
    """
    Dispose engines on shutdown.
    Called from FastAPI lifespan.
    """
    global _async_engine, _sync_engine
    if _async_engine:
        await _async_engine.dispose()
        _async_engine = None
    if _sync_engine:
        _sync_engine.dispose()
        _sync_engine = None
