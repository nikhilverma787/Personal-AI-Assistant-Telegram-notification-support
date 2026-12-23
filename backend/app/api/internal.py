"""Internal protected endpoints for scheduled background triggers."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header

from app.application.dto.telegram import TelegramPollResultDTO
from app.application.services.reminder_dispatch_service import (
    DispatchRemindersService,
    DispatchResultDTO,
)
from app.application.services.telegram_service import TelegramService
from app.core.config import Settings
from app.core.dependencies import (
    get_app_settings,
    get_dispatch_reminders_service,
    get_telegram_service,
)
from app.core.exceptions import PermissionDeniedError

internal_router = APIRouter(prefix="/internal", tags=["internal"])


@internal_router.post("/reminders/dispatch", response_model=DispatchResultDTO)
async def dispatch_due_reminders(
    x_reminder_worker_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
    dispatch_service: DispatchRemindersService = Depends(get_dispatch_reminders_service),
) -> DispatchResultDTO:
    """Protected trigger called by Cloudflare Workers Cron to dispatch due reminders."""
    expected = (
        settings.reminder_worker_secret.get_secret_value().strip()
        if settings.reminder_worker_secret
        else ""
    )
    if not expected:
        raise PermissionDeniedError("Reminder worker secret is not configured.")

    if not x_reminder_worker_secret or not hmac.compare_digest(x_reminder_worker_secret, expected):
        raise PermissionDeniedError("Invalid reminder worker secret.")

    return await dispatch_service.dispatch_due()


@internal_router.post("/telegram/poll", response_model=TelegramPollResultDTO)
async def poll_telegram_updates(
    x_reminder_worker_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
    telegram_service: TelegramService = Depends(get_telegram_service),
) -> TelegramPollResultDTO:
    """Protected trigger to poll Telegram getUpdates for two-way assistant messaging."""
    expected = (
        settings.reminder_worker_secret.get_secret_value().strip()
        if settings.reminder_worker_secret
        else ""
    )
    if not expected:
        raise PermissionDeniedError("Reminder worker secret is not configured.")

    if not x_reminder_worker_secret or not hmac.compare_digest(x_reminder_worker_secret, expected):
        raise PermissionDeniedError("Invalid reminder worker secret.")

    return await telegram_service.poll_updates_once()
