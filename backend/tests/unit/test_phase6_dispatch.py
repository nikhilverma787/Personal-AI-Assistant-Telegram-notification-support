"""Unit tests for Phase 6 reminder dispatch worker, retries, idempotency, and auth."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.application.services.reminder_dispatch_service import (
    DispatchRemindersService,
    format_reminder_telegram_text,
)
from app.core.config import Settings
from app.core.dependencies import get_dispatch_reminders_service
from app.core.exceptions import TelegramDeliveryError
from app.domain.reminders.entities import Reminder, ReminderDelivery, ReminderStatus
from app.domain.tasks.entities import Task
from app.domain.users.entities import User
from app.infrastructure.telegram.client import NoopTelegramClient
from app.main import create_app
from tests.unit.test_phase2_domain_and_services import _FakeUnitOfWork


class _ClaimingFakeReminderRepo:
    def __init__(self, store: dict[uuid.UUID, Reminder]) -> None:
        self._store = store
        self._delivery_keys: set[str] = set()
        self._attempt_counts: dict[uuid.UUID, int] = {}

    async def create(self, reminder: Reminder) -> Reminder:
        self._store[reminder.id] = reminder
        return reminder

    async def get_by_id_for_user(
        self, reminder_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reminder | None:
        r = self._store.get(reminder_id)
        return r if r and r.user_id == user_id else None

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Reminder]:
        return [r for r in self._store.values() if r.user_id == user_id]

    async def update(self, reminder: Reminder) -> Reminder:
        self._store[reminder.id] = reminder
        return reminder

    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        return {}

    async def claim_due_reminders(
        self,
        *,
        now: datetime,
        batch_size: int,
        stale_before: datetime,
    ) -> list[Reminder]:
        claimed: list[Reminder] = []
        for rem in self._store.values():
            if len(claimed) >= batch_size:
                break
            due = rem.scheduled_at <= now
            eligible = rem.status in {
                ReminderStatus.SCHEDULED,
                ReminderStatus.RETRYABLE_FAILURE,
            } or (
                rem.status == ReminderStatus.PROCESSING
                and rem.claimed_at is not None
                and rem.claimed_at <= stale_before
            )
            if due and eligible:
                rem.status = ReminderStatus.PROCESSING
                rem.claimed_at = now
                claimed.append(rem)
        return claimed

    async def record_delivery_attempt(
        self, *, reminder: Reminder, delivery: ReminderDelivery
    ) -> bool:
        if delivery.idempotency_key in self._delivery_keys:
            return False
        self._delivery_keys.add(delivery.idempotency_key)
        self._attempt_counts[reminder.id] = self._attempt_counts.get(reminder.id, 0) + 1
        self._store[reminder.id] = reminder
        return True

    async def count_delivery_attempts(self, reminder_id: uuid.UUID) -> int:
        return self._attempt_counts.get(reminder_id, 0)

    async def get_next_pending_scheduled_at(
        self, *, lease_timeout_seconds: int = 300
    ) -> datetime | None:
        candidates = [
            r.scheduled_at
            for r in self._store.values()
            if r.status in {ReminderStatus.SCHEDULED, ReminderStatus.RETRYABLE_FAILURE}
        ]
        candidates.extend(
            r.claimed_at + timedelta(seconds=lease_timeout_seconds)
            for r in self._store.values()
            if r.status == ReminderStatus.PROCESSING and r.claimed_at is not None
        )
        return min(candidates) if candidates else None


class _DispatchFakeUow(_FakeUnitOfWork):
    def __init__(self) -> None:
        super().__init__()
        self._shared_rem_repo = _ClaimingFakeReminderRepo(self._committed_reminders)

    async def __aenter__(self) -> _DispatchFakeUow:
        await super().__aenter__()
        self.reminders = self._shared_rem_repo  # type: ignore[assignment]
        return self


@pytest.mark.asyncio
async def test_dispatch_claims_delivers_and_prevents_duplicate_triggers() -> None:
    uow = _DispatchFakeUow()
    user_id = uuid.uuid4()
    now = datetime.now(tz=UTC)

    async with uow:
        await uow.users.create(
            User(id=user_id, email="rem@example.com", password_hash="h", telegram_id=9001)
        )
        await uow.reminders.create(
            Reminder(
                id=uuid.uuid4(),
                user_id=user_id,
                title="Take vitamins",
                scheduled_at=now - timedelta(minutes=1),
            )
        )
        await uow.commit()

    tg = NoopTelegramClient()
    svc = DispatchRemindersService(uow=uow, telegram_client=tg)

    first = await svc.dispatch_due(now=now)
    assert first.claimed == 1
    assert first.delivered == 1
    assert len(tg.sent_messages) == 1
    assert "Take vitamins" in tg.sent_messages[0][1]

    # Duplicate trigger should claim 0 and send 0
    second = await svc.dispatch_due(now=now + timedelta(seconds=5))
    assert second.claimed == 0
    assert second.delivered == 0
    assert len(tg.sent_messages) == 1


@pytest.mark.asyncio
async def test_dispatch_classifies_retryable_permanent_and_missing_telegram_link() -> None:
    uow = _DispatchFakeUow()
    now = datetime.now(tz=UTC)
    linked_uid = uuid.uuid4()
    unlinked_uid = uuid.uuid4()
    r_retry_id = uuid.uuid4()
    r_perm_id = uuid.uuid4()
    r_unlinked_id = uuid.uuid4()

    async with uow:
        await uow.users.create(
            User(id=linked_uid, email="linked@example.com", password_hash="h", telegram_id=42)
        )
        await uow.users.create(
            User(id=unlinked_uid, email="unlinked@example.com", password_hash="h")
        )
        await uow.reminders.create(
            Reminder(
                id=r_retry_id,
                user_id=linked_uid,
                title="Retryable",
                scheduled_at=now - timedelta(minutes=1),
            )
        )
        await uow.reminders.create(
            Reminder(
                id=r_perm_id,
                user_id=linked_uid,
                title="Blocked",
                scheduled_at=now - timedelta(minutes=1),
            )
        )
        await uow.reminders.create(
            Reminder(
                id=r_unlinked_id,
                user_id=unlinked_uid,
                title="Unlinked",
                scheduled_at=now - timedelta(minutes=1),
            )
        )
        await uow.commit()

    class _FailingTelegramClient:
        async def send_message(self, *, chat_id: int, text: str) -> None:
            if "Retryable" in text:
                raise TelegramDeliveryError(
                    "Rate limited",
                    details={"retryable": True, "error_code": "telegram_rate_limit"},
                )
            raise TelegramDeliveryError(
                "Blocked",
                details={"retryable": False, "error_code": "telegram_http_403"},
            )

        async def fetch_updates(
            self, *, offset: int | None = None, timeout: int = 0
        ) -> list[dict[str, object]]:
            return []

    svc = DispatchRemindersService(
        uow=uow,
        telegram_client=_FailingTelegramClient(),
        retry_backoff_seconds=30,
    )
    res = await svc.dispatch_due(now=now)
    assert res.claimed == 3
    assert res.retryable_failures == 1
    assert res.permanent_failures == 2

    async with uow:
        r_retry = await uow.reminders.get_by_id_for_user(r_retry_id, linked_uid)
        r_perm = await uow.reminders.get_by_id_for_user(r_perm_id, linked_uid)
        r_unlinked = await uow.reminders.get_by_id_for_user(r_unlinked_id, unlinked_uid)

    assert r_retry is not None and r_retry.status == ReminderStatus.RETRYABLE_FAILURE
    assert r_retry.scheduled_at == now + timedelta(seconds=30)
    assert r_perm is not None and r_perm.status == ReminderStatus.PERMANENT_FAILURE
    assert r_unlinked is not None and r_unlinked.status == ReminderStatus.PERMANENT_FAILURE


@pytest.mark.asyncio
async def test_internal_dispatch_endpoint_requires_worker_secret() -> None:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("phase6-secret-key-that-is-at-least-32-characters"),
        ai_provider="mock",
        ai_model="mock-model",
        reminder_worker_secret=SecretStr("cron-worker-secret-abc"),
        mcp_enabled=False,
    )
    app = create_app(settings=settings)
    uow = _DispatchFakeUow()
    app.dependency_overrides[get_dispatch_reminders_service] = lambda: DispatchRemindersService(
        uow=uow, telegram_client=NoopTelegramClient()
    )

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            denied = await client.post(
                "/internal/reminders/dispatch",
                headers={"X-Reminder-Worker-Secret": "wrong"},
            )
            assert denied.status_code == 403

            allowed = await client.post(
                "/internal/reminders/dispatch",
                headers={"X-Reminder-Worker-Secret": "cron-worker-secret-abc"},
            )
            assert allowed.status_code == 200
            assert allowed.json()["claimed"] == 0


@pytest.mark.asyncio
async def test_dispatch_transitions_to_permanent_failure_after_max_attempts() -> None:
    uow = _DispatchFakeUow()
    uid = uuid.uuid4()
    rem_id = uuid.uuid4()
    now = datetime.now(tz=UTC)

    async with uow:
        await uow.users.create(
            User(id=uid, email="maxretry@example.com", password_hash="h", telegram_id=101)
        )
        await uow.reminders.create(
            Reminder(
                id=rem_id,
                user_id=uid,
                title="Flaky Telegram",
                scheduled_at=now - timedelta(minutes=1),
            )
        )
        await uow.commit()

    class _AlwaysTransientErrorClient:
        async def send_message(self, *, chat_id: int, text: str) -> None:
            raise TelegramDeliveryError(
                "Temporary 503",
                details={"retryable": True, "error_code": "telegram_http_503"},
            )

        async def fetch_updates(
            self, *, offset: int | None = None, timeout: int = 0
        ) -> list[dict[str, object]]:
            return []

    svc = DispatchRemindersService(
        uow=uow,
        telegram_client=_AlwaysTransientErrorClient(),
        retry_backoff_seconds=10,
        max_delivery_attempts=2,
    )

    first = await svc.dispatch_due(now=now)
    assert first.retryable_failures == 1
    assert first.permanent_failures == 0

    second = await svc.dispatch_due(now=now + timedelta(seconds=15))
    assert second.retryable_failures == 0
    assert second.permanent_failures == 1

    async with uow:
        rem = await uow.reminders.get_by_id_for_user(rem_id, uid)
    assert rem is not None and rem.status == ReminderStatus.PERMANENT_FAILURE


def test_format_reminder_telegram_text_converts_timezone_and_handles_invalid_tz() -> None:
    scheduled = datetime(2026, 12, 17, 9, 13, tzinfo=UTC)
    reminder = Reminder(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Check Telegram notification",
        scheduled_at=scheduled,
    )

    ist_text = format_reminder_telegram_text(
        reminder=reminder,
        user_timezone="Asia/Kolkata",
        linked_task_title="Verify deployment",
    )
    assert "⏰ Reminder: Check Telegram notification" in ist_text
    assert "02:43 PM (Asia/Kolkata)" in ist_text
    assert "📌 Task: Verify deployment" in ist_text

    fallback_text = format_reminder_telegram_text(
        reminder=reminder,
        user_timezone="Invalid/Zone",
    )
    assert "09:13 AM (UTC)" in fallback_text
    assert "📌 Task:" not in fallback_text


@pytest.mark.asyncio
async def test_dispatch_includes_user_timezone_and_linked_task_title_in_telegram() -> None:
    uow = _DispatchFakeUow()
    uid = uuid.uuid4()
    tid = uuid.uuid4()
    scheduled = datetime(2026, 12, 17, 9, 13, tzinfo=UTC)

    async with uow:
        await uow.users.create(
            User(
                id=uid,
                email="ist@example.com",
                password_hash="h",
                timezone="Asia/Kolkata",
                telegram_id=8888,
            )
        )
        await uow.tasks.create(Task(id=tid, user_id=uid, title="Send mail to HR"))
        await uow.reminders.create(
            Reminder(
                id=uuid.uuid4(),
                user_id=uid,
                task_id=tid,
                title="Send mail to HR",
                scheduled_at=scheduled,
            )
        )
        await uow.commit()

    tg = NoopTelegramClient()
    svc = DispatchRemindersService(uow=uow, telegram_client=tg)
    res = await svc.dispatch_due(now=scheduled + timedelta(seconds=5))

    assert res.delivered == 1
    assert len(tg.sent_messages) == 1
    chat_id, body = tg.sent_messages[0]
    assert chat_id == 8888
    assert "⏰ Reminder: Send mail to HR" in body
    assert "02:43 PM (Asia/Kolkata)" in body
    assert "📌 Task: Send mail to HR" in body
