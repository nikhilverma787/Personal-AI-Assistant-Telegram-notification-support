"""CLI helper for registering, inspecting, and removing Telegram push webhooks."""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import TelegramDeliveryError, ValidationError


def build_webhook_url(public_base_url: str) -> str:
    """Validate an HTTPS public base URL and return the backend webhook endpoint URL."""
    cleaned = public_base_url.strip().rstrip("/")
    if not cleaned.startswith("https://"):
        raise ValidationError("Telegram webhook base URL must start with 'https://'.")
    if cleaned.endswith("/api/v1/telegram/webhook"):
        return cleaned
    return f"{cleaned}/api/v1/telegram/webhook"


async def _call_telegram_api(
    *,
    method: str,
    bot_token: str,
    endpoint: str,
    base_url: str = "https://api.telegram.org",
    json_payload: dict[str, Any] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    if not bot_token.strip():
        raise ValidationError("TELEGRAM_BOT_TOKEN is required.")
    api_url = f"{base_url.rstrip('/')}/bot{bot_token.strip()}/{endpoint}"
    try:
        async with httpx.AsyncClient(timeout=15.0, transport=transport) as client:
            response = await client.request(method, api_url, json=json_payload)
    except httpx.TimeoutException as exc:
        raise TelegramDeliveryError(f"Telegram {endpoint} request timed out.") from exc
    except httpx.HTTPError as exc:
        raise TelegramDeliveryError(
            f"Telegram {endpoint} network error: {type(exc).__name__}."
        ) from exc
    if response.status_code >= 400:
        raise TelegramDeliveryError(f"Telegram {endpoint} failed ({response.status_code}).")
    data: dict[str, Any] = response.json()
    return data


async def set_telegram_webhook(
    *,
    bot_token: str,
    public_base_url: str,
    secret_token: str,
    base_url: str = "https://api.telegram.org",
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Register the push webhook URL and secret token with Telegram Bot API."""
    if not secret_token.strip():
        raise ValidationError("TELEGRAM_WEBHOOK_SECRET is required.")
    webhook_url = build_webhook_url(public_base_url)
    return await _call_telegram_api(
        method="POST",
        bot_token=bot_token,
        endpoint="setWebhook",
        base_url=base_url,
        json_payload={
            "url": webhook_url,
            "secret_token": secret_token.strip(),
            "allowed_updates": ["message"],
        },
        transport=transport,
    )


async def get_telegram_webhook_info(
    *,
    bot_token: str,
    base_url: str = "https://api.telegram.org",
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Query Telegram getWebhookInfo without exposing bot credentials."""
    return await _call_telegram_api(
        method="GET",
        bot_token=bot_token,
        endpoint="getWebhookInfo",
        base_url=base_url,
        transport=transport,
    )


async def delete_telegram_webhook(
    *,
    bot_token: str,
    base_url: str = "https://api.telegram.org",
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """Remove any active Telegram push webhook."""
    return await _call_telegram_api(
        method="POST",
        bot_token=bot_token,
        endpoint="deleteWebhook",
        base_url=base_url,
        json_payload={"drop_pending_updates": False},
        transport=transport,
    )


async def _main(argv: list[str]) -> int:
    settings = get_settings()
    bot_token = (
        settings.telegram_bot_token.get_secret_value().strip()
        if settings.telegram_bot_token
        else ""
    )
    webhook_secret = (
        settings.telegram_webhook_secret.get_secret_value().strip()
        if settings.telegram_webhook_secret
        else ""
    )

    if len(argv) < 2 or argv[1] not in {"set", "info", "delete"}:
        print("Usage: python -m app.workers.telegram_webhook <set <https_url>|info|delete>")
        return 1

    action = argv[1]
    if action == "set":
        if len(argv) < 3:
            print("Usage: python -m app.workers.telegram_webhook set <https_public_base_url>")
            return 1
        result = await set_telegram_webhook(
            bot_token=bot_token,
            public_base_url=argv[2],
            secret_token=webhook_secret,
        )
        print(json.dumps(result, indent=2))
        return 0
    if action == "info":
        result = await get_telegram_webhook_info(bot_token=bot_token)
        print(json.dumps(result, indent=2))
        return 0
    result = await delete_telegram_webhook(bot_token=bot_token)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main(sys.argv)))
