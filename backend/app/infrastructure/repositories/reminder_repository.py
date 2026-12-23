"""SQLAlchemy implementation of ReminderRepository with atomic claiming and idempotency."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.reminders.entities import Reminder, ReminderDelivery, ReminderStatus
from app.infrastructure.database.models import ReminderDeliveryModel, ReminderModel


def _to_domain(model: ReminderModel) -> Reminder:
    return Reminder(
        id=model.id,
        user_id=model.user_id,
        task_id=model.task_id,
        title=model.title,
        scheduled_at=model.scheduled_at,
        status=ReminderStatus(model.status),
        claimed_at=model.claimed_at,
        delivered_at=model.delivered_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyReminderRepository:
    """PostgreSQL-backed reminder repository supporting atomic row claiming."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, reminder: Reminder) -> Reminder:
        model = ReminderModel(
            id=reminder.id,
            user_id=reminder.user_id,
            task_id=reminder.task_id,
            title=reminder.title,
            scheduled_at=reminder.scheduled_at,
            status=reminder.status.value,
            claimed_at=reminder.claimed_at,
            delivered_at=reminder.delivered_at,
            created_at=reminder.created_at,
            updated_at=reminder.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_domain(model)

    async def get_by_id_for_user(
        self, reminder_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reminder | None:
        stmt = select(ReminderModel).where(
            ReminderModel.id == reminder_id,
            ReminderModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _to_domain(model) if model else None

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Reminder]:
        stmt = select(ReminderModel).where(ReminderModel.user_id == user_id)
        if status is not None:
            stmt = stmt.where(ReminderModel.status == status.value)
        stmt = stmt.order_by(ReminderModel.scheduled_at.asc()).limit(limit).offset(offset)
        result = await self._session.scalars(stmt)
        return [_to_domain(row) for row in result.all()]

    async def update(self, reminder: Reminder) -> Reminder:
        stmt = select(ReminderModel).where(
            ReminderModel.id == reminder.id,
            ReminderModel.user_id == reminder.user_id,
        )
        model = await self._session.scalar(stmt)
        if model is None:
            return reminder
        model.title = reminder.title
        model.scheduled_at = reminder.scheduled_at
        model.status = reminder.status.value
        model.claimed_at = reminder.claimed_at
        model.delivered_at = reminder.delivered_at
        model.updated_at = reminder.updated_at
        await self._session.flush()
        return _to_domain(model)

    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        stmt = (
            select(ReminderModel.status, func.count(ReminderModel.id))
            .where(ReminderModel.user_id == user_id)
            .group_by(ReminderModel.status)
        )
        rows = (await self._session.execute(stmt)).all()
        return {str(status_val): int(cnt) for status_val, cnt in rows}

    async def claim_due_reminders(
        self,
        *,
        now: datetime,
        batch_size: int,
        stale_before: datetime,
    ) -> Sequence[Reminder]:
        """Atomically lock and mark due or stale-processing reminders as PROCESSING."""
        stmt = (
            select(ReminderModel)
            .where(
                or_(
                    ReminderModel.status.in_(
                        [
                            ReminderStatus.SCHEDULED.value,
                            ReminderStatus.RETRYABLE_FAILURE.value,
                        ]
                    ),
                    (
                        (ReminderModel.status == ReminderStatus.PROCESSING.value)
                        & (ReminderModel.claimed_at <= stale_before)
                    ),
                ),
                ReminderModel.scheduled_at <= now,
            )
            .order_by(ReminderModel.scheduled_at.asc())
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        models = list((await self._session.scalars(stmt)).all())
        for model in models:
            model.status = ReminderStatus.PROCESSING.value
            model.claimed_at = now
            model.updated_at = now
        await self._session.flush()
        return [_to_domain(model) for model in models]

    async def record_delivery_attempt(
        self,
        *,
        reminder: Reminder,
        delivery: ReminderDelivery,
    ) -> bool:
        """Persist delivery attempt idempotently; returns False if idempotency_key exists."""
        insert_stmt = (
            pg_insert(ReminderDeliveryModel)
            .values(
                id=delivery.id,
                reminder_id=delivery.reminder_id,
                idempotency_key=delivery.idempotency_key,
                status=delivery.status,
                attempt_count=delivery.attempt_count,
                last_error_code=delivery.last_error_code,
                created_at=delivery.created_at,
            )
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
            .returning(ReminderDeliveryModel.id)
        )
        inserted_id = await self._session.scalar(insert_stmt)
        if inserted_id is None:
            return False

        # Do not overwrite a reminder that already reached a terminal status while in flight
        current = await self._session.scalar(
            select(ReminderModel)
            .where(
                ReminderModel.id == reminder.id,
                ReminderModel.user_id == reminder.user_id,
            )
            .with_for_update()
        )
        if current is not None and current.status in {
            ReminderStatus.CANCELLED.value,
            ReminderStatus.DELIVERED.value,
        }:
            return False

        await self.update(reminder)
        return True

    async def count_delivery_attempts(self, reminder_id: uuid.UUID) -> int:
        """Count recorded delivery attempts for a reminder."""
        stmt = select(func.count(ReminderDeliveryModel.id)).where(
            ReminderDeliveryModel.reminder_id == reminder_id
        )
        return int((await self._session.scalar(stmt)) or 0)

    async def get_next_pending_scheduled_at(
        self,
        *,
        lease_timeout_seconds: int = 300,
    ) -> datetime | None:
        """Return earliest pending scheduled_at or stale-processing lease expiry, if any."""
        from datetime import timedelta

        pending_stmt = select(func.min(ReminderModel.scheduled_at)).where(
            ReminderModel.status.in_(
                [
                    ReminderStatus.SCHEDULED.value,
                    ReminderStatus.RETRYABLE_FAILURE.value,
                ]
            )
        )
        processing_stmt = select(func.min(ReminderModel.claimed_at)).where(
            ReminderModel.status == ReminderStatus.PROCESSING.value,
            ReminderModel.claimed_at.is_not(None),
        )
        pending_due = await self._session.scalar(pending_stmt)
        oldest_claimed = await self._session.scalar(processing_stmt)
        candidates: list[datetime] = []
        if isinstance(pending_due, datetime):
            candidates.append(pending_due)
        if isinstance(oldest_claimed, datetime):
            candidates.append(oldest_claimed + timedelta(seconds=lease_timeout_seconds))
        return min(candidates) if candidates else None
