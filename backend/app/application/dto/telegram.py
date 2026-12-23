"""Application DTOs for Telegram webhook updates and account linking."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class TelegramLinkCodeDTO(BaseModel):
    """One-time code generated for linking a Telegram chat to a web account."""

    code: str
    expires_at: datetime


class TelegramUserPayload(BaseModel):
    """Subset of Telegram User object from webhook update."""

    id: int


class TelegramChatPayload(BaseModel):
    """Subset of Telegram Chat object from webhook update."""

    id: int


class TelegramMessagePayload(BaseModel):
    """Subset of Telegram Message object from webhook update."""

    message_id: int
    chat: TelegramChatPayload
    text: str | None = None
    from_user: TelegramUserPayload | None = Field(default=None, alias="from")


class TelegramWebhookUpdate(BaseModel):
    """Incoming Telegram Bot API webhook update payload."""

    update_id: int
    message: TelegramMessagePayload | None = None


class TelegramWebhookResultDTO(BaseModel):
    """Webhook processing outcome."""

    status: str
    detail: str = ""


class TelegramPollResultDTO(BaseModel):
    """Summary of one Telegram getUpdates polling batch."""

    fetched: int
    processed: int
    duplicates: int
    ignored: int
