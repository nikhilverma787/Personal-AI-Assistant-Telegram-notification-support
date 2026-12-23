"""Reminder worker dispatch entrypoint, event-driven loop, and service export."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime

from app.application.services.reminder_dispatch_service import (
    DispatchRemindersService,
    DispatchResultDTO,
)
from app.core.config import get_settings
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.telegram.client import (
    NoopTelegramClient,
    TelegramBotClient,
    TelegramClient,
)

logger = logging.getLogger("app.reminder_scheduler")
_schedule_changed_event: asyncio.Event | None = None

__all__ = [
    "DispatchRemindersService",
    "DispatchResultDTO",
    "notify_reminder_schedule_changed",
    "run_embedded_reminder_scheduler",
    "run_once",
]


def notify_reminder_schedule_changed() -> None:
    """Wake the embedded reminder scheduler immediately when reminders are created/updated."""
    if _schedule_changed_event is not None:
        _schedule_changed_event.set()


async def run_embedded_reminder_scheduler(
    *,
    db_manager: DatabaseManager,
    telegram_client: TelegramClient,
    batch_size: int = 50,
    max_idle_sleep_seconds: float = 300.0,
) -> None:
    """Sleep until the next scheduled reminder is due instead of polling on a fixed 30s timer."""
    global _schedule_changed_event
    event = asyncio.Event()
    _schedule_changed_event = event
    uow = SqlAlchemyUnitOfWork(db_manager.session_factory)
    service = DispatchRemindersService(
        uow=uow,
        telegram_client=telegram_client,
        batch_size=batch_size,
    )

    try:
        while True:
            event.clear()
            sleep_seconds = max_idle_sleep_seconds
            try:
                now = datetime.now(tz=UTC)
                async with uow:
                    next_due = await uow.reminders.get_next_pending_scheduled_at(
                        lease_timeout_seconds=service.lease_timeout_seconds
                    )

                if next_due is not None and next_due.tzinfo is None:
                    next_due = next_due.replace(tzinfo=UTC)

                if next_due is not None and next_due <= now:
                    dispatch_res = await service.dispatch_due(now=now)
                    sleep_seconds = 1.0 if dispatch_res.claimed > 0 else 15.0
                elif next_due is not None:
                    delta = (next_due - now).total_seconds()
                    sleep_seconds = max(0.5, min(delta, max_idle_sleep_seconds))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    "Embedded reminder scheduler iteration failed; backing off",
                    extra={"error": str(exc)},
                )
                sleep_seconds = 15.0

            with suppress(TimeoutError):
                await asyncio.wait_for(event.wait(), timeout=sleep_seconds)
    finally:
        if _schedule_changed_event is event:
            _schedule_changed_event = None


async def run_once() -> DispatchResultDTO:
    """Execute one reminder dispatch batch outside the FastAPI HTTP server."""
    settings = get_settings()
    db_manager = DatabaseManager(settings)
    bot_token = (
        settings.telegram_bot_token.get_secret_value().strip()
        if settings.telegram_bot_token
        else ""
    )
    tg_client: TelegramClient = (
        TelegramBotClient(bot_token=bot_token) if bot_token else NoopTelegramClient()
    )
    service = DispatchRemindersService(
        uow=SqlAlchemyUnitOfWork(db_manager.session_factory),
        telegram_client=tg_client,
        batch_size=settings.reminder_batch_size,
    )
    try:
        return await service.dispatch_due()
    finally:
        await db_manager.dispose()


if __name__ == "__main__":
    asyncio.run(run_once())
