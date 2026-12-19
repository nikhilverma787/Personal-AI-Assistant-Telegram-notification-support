"""Integration interface for Telegram Bot delivery."""

from __future__ import annotations

from typing import Protocol


class TelegramClient(Protocol):
    """Abstraction for sending messages via Telegram Bot API."""

    async def send_message(self, *, chat_id: int, text: str) -> None: ...
