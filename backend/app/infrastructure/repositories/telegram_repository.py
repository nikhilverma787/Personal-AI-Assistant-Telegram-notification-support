"""SQLAlchemy repository for Telegram update deduplication and account linking."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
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

    async def claim_update(
        self,
        *,
        update_id: int,
        telegram_user_id: int | None,
        now: datetime,
        max_attempts: int,
    ) -> bool:
        """Claim an update, allowing retry after failure or an expired processing lease."""
        stale_before = now - timedelta(minutes=5)
        stmt = (
            pg_insert(TelegramUpdateModel)
            .values(
                update_id=update_id,
                telegram_user_id=telegram_user_id,
                status="processing",
                attempt_count=1,
                received_at=now,
                claimed_at=now,
                next_attempt_at=None,
            )
            .on_conflict_do_update(
                index_elements=["update_id"],
                set_={
                    "status": "processing",
                    "attempt_count": TelegramUpdateModel.attempt_count + 1,
                    "claimed_at": now,
                    "telegram_user_id": telegram_user_id,
                    "next_attempt_at": None,
                },
                where=(
                    (
                        (TelegramUpdateModel.status == "failed")
                        & (TelegramUpdateModel.attempt_count < max_attempts)
                        & (
                            (TelegramUpdateModel.next_attempt_at.is_(None))
                            | (TelegramUpdateModel.next_attempt_at <= now)
                        )
                    )
                    | (
                        (TelegramUpdateModel.status == "processing")
                        & (TelegramUpdateModel.claimed_at < stale_before)
                        & (TelegramUpdateModel.attempt_count < max_attempts)
                    )
                ),
            )
            .returning(TelegramUpdateModel.update_id)
        )
        inserted = await self._session.scalar(stmt)
        if inserted is None:
            model = await self._session.get(TelegramUpdateModel, update_id)
            if (
                model is not None
                and model.status == "processing"
                and model.claimed_at < stale_before
                and model.attempt_count >= max_attempts
            ):
                model.status = "dead_letter"
                await self._session.flush()
        return inserted is not None

    async def get_update_status(self, *, update_id: int) -> str | None:
        status = await self._session.scalar(
            select(TelegramUpdateModel.status).where(TelegramUpdateModel.update_id == update_id)
        )
        return str(status) if status is not None else None

    async def complete_update(self, *, update_id: int, processed_at: datetime) -> None:
        model = await self._session.get(TelegramUpdateModel, update_id)
        if model is not None:
            model.status = "completed"
            model.processed_at = processed_at
            model.next_attempt_at = None
            await self._session.flush()

    async def fail_update(self, *, update_id: int, failed_at: datetime, max_attempts: int) -> bool:
        """Mark an attempt failed; return True when it has reached the dead-letter limit."""
        model = await self._session.get(TelegramUpdateModel, update_id)
        if model is not None and model.status == "processing":
            final_failure = model.attempt_count >= max_attempts
            model.status = "dead_letter" if final_failure else "failed"
            model.next_attempt_at = (
                None
                if final_failure
                else failed_at + timedelta(seconds=min(60 * model.attempt_count, 900))
            )
            await self._session.flush()
            return final_failure
        return False

    async def get_next_update_offset(self, *, now: datetime, max_attempts: int) -> int | None:
        """Keep Telegram's offset at the earliest retryable update until it is terminal."""
        stale_before = now - timedelta(minutes=5)
        await self._session.execute(
            update(TelegramUpdateModel)
            .where(
                TelegramUpdateModel.status == "processing",
                TelegramUpdateModel.claimed_at < stale_before,
                TelegramUpdateModel.attempt_count >= max_attempts,
            )
            .values(status="dead_letter")
        )
        retryable_stmt = select(func.min(TelegramUpdateModel.update_id)).where(
            (
                (TelegramUpdateModel.status == "failed")
                & (TelegramUpdateModel.attempt_count < max_attempts)
            )
            | (TelegramUpdateModel.status == "processing")
        )
        retryable_id = await self._session.scalar(retryable_stmt)
        if retryable_id is not None:
            return int(retryable_id)

        terminal_stmt = select(func.max(TelegramUpdateModel.update_id)).where(
            TelegramUpdateModel.status.in_(["completed", "dead_letter"])
        )
        terminal_id = await self._session.scalar(terminal_stmt)
        return int(terminal_id) + 1 if terminal_id is not None else None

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
