"""FastAPI dependency injection providers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.infrastructure.database.session import DatabaseManager


def get_app_settings(request: Request) -> Settings:
    """Resolve the active Settings instance from application state."""
    return cast("Settings", request.app.state.settings)


def get_database_manager(request: Request) -> DatabaseManager:
    """Resolve the DatabaseManager instance from application state."""
    return cast("DatabaseManager", request.app.state.db_manager)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a transactional async SQLAlchemy session."""
    db_manager = get_database_manager(request)
    async for session in db_manager.session_scope():
        yield session
