"""Reminder worker dispatch entrypoint and service export."""

from __future__ import annotations

import asyncio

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

__all__ = ["DispatchRemindersService", "DispatchResultDTO", "run_once"]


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
