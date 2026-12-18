"""PostgreSQL integration tests for concurrent reminder claiming and crash recovery."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.application.services.reminder_dispatch_service import DispatchRemindersService
from app.core.config import Settings
from app.domain.reminders.entities import Reminder, ReminderStatus
from app.domain.users.entities import User
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.infrastructure.telegram.client import NoopTelegramClient

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Set RUN_POSTGRES_INTEGRATION=1 with a running PostgreSQL instance to run.",
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _settings() -> Settings:
    db_url = os.getenv(
        "DATABASE_TEST_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test",
    )
    return Settings(
        app_env="test",
        secret_key=SecretStr("phase6-postgres-integration-secret-key-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        database_url=db_url,
        database_test_url=db_url,
    )


def _upgrade_head(db_url: str) -> None:
    env = dict(os.environ)
    env["DATABASE_URL"] = db_url
    alembic_bin = str(Path(sys.executable).parent / "alembic")
    subprocess.run([alembic_bin, "upgrade", "head"], cwd=str(BACKEND_ROOT), env=env, check=True)


@pytest.mark.asyncio
async def test_concurrent_claim_skip_locked_and_stale_recovery() -> None:
    settings = _settings()
    _upgrade_head(settings.database_url)
    db_manager = DatabaseManager(settings)

    try:
        uid = uuid.uuid4()
        now = datetime.now(tz=UTC)
        stale_id = uuid.uuid4()
        due_ids = [uuid.uuid4() for _ in range(4)]

        uow_seed = SqlAlchemyUnitOfWork(db_manager.session_factory)
        async with uow_seed:
            await uow_seed.users.create(
                User(
                    id=uid,
                    email=f"worker-{uid}@example.com",
                    password_hash="h",
                    telegram_id=int(uid.int % 1_000_000_000),
                )
            )
            for idx, rid in enumerate(due_ids):
                await uow_seed.reminders.create(
                    Reminder(
                        id=rid,
                        user_id=uid,
                        title=f"Due {idx}",
                        scheduled_at=now - timedelta(minutes=5),
                    )
                )
            # Also create a stale PROCESSING reminder left over from a crashed worker
            await uow_seed.reminders.create(
                Reminder(
                    id=stale_id,
                    user_id=uid,
                    title="Stale Crashed Reminder",
                    scheduled_at=now - timedelta(minutes=15),
                    status=ReminderStatus.PROCESSING,
                    claimed_at=now - timedelta(minutes=10),
                )
            )
            await uow_seed.commit()

        # Two concurrent workers claim simultaneously with FOR UPDATE SKIP LOCKED
        async def claim_worker() -> list[uuid.UUID]:
            uow = SqlAlchemyUnitOfWork(db_manager.session_factory)
            async with uow:
                items = await uow.reminders.claim_due_reminders(
                    now=now,
                    batch_size=3,
                    stale_before=now - timedelta(minutes=5),
                )
                await asyncio.sleep(0.05)
                await uow.commit()
                return [item.id for item in items]

        claimed_a, claimed_b = await asyncio.gather(claim_worker(), claim_worker())
        assert set(claimed_a).isdisjoint(set(claimed_b))
        all_claimed = set(claimed_a) | set(claimed_b)
        assert set(due_ids).issubset(all_claimed)
        assert stale_id in all_claimed

        # Reclaim stale_before in future to dispatch cleanly end-to-end
        tg_client = NoopTelegramClient()
        dispatch_svc = DispatchRemindersService(
            uow=SqlAlchemyUnitOfWork(db_manager.session_factory),
            telegram_client=tg_client,
            lease_timeout_seconds=0,
        )
        res1 = await dispatch_svc.dispatch_due(now=now + timedelta(seconds=1))
        assert res1.delivered >= 5

        res2 = await dispatch_svc.dispatch_due(now=now + timedelta(seconds=2))
        assert res2.claimed == 0
        assert res2.delivered == 0
    finally:
        await db_manager.dispose()
