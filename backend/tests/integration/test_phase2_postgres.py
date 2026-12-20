"""PostgreSQL integration tests for Phase 2 migrations, constraints, repositories, and isolation."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.domain.conversations.entities import Channel, Message, MessageRole
from app.domain.memory.entities import Memory
from app.domain.reminders.entities import Reminder, ReminderDelivery
from app.domain.tasks.entities import Task, TaskPriority, TaskStatus
from app.domain.users.entities import User
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork
from app.main import create_app

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Set RUN_POSTGRES_INTEGRATION=1 with a running PostgreSQL instance to run.",
)

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _integration_settings() -> Settings:
    db_url = os.getenv(
        "DATABASE_TEST_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test",
    )
    return Settings(
        app_env="test",
        secret_key=SecretStr("phase2-postgres-integration-secret-key-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        database_url=db_url,
        database_test_url=db_url,
    )


def _run_alembic(*args: str, db_url: str) -> None:
    env = dict(os.environ)
    env["DATABASE_URL"] = db_url
    alembic_bin = str(Path(sys.executable).parent / "alembic")
    subprocess.run(
        [alembic_bin, *args],
        cwd=str(BACKEND_ROOT),
        env=env,
        check=True,
    )


@pytest.mark.asyncio
async def test_alembic_upgrade_downgrade_and_repositories() -> None:
    settings = _integration_settings()
    _run_alembic("downgrade", "base", db_url=settings.database_url)
    _run_alembic("upgrade", "head", db_url=settings.database_url)

    db_manager = DatabaseManager(settings)
    try:
        uow = SqlAlchemyUnitOfWork(db_manager.session_factory)
        alice_id = uuid.uuid4()
        bob_id = uuid.uuid4()

        async with uow:
            await uow.users.create(
                User(
                    id=alice_id,
                    email="alice.pg@example.com",
                    password_hash="hashed",
                    display_name="Alice",
                    timezone="UTC",
                )
            )
            await uow.users.create(
                User(
                    id=bob_id,
                    email="bob.pg@example.com",
                    password_hash="hashed",
                    display_name="Bob",
                    timezone="UTC",
                )
            )
            await uow.commit()

        # Verify unique email constraint and transaction rollback
        with pytest.raises(IntegrityError):
            async with uow:
                await uow.users.create(
                    User(
                        id=uuid.uuid4(),
                        email="alice.pg@example.com",
                        password_hash="hashed",
                    )
                )
                await uow.commit()

        # Verify UTC timestamp persistence and task/reminder/memory user isolation
        ist = timezone(timedelta(hours=5, minutes=30))
        scheduled_ist = datetime(2026, 12, 25, 14, 0, tzinfo=ist)
        task_id = uuid.uuid4()
        rem_id = uuid.uuid4()

        async with uow:
            await uow.tasks.create(
                Task(
                    id=task_id,
                    user_id=alice_id,
                    title="Postgres verified task",
                    priority=TaskPriority.HIGH,
                )
            )
            await uow.reminders.create(
                Reminder(
                    id=rem_id,
                    user_id=alice_id,
                    task_id=task_id,
                    title="Postgres verified reminder",
                    scheduled_at=scheduled_ist,
                )
            )
            await uow.memories.create(
                Memory(
                    id=uuid.uuid4(),
                    user_id=alice_id,
                    category="preference",
                    content="Likes concise daily briefings",
                    consent_metadata={"consented": True},
                )
            )
            await uow.commit()

        async with uow:
            fetched_rem = await uow.reminders.get_by_id_for_user(rem_id, alice_id)
            assert fetched_rem is not None
            assert fetched_rem.scheduled_at.astimezone(UTC).hour == 8
            assert fetched_rem.scheduled_at.astimezone(UTC).minute == 30

            # Bob cannot access Alice's records
            assert await uow.tasks.get_by_id_for_user(task_id, bob_id) is None
            assert await uow.reminders.get_by_id_for_user(rem_id, bob_id) is None
            assert await uow.memories.search_for_user(bob_id, query="briefings") == []

            # Verify idempotency key uniqueness on reminder_deliveries
            first = await uow.reminders.record_delivery_attempt(
                reminder=fetched_rem,
                delivery=ReminderDelivery(
                    id=uuid.uuid4(),
                    reminder_id=rem_id,
                    idempotency_key="rem-key-1",
                    status="delivered",
                ),
            )
            duplicate = await uow.reminders.record_delivery_attempt(
                reminder=fetched_rem,
                delivery=ReminderDelivery(
                    id=uuid.uuid4(),
                    reminder_id=rem_id,
                    idempotency_key="rem-key-1",
                    status="delivered",
                ),
            )
            assert first is True
            assert duplicate is False
            await uow.commit()

        # Verify API end-to-end persistence & user isolation via HTTP
        app = create_app(settings=settings)
        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app, raise_app_exceptions=False)
            async with AsyncClient(transport=transport, base_url="http://testserver") as client:
                reg_a = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "api.alice@example.com",
                        "password": "Password123!",
                        "timezone": "UTC",
                    },
                )
                assert reg_a.status_code == 201
                token_a = reg_a.json()["access_token"]

                reg_b = await client.post(
                    "/api/v1/auth/register",
                    json={
                        "email": "api.bob@example.com",
                        "password": "Password123!",
                        "timezone": "UTC",
                    },
                )
                assert reg_b.status_code == 201
                token_b = reg_b.json()["access_token"]

                created_task = await client.post(
                    "/api/v1/tasks",
                    headers={"Authorization": f"Bearer {token_a}"},
                    json={"title": "API Persisted Task", "priority": "urgent"},
                )
                assert created_task.status_code == 201
                api_task_id = created_task.json()["id"]

                cross_user_resp = await client.get(
                    f"/api/v1/tasks/{api_task_id}",
                    headers={"Authorization": f"Bearer {token_b}"},
                )
                assert cross_user_resp.status_code == 404

                complete_resp = await client.post(
                    f"/api/v1/tasks/{api_task_id}/complete",
                    headers={"Authorization": f"Bearer {token_a}"},
                )
                assert complete_resp.status_code == 200
                assert complete_resp.json()["status"] == TaskStatus.COMPLETED.value

        # Verify recent conversation message ordering (latest N in chronological order)
        async with uow:
            conv = await uow.conversations.get_or_create_for_channel(
                user_id=alice_id,
                channel=Channel.WEB,
            )
            base_ts = datetime.now(tz=UTC)
            for idx in range(5):
                await uow.conversations.add_message(
                    Message(
                        id=uuid.uuid4(),
                        conversation_id=conv.id,
                        role=MessageRole.USER,
                        content=f"Message {idx}",
                        created_at=base_ts + timedelta(seconds=idx),
                    )
                )
            await uow.commit()

        async with uow:
            latest = await uow.conversations.list_messages(conv.id, alice_id, limit=2)
            assert [m.content for m in latest] == ["Message 3", "Message 4"]

        # Verify PostgreSQL table existence directly
        async with db_manager.engine.connect() as conn:
            tbl_count = await conn.scalar(
                text("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
            )
            assert tbl_count is not None and tbl_count >= 9
    finally:
        await db_manager.dispose()
