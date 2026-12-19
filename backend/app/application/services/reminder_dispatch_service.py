"""Reminder dispatch application service with atomic claiming, retries, and idempotency."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from app.application.interfaces.repositories import UnitOfWork
from app.application.interfaces.telegram import TelegramClient
from app.core.exceptions import TelegramDeliveryError
from app.domain.reminders.entities import ReminderDelivery, ReminderStatus

logger = logging.getLogger("app.reminder_dispatch")


class DispatchResultDTO(BaseModel):
    """Summary of a single reminder dispatch batch execution."""

    claimed: int
    delivered: int
    retryable_failures: int
    permanent_failures: int
    skipped_duplicates: int


class DispatchRemindersService:
    """Claims due reminders atomically and delivers Telegram notifications safely."""

    def __init__(
        self,
        *,
        uow: UnitOfWork,
        telegram_client: TelegramClient,
        batch_size: int = 50,
        lease_timeout_seconds: int = 300,
        retry_backoff_seconds: int = 60,
        max_delivery_attempts: int = 5,
    ) -> None:
        self._uow = uow
        self._telegram_client = telegram_client
        self._batch_size = batch_size
        self._lease_timeout_seconds = lease_timeout_seconds
        self._retry_backoff_seconds = retry_backoff_seconds
        self._max_delivery_attempts = max_delivery_attempts

    async def dispatch_due(self, *, now: datetime | None = None) -> DispatchResultDTO:
        """Claim due reminders in a short transaction, send outside locks, and persist status."""
        current_time = now or datetime.now(tz=UTC)
        stale_before = current_time - timedelta(seconds=self._lease_timeout_seconds)

        # Transaction 1: Atomically claim batch and commit before calling Telegram
        async with self._uow:
            claimed = list(
                await self._uow.reminders.claim_due_reminders(
                    now=current_time,
                    batch_size=self._batch_size,
                    stale_before=stale_before,
                )
            )
            await self._uow.commit()

        delivered_count = 0
        retryable_count = 0
        permanent_count = 0
        skipped_count = 0

        for reminder in claimed:
            async with self._uow:
                user = await self._uow.users.get_by_id(reminder.user_id)

            if user is None or user.telegram_id is None:
                reminder.status = ReminderStatus.PERMANENT_FAILURE
                reminder.updated_at = current_time
                async with self._uow:
                    await self._uow.reminders.record_delivery_attempt(
                        reminder=reminder,
                        delivery=ReminderDelivery(
                            id=uuid.uuid4(),
                            reminder_id=reminder.id,
                            idempotency_key=f"rem-perm:{reminder.id}:{uuid.uuid4()}",
                            status="permanent_failure",
                            last_error_code="missing_telegram_link",
                        ),
                    )
                    await self._uow.commit()
                permanent_count += 1
                continue

            delivered_key = f"rem-delivered:{reminder.id}:{int(reminder.scheduled_at.timestamp())}"
            try:
                await self._telegram_client.send_message(
                    chat_id=user.telegram_id,
                    text=f"Reminder: {reminder.title}",
                )
            except TelegramDeliveryError as exc:
                async with self._uow:
                    prior_attempts = await self._uow.reminders.count_delivery_attempts(reminder.id)
                attempt_number = prior_attempts + 1
                is_retryable = bool(exc.details.get("retryable", True)) and (
                    attempt_number < self._max_delivery_attempts
                )
                error_code = str(exc.details.get("error_code", exc.code))
                if is_retryable:
                    reminder.status = ReminderStatus.RETRYABLE_FAILURE
                    reminder.scheduled_at = current_time + timedelta(
                        seconds=self._retry_backoff_seconds * attempt_number
                    )
                    reminder.claimed_at = None
                    retryable_count += 1
                    delivery_status = "retryable_failure"
                else:
                    reminder.status = ReminderStatus.PERMANENT_FAILURE
                    permanent_count += 1
                    delivery_status = "permanent_failure"

                reminder.updated_at = current_time
                async with self._uow:
                    await self._uow.reminders.record_delivery_attempt(
                        reminder=reminder,
                        delivery=ReminderDelivery(
                            id=uuid.uuid4(),
                            reminder_id=reminder.id,
                            idempotency_key=f"rem-err:{reminder.id}:{uuid.uuid4()}",
                            status=delivery_status,
                            attempt_count=attempt_number,
                            last_error_code=error_code,
                        ),
                    )
                    await self._uow.commit()
                continue

            reminder.status = ReminderStatus.DELIVERED
            reminder.delivered_at = current_time
            reminder.updated_at = current_time
            async with self._uow:
                recorded = await self._uow.reminders.record_delivery_attempt(
                    reminder=reminder,
                    delivery=ReminderDelivery(
                        id=uuid.uuid4(),
                        reminder_id=reminder.id,
                        idempotency_key=delivered_key,
                        status="delivered",
                    ),
                )
                await self._uow.commit()

            if recorded:
                delivered_count += 1
            else:
                skipped_count += 1

        logger.info(
            "Reminder dispatch batch completed",
            extra={
                "claimed": len(claimed),
                "delivered": delivered_count,
                "retryable_failures": retryable_count,
                "permanent_failures": permanent_count,
                "skipped_duplicates": skipped_count,
            },
        )
        return DispatchResultDTO(
            claimed=len(claimed),
            delivered=delivered_count,
            retryable_failures=retryable_count,
            permanent_failures=permanent_count,
            skipped_duplicates=skipped_count,
        )
