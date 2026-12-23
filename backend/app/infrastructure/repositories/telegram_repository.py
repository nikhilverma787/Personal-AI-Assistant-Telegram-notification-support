"""SQLAlchemy repository for Telegram update deduplication and account linking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models import (
    TelegramLinkCodeModel,
    TelegramUpdateModel,
)


class SqlAlchemyTelegramRepository:
    """PostgreSQL-backed repository for Telegram webhook idempotency and link codes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def mark_update_processed(self, *, update_id: int, telegram_user_id: int | None) -> bool:
        """Record an incoming Telegram update_id idempotently; returns False if duplicate."""
        stmt = (
            pg_insert(TelegramUpdateModel)
            .values(
                update_id=update_id,
                telegram_user_id=telegram_user_id,
                received_at=datetime.now(tz=UTC),
            )
            .on_conflict_do_nothing(index_elements=["update_id"])
            .returning(TelegramUpdateModel.update_id)
        )
        inserted = await self._session.scalar(stmt)
        return inserted is not None

    async def get_last_processed_update_id(self) -> int | None:
        """Return the highest processed Telegram update_id for incremental polling."""
        stmt = select(func.max(TelegramUpdateModel.update_id))
        result = await self._session.scalar(stmt)
        return int(result) if result is not None else None

    async def create_link_code(
        self, *, code: str, user_id: uuid.UUID, expires_at: datetime
    ) -> None:
        """Persist a single-use Telegram linking code."""
        model = TelegramLinkCodeModel(
            code=code,
            user_id=user_id,
            expires_at=expires_at,
            created_at=datetime.now(tz=UTC),
        )
        self._session.add(model)
        await self._session.flush()

    async def consume_link_code(self, *, code: str, now: datetime) -> uuid.UUID | None:
        """Validate and consume an unexpired, unused link code; returns user_id or None."""
        stmt = select(TelegramLinkCodeModel).where(TelegramLinkCodeModel.code == code.strip())
        model = await self._session.scalar(stmt)
        if model is None or model.used_at is not None or model.expires_at < now:
            return None
        model.used_at = now
        await self._session.flush()
        return model.user_id
