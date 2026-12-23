"""Unit tests for Phase 5 Telegram Bot adapter, webhook verification, linking, and idempotency."""

from __future__ import annotations

import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.application.dto.telegram import TelegramWebhookUpdate
from app.application.interfaces.ai_provider import AIResponse, ToolCall
from app.application.services.assistant_service import AssistantService
from app.application.services.telegram_service import TelegramService
from app.core.config import Settings
from app.core.dependencies import get_telegram_service
from app.core.exceptions import TelegramDeliveryError, ValidationError
from app.domain.users.entities import User
from app.infrastructure.ai.mock import MockAIProvider
from app.infrastructure.telegram.client import NoopTelegramClient, TelegramBotClient
from app.main import create_app
from app.workers.telegram_webhook import (
    build_webhook_url,
    delete_telegram_webhook,
    extract_quick_tunnel_url,
    fetch_tunnel_public_url,
    get_telegram_webhook_info,
    set_telegram_webhook,
    sync_telegram_tunnel_webhook_once,
)
from tests.unit.test_phase4_agent import _FullFakeUnitOfWork


@pytest.mark.asyncio
async def test_telegram_bot_client_send_rate_limit_and_permanent_error() -> None:
    calls: list[dict[str, object]] = []

    def ok_handler(request: httpx.Request) -> httpx.Response:
        calls.append({"url": str(request.url)})
        return httpx.Response(200, json={"ok": True})

    bot = TelegramBotClient(
        bot_token="bot-secret-123",
        transport=httpx.MockTransport(ok_handler),
    )
    await bot.send_message(chat_id=1001, text="Hello")
    assert len(calls) == 1

    def rate_limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"parameters": {"retry_after": 10}})

    bot_rl = TelegramBotClient(
        bot_token="bot-secret-123",
        max_retries=0,
        transport=httpx.MockTransport(rate_limit_handler),
    )
    with pytest.raises(TelegramDeliveryError) as exc_rl:
        await bot_rl.send_message(chat_id=1001, text="Hello")
    assert exc_rl.value.details["retryable"] is True

    def blocked_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"description": "Forbidden: bot was blocked by the user"})

    bot_blocked = TelegramBotClient(
        bot_token="bot-secret-123",
        transport=httpx.MockTransport(blocked_handler),
    )
    with pytest.raises(TelegramDeliveryError) as exc_perm:
        await bot_blocked.send_message(chat_id=1001, text="Hello")
    assert exc_perm.value.details["retryable"] is False


@pytest.mark.asyncio
async def test_telegram_webhook_secret_validation() -> None:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("phase5-secret-key-that-is-at-least-32-characters"),
        ai_provider="mock",
        ai_model="mock-model",
        telegram_webhook_secret=SecretStr("tg-webhook-secret-xyz"),
        mcp_enabled=False,
    )
    app = create_app(settings=settings)
    uow = _FullFakeUnitOfWork()
    tg_service = TelegramService(
        uow=uow,
        telegram_client=NoopTelegramClient(),
        assistant_service=AssistantService(uow=uow, ai_provider=MockAIProvider()),
    )
    app.dependency_overrides[get_telegram_service] = lambda: tg_service

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            bad = await client.post(
                "/api/v1/telegram/webhook",
                headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
                json={"update_id": 100},
            )
            assert bad.status_code == 403

            good = await client.post(
                "/api/v1/telegram/webhook",
                headers={"X-Telegram-Bot-Api-Secret-Token": "tg-webhook-secret-xyz"},
                json={"update_id": 100},
            )
            assert good.status_code == 200
            assert good.json()["status"] == "ignored"


@pytest.mark.asyncio
async def test_telegram_account_linking_dedup_and_agent_execution() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = uuid.uuid4()
    async with uow:
        await uow.users.create(User(id=user_id, email="tguser@example.com", password_hash="hash"))
        await uow.commit()

    tg_client = NoopTelegramClient()
    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="tg-tc-1",
                        name="create_task",
                        arguments={"title": "Buy milk from Telegram"},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Added task 'Buy milk from Telegram'.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    tg_service = TelegramService(
        uow=uow,
        telegram_client=tg_client,
        assistant_service=AssistantService(uow=uow, ai_provider=mock_ai),
    )

    # 1. Unlinked user gets onboarding prompt
    unlinked = await tg_service.handle_webhook_update(
        TelegramWebhookUpdate.model_validate(
            {
                "update_id": 1,
                "message": {
                    "message_id": 10,
                    "chat": {"id": 555},
                    "from": {"id": 777},
                    "text": "hi",
                },
            }
        )
    )
    assert unlinked.status == "unlinked_user"
    assert "not linked" in tg_client.sent_messages[-1][1].lower()

    # 2. Generate link code and link via /link <CODE>
    link_dto = await tg_service.generate_link_code(user_id)
    linked = await tg_service.handle_webhook_update(
        TelegramWebhookUpdate.model_validate(
            {
                "update_id": 2,
                "message": {
                    "message_id": 11,
                    "chat": {"id": 555},
                    "from": {"id": 777},
                    "text": f"/link {link_dto.code}",
                },
            }
        )
    )
    assert linked.status == "linked"

    # 3. Linked user sends natural-language task creation
    processed = await tg_service.handle_webhook_update(
        TelegramWebhookUpdate.model_validate(
            {
                "update_id": 3,
                "message": {
                    "message_id": 12,
                    "chat": {"id": 555},
                    "from": {"id": 777},
                    "text": "Create a task to buy milk from Telegram",
                },
            }
        )
    )
    assert processed.status == "processed"
    assert "Buy milk from Telegram" in tg_client.sent_messages[-1][1]

    # 4. Duplicate update_id=3 is ignored without duplicate side effects
    dup = await tg_service.handle_webhook_update(
        TelegramWebhookUpdate.model_validate(
            {
                "update_id": 3,
                "message": {
                    "message_id": 12,
                    "chat": {"id": 555},
                    "from": {"id": 777},
                    "text": "Create a task to buy milk from Telegram",
                },
            }
        )
    )
    assert dup.status == "duplicate_ignored"

    async with uow:
        tasks = await uow.tasks.list_for_user(user_id)
    assert len(tasks) == 1

    # 5. Bare /link without a code prompts usage instead of hitting assistant
    bare_link = await tg_service.handle_webhook_update(
        TelegramWebhookUpdate.model_validate(
            {
                "update_id": 4,
                "message": {
                    "message_id": 13,
                    "chat": {"id": 555},
                    "from": {"id": 777},
                    "text": "/link",
                },
            }
        )
    )
    assert bare_link.status == "link_failed"
    assert "/link LINK-" in tg_client.sent_messages[-1][1]


@pytest.mark.asyncio
async def test_telegram_sync_link_falls_back_to_polling_locally() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = uuid.uuid4()
    async with uow:
        await uow.users.create(User(id=user_id, email="sync@example.com", password_hash="hash"))
        await uow.commit()

    class _PollingTelegramClient(NoopTelegramClient):
        def __init__(self) -> None:
            super().__init__()
            self.updates: list[dict[str, object]] = []

        async def fetch_updates(
            self, *, offset: int | None = None, timeout: int = 0
        ) -> list[dict[str, object]]:
            return self.updates

    tg_client = _PollingTelegramClient()
    tg_service = TelegramService(
        uow=uow,
        telegram_client=tg_client,
        assistant_service=AssistantService(uow=uow, ai_provider=MockAIProvider()),
    )

    link_dto = await tg_service.generate_link_code(user_id)
    tg_client.updates = [
        {
            "update_id": 900,
            "message": {
                "message_id": 1,
                "chat": {"id": 8888},
                "from": {"id": 8888},
                "text": f"/link {link_dto.code}",
            },
        }
    ]

    updated_user = await tg_service.sync_link_from_updates(user_id)
    assert updated_user.telegram_id == 8888


@pytest.mark.asyncio
async def test_telegram_poll_updates_and_two_way_confirmation() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = uuid.uuid4()
    task_id = uuid.uuid4()
    from app.domain.tasks.entities import Task

    async with uow:
        await uow.users.create(
            User(id=user_id, email="twoway@example.com", password_hash="hash", telegram_id=9999)
        )
        await uow.tasks.create(Task(id=task_id, user_id=user_id, title="Old task"))
        await uow.commit()

    class _TwoWayTelegramClient(NoopTelegramClient):
        def __init__(self) -> None:
            super().__init__()
            self.offsets_seen: list[int | None] = []
            self.batches: list[list[dict[str, object]]] = []

        async def fetch_updates(
            self, *, offset: int | None = None, timeout: int = 0
        ) -> list[dict[str, object]]:
            self.offsets_seen.append(offset)
            return self.batches.pop(0) if self.batches else []

    tg_client = _TwoWayTelegramClient()
    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(id="del1", name="delete_task", arguments={"task_id": str(task_id)}),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Deleted 'Old task' via Telegram.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    tg_service = TelegramService(
        uow=uow,
        telegram_client=tg_client,
        assistant_service=AssistantService(uow=uow, ai_provider=mock_ai),
    )

    # Batch 1: User asks from phone to delete task -> prompts YES/NO confirmation
    tg_client.batches.append(
        [
            {
                "update_id": 1001,
                "message": {
                    "message_id": 1,
                    "chat": {"id": 9999},
                    "from": {"id": 9999},
                    "text": f"Delete task {task_id}",
                },
            }
        ]
    )
    poll1 = await tg_service.poll_updates_once()
    assert poll1.processed == 1
    assert tg_client.offsets_seen == [None]
    assert "YES" in tg_client.sent_messages[-1][1]

    # Batch 2: User replies YES from phone -> incremental offset=1002 & task deleted
    tg_client.batches.append(
        [
            {
                "update_id": 1002,
                "message": {
                    "message_id": 2,
                    "chat": {"id": 9999},
                    "from": {"id": 9999},
                    "text": "YES",
                },
            }
        ]
    )
    poll2 = await tg_service.poll_updates_once()
    assert poll2.processed == 1
    assert tg_client.offsets_seen == [None, 1002]
    assert "Deleted 'Old task'" in tg_client.sent_messages[-1][1]

    async with uow:
        assert await uow.tasks.get_by_id_for_user(task_id, user_id) is None

    # Internal /internal/telegram/poll requires X-Reminder-Worker-Secret
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("phase5-poll-secret-key-at-least-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        reminder_worker_secret=SecretStr("worker-secret-abc"),
    )
    app = create_app(settings)
    app.dependency_overrides[get_telegram_service] = lambda: tg_service
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        denied = await client.post("/internal/telegram/poll")
        assert denied.status_code == 403
        ok = await client.post(
            "/internal/telegram/poll",
            headers={"X-Reminder-Worker-Secret": "worker-secret-abc"},
        )
        assert ok.status_code == 200
        assert ok.json()["fetched"] == 0


@pytest.mark.asyncio
async def test_telegram_webhook_returns_503_for_error_and_retry_later() -> None:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("phase5-webhook-503-secret-at-least-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        telegram_webhook_secret=SecretStr("tg-webhook-secret-503"),
        mcp_enabled=False,
    )
    app = create_app(settings)
    uow = _FullFakeUnitOfWork()
    user_id = uuid.uuid4()
    async with uow:
        await uow.users.create(
            User(id=user_id, email="retry@example.com", password_hash="hash", telegram_id=4321)
        )
        await uow.commit()

    class _FailingAssistantService(AssistantService):
        async def handle_message(self, **kwargs: object) -> object:  # type: ignore[override]
            raise RuntimeError("transient downstream failure")

    tg_service = TelegramService(
        uow=uow,
        telegram_client=NoopTelegramClient(),
        assistant_service=_FailingAssistantService(uow=uow, ai_provider=MockAIProvider()),
    )
    app.dependency_overrides[get_telegram_service] = lambda: tg_service

    payload = {
        "update_id": 7001,
        "message": {
            "message_id": 10,
            "chat": {"id": 4321},
            "from": {"id": 4321},
            "text": "List my tasks",
        },
    }

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        first = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg-webhook-secret-503"},
            json=payload,
        )
        assert first.status_code == 503

        immediate_retry = await client.post(
            "/api/v1/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg-webhook-secret-503"},
            json=payload,
        )
        assert immediate_retry.status_code == 503


@pytest.mark.asyncio
async def test_telegram_webhook_registration_helpers() -> None:
    assert (
        build_webhook_url("https://demo.trycloudflare.com/")
        == "https://demo.trycloudflare.com/api/v1/telegram/webhook"
    )
    with pytest.raises(ValidationError, match="https://"):
        build_webhook_url("http://insecure.example.com")

    requests_seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(str(request.url))
        return httpx.Response(200, json={"ok": True, "result": True})

    transport = httpx.MockTransport(handler)
    set_res = await set_telegram_webhook(
        bot_token="bot-token",
        public_base_url="https://demo.trycloudflare.com",
        secret_token="webhook-secret",
        transport=transport,
    )
    info_res = await get_telegram_webhook_info(bot_token="bot-token", transport=transport)
    del_res = await delete_telegram_webhook(bot_token="bot-token", transport=transport)

    assert set_res["ok"] is True
    assert info_res["ok"] is True
    assert del_res["ok"] is True
    assert any(u.endswith("/setWebhook") for u in requests_seen)
    assert any(u.endswith("/getWebhookInfo") for u in requests_seen)
    assert any(u.endswith("/deleteWebhook") for u in requests_seen)


@pytest.mark.asyncio
async def test_telegram_tunnel_auto_sync_helpers() -> None:
    assert (
        extract_quick_tunnel_url({"hostname": "demo-one.trycloudflare.com"})
        == "https://demo-one.trycloudflare.com"
    )
    assert (
        extract_quick_tunnel_url({"hostname": "https://demo-two.trycloudflare.com/"})
        == "https://demo-two.trycloudflare.com"
    )
    assert extract_quick_tunnel_url({"hostname": ""}) is None
    assert extract_quick_tunnel_url(None) is None

    # Fallback to /metrics when /quicktunnel returns 404
    def metrics_only_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/quicktunnel":
            return httpx.Response(404)
        return httpx.Response(
            200,
            text=(
                "cloudflared_tunnel_user_hostnames_counts"
                '{userHostname="https://from-metrics.trycloudflare.com"} 1\n'
            ),
        )

    assert (
        await fetch_tunnel_public_url(
            metrics_url="http://telegram-tunnel:20241",
            transport=httpx.MockTransport(metrics_only_handler),
        )
        == "https://from-metrics.trycloudflare.com"
    )

    current_host = "first-tunnel.trycloudflare.com"
    registered_urls: list[str] = []

    def tunnel_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/quicktunnel":
            return httpx.Response(200, json={"hostname": current_host})
        return httpx.Response(404)

    def telegram_handler(request: httpx.Request) -> httpx.Response:
        import json as _json

        payload = _json.loads(request.content.decode("utf-8"))
        registered_urls.append(str(payload["url"]))
        return httpx.Response(200, json={"ok": True, "result": True})

    tunnel_transport = httpx.MockTransport(tunnel_handler)
    tg_transport = httpx.MockTransport(telegram_handler)

    # First sync registers webhook
    synced_1 = await sync_telegram_tunnel_webhook_once(
        metrics_url="http://telegram-tunnel:20241",
        bot_token="bot-token",
        webhook_secret="webhook-secret",
        last_synced_url=None,
        tunnel_transport=tunnel_transport,
        telegram_transport=tg_transport,
    )
    assert synced_1 == "https://first-tunnel.trycloudflare.com"
    assert registered_urls == ["https://first-tunnel.trycloudflare.com/api/v1/telegram/webhook"]

    # Same URL does not trigger redundant setWebhook calls
    synced_2 = await sync_telegram_tunnel_webhook_once(
        metrics_url="http://telegram-tunnel:20241",
        bot_token="bot-token",
        webhook_secret="webhook-secret",
        last_synced_url=synced_1,
        tunnel_transport=tunnel_transport,
        telegram_transport=tg_transport,
    )
    assert synced_2 == "https://first-tunnel.trycloudflare.com"
    assert len(registered_urls) == 1

    # Rotating tunnel URL triggers a fresh setWebhook registration
    current_host = "second-tunnel.trycloudflare.com"
    synced_3 = await sync_telegram_tunnel_webhook_once(
        metrics_url="http://telegram-tunnel:20241",
        bot_token="bot-token",
        webhook_secret="webhook-secret",
        last_synced_url=synced_2,
        tunnel_transport=tunnel_transport,
        telegram_transport=tg_transport,
    )
    assert synced_3 == "https://second-tunnel.trycloudflare.com"
    assert registered_urls[-1] == "https://second-tunnel.trycloudflare.com/api/v1/telegram/webhook"

    # Telegram 400 description is surfaced in TelegramDeliveryError
    def failing_telegram_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "ok": False,
                "error_code": 400,
                "description": "Bad Request: failed to resolve host",
            },
        )

    with pytest.raises(TelegramDeliveryError, match="failed to resolve host"):
        await sync_telegram_tunnel_webhook_once(
            metrics_url="http://telegram-tunnel:20241",
            bot_token="bot-token",
            webhook_secret="webhook-secret",
            last_synced_url=None,
            tunnel_transport=tunnel_transport,
            telegram_transport=httpx.MockTransport(failing_telegram_handler),
        )

    # Pre-health check skips calling Telegram setWebhook until public /health/live is 200
    tg_calls_during_wait = 0

    def counting_telegram_handler(request: httpx.Request) -> httpx.Response:
        nonlocal tg_calls_during_wait
        tg_calls_during_wait += 1
        return httpx.Response(200, json={"ok": True, "result": True})

    pending_result = await sync_telegram_tunnel_webhook_once(
        metrics_url="http://telegram-tunnel:20241",
        bot_token="bot-token",
        webhook_secret="webhook-secret",
        last_synced_url=None,
        verify_public_health=True,
        tunnel_transport=tunnel_transport,
        public_health_transport=httpx.MockTransport(lambda _req: httpx.Response(530)),
        telegram_transport=httpx.MockTransport(counting_telegram_handler),
    )
    assert pending_result is None
    assert tg_calls_during_wait == 0

    ready_result = await sync_telegram_tunnel_webhook_once(
        metrics_url="http://telegram-tunnel:20241",
        bot_token="bot-token",
        webhook_secret="webhook-secret",
        last_synced_url=None,
        verify_public_health=True,
        tunnel_transport=tunnel_transport,
        public_health_transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, json={"status": "live"})
        ),
        telegram_transport=httpx.MockTransport(counting_telegram_handler),
    )
    assert ready_result == "https://second-tunnel.trycloudflare.com"
    assert tg_calls_during_wait == 1
