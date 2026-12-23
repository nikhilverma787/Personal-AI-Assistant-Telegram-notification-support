"""Integration interface for Telegram Bot delivery and optional update polling."""

from __future__ import annotations

from typing import Any, Protocol


class TelegramClient(Protocol):
    """Abstraction for sending messages and reading updates via Telegram Bot API."""

    async def send_message(self, *, chat_id: int, text: str) -> None: ...
    async def fetch_updates(
        self, *, offset: int | None = None, timeout: int = 0
    ) -> list[dict[str, Any]]: ...
