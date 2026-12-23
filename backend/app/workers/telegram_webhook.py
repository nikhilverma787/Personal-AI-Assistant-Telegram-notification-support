"""CLI helper for registering, inspecting, and removing Telegram push webhooks."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import TelegramDeliveryError, ValidationError

logger = logging.getLogger("app.telegram.webhook")
_TRYCLOUDFLARE_URL_RE = re.compile(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com")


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
        detail = ""
        try:
            err_payload = response.json()
            if isinstance(err_payload, dict) and err_payload.get("description"):
                detail = f": {err_payload['description']}"
        except ValueError:
            pass
        raise TelegramDeliveryError(f"Telegram {endpoint} failed ({response.status_code}){detail}.")
    try:
        data: dict[str, Any] = response.json()
    except ValueError as exc:
        raise TelegramDeliveryError(f"Telegram {endpoint} returned invalid JSON response.") from exc
    if not isinstance(data, dict):
        raise TelegramDeliveryError(f"Telegram {endpoint} returned unexpected JSON payload.")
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


def extract_quick_tunnel_url(payload: Any) -> str | None:
    """Extract and normalize an HTTPS quick-tunnel base URL from cloudflared JSON."""
    if not isinstance(payload, dict):
        return None
    raw = payload.get("hostname") or payload.get("url")
    if not isinstance(raw, str):
        return None
    candidate = raw.strip().rstrip("/")
    if not candidate:
        return None
    if candidate.startswith("https://"):
        host = candidate.removeprefix("https://")
    elif candidate.startswith("http://"):
        host = candidate.removeprefix("http://")
    else:
        host = candidate
    if not host or "." not in host or any(ch.isspace() for ch in host):
        return None
    return f"https://{host}"


async def fetch_tunnel_public_url(
    *,
    metrics_url: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str | None:
    """Fetch the active Cloudflare quick-tunnel HTTPS URL from cloudflared metrics."""
    base = metrics_url.strip().rstrip("/")
    if not base:
        return None
    async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
        try:
            quick_resp = await client.get(f"{base}/quicktunnel")
            if quick_resp.status_code == 200:
                try:
                    parsed = quick_resp.json()
                except ValueError:
                    parsed = None
                normalized = extract_quick_tunnel_url(parsed)
                if normalized:
                    return normalized
        except httpx.HTTPError:
            pass

        try:
            metrics_resp = await client.get(f"{base}/metrics")
            if metrics_resp.status_code == 200:
                match = _TRYCLOUDFLARE_URL_RE.search(metrics_resp.text)
                if match:
                    return match.group(0)
        except httpx.HTTPError:
            pass
    return None


async def verify_tunnel_public_health(
    *,
    public_base_url: str,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bool:
    """Return True once the public Cloudflare tunnel URL routes to backend /health/live."""
    health_url = f"{public_base_url.strip().rstrip('/')}/health/live"
    try:
        async with httpx.AsyncClient(timeout=5.0, transport=transport) as client:
            response = await client.get(health_url)
            return response.status_code == 200
    except httpx.HTTPError:
        return False


async def _sync_telegram_tunnel_webhook_step(
    *,
    metrics_url: str,
    bot_token: str,
    webhook_secret: str,
    last_synced_url: str | None = None,
    dns_settle_seconds: float = 0.0,
    verify_public_health: bool = False,
    telegram_base_url: str = "https://api.telegram.org",
    tunnel_transport: httpx.AsyncBaseTransport | None = None,
    public_health_transport: httpx.AsyncBaseTransport | None = None,
    telegram_transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[str | None, bool]:
    """Return (last_synced_url, use_steady_interval) after one sync check."""
    public_url = await fetch_tunnel_public_url(
        metrics_url=metrics_url,
        transport=tunnel_transport,
    )
    if not public_url:
        return last_synced_url, False
    if public_url == last_synced_url:
        return last_synced_url, True

    if dns_settle_seconds > 0:
        await asyncio.sleep(dns_settle_seconds)

    if verify_public_health:
        is_reachable = await verify_tunnel_public_health(
            public_base_url=public_url,
            transport=public_health_transport,
        )
        if not is_reachable:
            logger.info(
                "Waiting for Cloudflare tunnel DNS/HTTPS propagation before registering webhook",
                extra={"tunnel_url": public_url},
            )
            return last_synced_url, False

    webhook_url = build_webhook_url(public_url)
    try:
        result = await set_telegram_webhook(
            bot_token=bot_token,
            public_base_url=public_url,
            secret_token=webhook_secret,
            base_url=telegram_base_url,
            transport=telegram_transport,
        )
    except Exception as exc:
        raise TelegramDeliveryError(f"{exc} (webhook_url={webhook_url})") from exc
    if not result.get("ok"):
        raise TelegramDeliveryError(f"Telegram setWebhook returned non-ok response: {result}")
    logger.info(
        "Telegram tunnel webhook registered",
        extra={"webhook_url": webhook_url},
    )
    return public_url, True


async def sync_telegram_tunnel_webhook_once(
    *,
    metrics_url: str,
    bot_token: str,
    webhook_secret: str,
    last_synced_url: str | None = None,
    dns_settle_seconds: float = 0.0,
    verify_public_health: bool = False,
    telegram_base_url: str = "https://api.telegram.org",
    tunnel_transport: httpx.AsyncBaseTransport | None = None,
    public_health_transport: httpx.AsyncBaseTransport | None = None,
    telegram_transport: httpx.AsyncBaseTransport | None = None,
) -> str | None:
    """Check cloudflared for a public URL and register the Telegram webhook when it changes."""
    updated_url, _ = await _sync_telegram_tunnel_webhook_step(
        metrics_url=metrics_url,
        bot_token=bot_token,
        webhook_secret=webhook_secret,
        last_synced_url=last_synced_url,
        dns_settle_seconds=dns_settle_seconds,
        verify_public_health=verify_public_health,
        telegram_base_url=telegram_base_url,
        tunnel_transport=tunnel_transport,
        public_health_transport=public_health_transport,
        telegram_transport=telegram_transport,
    )
    return updated_url


async def run_telegram_tunnel_sync_loop(
    *,
    metrics_url: str,
    bot_token: str,
    webhook_secret: str,
    initial_poll_interval_seconds: float = 5.0,
    steady_poll_interval_seconds: float = 300.0,
    dns_settle_seconds: float = 8.0,
) -> None:
    """Continuously watch the local Cloudflare tunnel and keep Telegram's webhook synced."""
    last_synced_url: str | None = None
    while True:
        use_steady_interval = False
        try:
            updated_url, use_steady_interval = await _sync_telegram_tunnel_webhook_step(
                metrics_url=metrics_url,
                bot_token=bot_token,
                webhook_secret=webhook_secret,
                last_synced_url=last_synced_url,
                dns_settle_seconds=dns_settle_seconds,
                verify_public_health=True,
            )
            if updated_url is not None:
                last_synced_url = updated_url
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(
                "Failed to auto-sync Telegram tunnel webhook; will retry",
                extra={"error": str(exc)},
            )

        delay = (
            steady_poll_interval_seconds if use_steady_interval else initial_poll_interval_seconds
        )
        await asyncio.sleep(delay)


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
