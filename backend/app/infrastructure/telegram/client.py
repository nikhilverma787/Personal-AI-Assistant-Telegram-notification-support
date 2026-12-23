"""Telegram Bot API adapter interface and HTTP client implementation."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.application.interfaces.telegram import TelegramClient
from app.core.exceptions import TelegramDeliveryError

logger = logging.getLogger("app.telegram")

__all__ = ["NoopTelegramClient", "TelegramBotClient", "TelegramClient"]


class TelegramBotClient:
    """Async Telegram Bot API client with timeouts, rate-limit handling, and bounded retries."""

    def __init__(
        self,
        *,
        bot_token: str,
        timeout_seconds: float = 10.0,
        max_retries: int = 1,
        base_url: str = "https://api.telegram.org",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._bot_token = bot_token
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    async def send_message(self, *, chat_id: int, text: str) -> None:
        """Send a text message to a Telegram chat with retry classification."""
        if not self._bot_token:
            raise TelegramDeliveryError(
                "TELEGRAM_BOT_TOKEN is not configured.",
                details={"retryable": False, "error_code": "telegram_not_configured"},
            )

        url = f"{self._base_url}/bot{self._bot_token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text[:4096]}

        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = await client.post(url, json=payload)
            except httpx.TimeoutException as exc:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                raise TelegramDeliveryError(
                    "Telegram API request timed out.",
                    details={"retryable": True, "error_code": "telegram_timeout"},
                ) from exc
            except httpx.HTTPError as exc:
                raise TelegramDeliveryError(
                    "Telegram API network error.",
                    details={"retryable": True, "error_code": "telegram_network_error"},
                ) from exc

            if response.status_code == 429:
                retry_after = 0.05
                try:
                    body = response.json()
                    retry_after = float(body.get("parameters", {}).get("retry_after", 0.05))
                except Exception:
                    pass
                if attempt < self._max_retries and retry_after <= 0.2:
                    await asyncio.sleep(retry_after)
                    continue
                raise TelegramDeliveryError(
                    "Telegram API rate limit exceeded.",
                    details={
                        "retryable": True,
                        "error_code": "telegram_rate_limit",
                        "retry_after_seconds": retry_after,
                    },
                )

            if response.status_code >= 500:
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                raise TelegramDeliveryError(
                    f"Telegram API server error ({response.status_code}).",
                    details={
                        "retryable": True,
                        "error_code": f"telegram_http_{response.status_code}",
                    },
                )

            if response.status_code >= 400:
                raise TelegramDeliveryError(
                    f"Telegram API rejected message ({response.status_code}).",
                    details={
                        "retryable": False,
                        "error_code": f"telegram_http_{response.status_code}",
                    },
                )
            return

    async def fetch_updates(
        self, *, offset: int | None = None, timeout: int = 0
    ) -> list[dict[str, Any]]:
        """Fetch pending bot updates via getUpdates (used when no webhook is registered)."""
        if not self._bot_token:
            return []
        url = f"{self._base_url}/bot{self._bot_token}/getUpdates"
        params: dict[str, int | str] = {"allowed_updates": '["message"]'}
        if offset is not None:
            params["offset"] = offset
        if timeout > 0:
            params["timeout"] = timeout
        request_timeout = max(self._timeout_seconds, float(timeout) + 5.0)
        try:
            async with httpx.AsyncClient(
                timeout=request_timeout,
                transport=self._transport,
            ) as client:
                response = await client.get(url, params=params)
            if response.status_code != 200:
                return []
            payload = response.json()
            result = payload.get("result")
            return result if isinstance(result, list) else []
        except Exception as exc:
            logger.warning(
                "Failed fetching Telegram updates",
                extra={"exception_type": type(exc).__name__},
            )
            return []


class NoopTelegramClient:
    """Fallback Telegram client when bot token is absent in local/test mode."""

    def __init__(self) -> None:
        self.sent_messages: list[tuple[int, str]] = []

    async def send_message(self, *, chat_id: int, text: str) -> None:
        self.sent_messages.append((chat_id, text))
        logger.info(
            "Telegram message recorded in NoopTelegramClient",
            extra={"chat_id": chat_id, "length": len(text)},
        )

    async def fetch_updates(
        self, *, offset: int | None = None, timeout: int = 0
    ) -> list[dict[str, Any]]:
        return []
