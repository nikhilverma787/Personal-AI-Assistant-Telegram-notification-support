"""Standalone worker entrypoint for polling two-way Telegram bot updates."""

from __future__ import annotations

import asyncio

from app.application.dto.telegram import TelegramPollResultDTO
from app.application.services.assistant_service import AssistantService
from app.application.services.telegram_service import TelegramService
from app.core.config import get_settings
from app.infrastructure.ai.factory import create_ai_provider
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.telegram.client import (
    NoopTelegramClient,
    TelegramBotClient,
    TelegramClient,
)

__all__ = ["run_once"]


async def run_once() -> TelegramPollResultDTO:
    """Execute one Telegram getUpdates polling cycle outside the HTTP server."""
    settings = get_settings()
    db_manager = DatabaseManager(settings)
    uow = SqlAlchemyUnitOfWork(db_manager.session_factory)
    ai_provider = create_ai_provider(settings)
    assistant_service = AssistantService(
        uow=uow,
        ai_provider=ai_provider,
        max_steps=settings.agent_max_steps,
        max_tool_rounds=settings.agent_max_tool_rounds,
        context_token_budget=settings.ai_context_token_budget,
        run_token_budget=settings.ai_run_token_budget,
    )
    bot_token = (
        settings.telegram_bot_token.get_secret_value().strip()
        if settings.telegram_bot_token
        else ""
    )
    tg_client: TelegramClient = (
        TelegramBotClient(bot_token=bot_token) if bot_token else NoopTelegramClient()
    )
    service = TelegramService(
        uow=uow,
        telegram_client=tg_client,
        assistant_service=assistant_service,
    )
    try:
        return await service.poll_updates_once()
    finally:
        await db_manager.dispose()


if __name__ == "__main__":
    asyncio.run(run_once())
