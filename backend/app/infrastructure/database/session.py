"""PostgreSQL async engine, session factory, and health verification."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings

logger = logging.getLogger("app.database")


class DatabaseManager:
    """Manages SQLAlchemy async engine pooling, sessions, and graceful shutdown."""

    def __init__(self, settings: Settings) -> None:
        self._health_timeout = settings.database_health_timeout_seconds
        self._engine: AsyncEngine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
        )
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    @property
    def engine(self) -> AsyncEngine:
        """Return the underlying SQLAlchemy async engine."""
        return self._engine

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Return the async session maker."""
        return self._session_factory

    async def session_scope(self) -> AsyncIterator[AsyncSession]:
        """Provide an async session with rollback on unhandled exceptions."""
        async with self._session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    async def check_health(self) -> bool:
        """Verify PostgreSQL connectivity by executing a lightweight SELECT 1 query."""
        try:
            async with asyncio.timeout(self._health_timeout), self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception as exc:
            logger.warning(
                "Database readiness check failed",
                extra={"exception_type": type(exc).__name__},
            )
            return False

    async def dispose(self) -> None:
        """Close all pooled database connections on application shutdown."""
        await self._engine.dispose()
