"""Telegram Bot API webhook presentation endpoint."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.application.dto.telegram import TelegramWebhookResultDTO, TelegramWebhookUpdate
from app.application.services.telegram_service import TelegramService
from app.core.config import Settings
from app.core.dependencies import get_app_settings, get_telegram_service
from app.core.exceptions import PermissionDeniedError

router = APIRouter(prefix="/telegram", tags=["telegram"])


@router.post("/webhook", response_model=TelegramWebhookResultDTO)
async def telegram_webhook(
    payload: TelegramWebhookUpdate,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
    telegram_service: TelegramService = Depends(get_telegram_service),
) -> TelegramWebhookResultDTO:
    """Receive and verify Telegram Bot webhook updates."""
    expected_secret = (
        settings.telegram_webhook_secret.get_secret_value().strip()
        if settings.telegram_webhook_secret
        else ""
    )
    if not expected_secret:
        raise PermissionDeniedError("Telegram webhook secret is not configured.")

    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        x_telegram_bot_api_secret_token, expected_secret
    ):
        raise PermissionDeniedError("Invalid Telegram webhook secret token.")

    result = await telegram_service.handle_webhook_update(payload)
    if result.status in {"error", "retry_later"}:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram update processing failed; retry the update.",
        )
    return result
