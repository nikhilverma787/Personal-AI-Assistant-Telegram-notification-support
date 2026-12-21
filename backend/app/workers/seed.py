"""Idempotent development seed script for populating demo users, tasks, reminders, and memories."""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.application.interfaces.repositories import UnitOfWork
from app.core.config import Settings, get_settings
from app.core.exceptions import ValidationError
from app.core.security import hash_password
from app.domain.memory.entities import Memory
from app.domain.reminders.entities import Reminder
from app.domain.tasks.entities import Task, TaskPriority, TaskStatus
from app.domain.users.entities import User
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork

DEMO_PRIMARY_EMAIL = "nikhil@example.com"
DEMO_PRIMARY_PASSWORD = "DemoPassword123!"
DEMO_SECONDARY_EMAIL = "alice@example.com"
DEMO_SECONDARY_PASSWORD = "AlicePassword123!"


@dataclass(frozen=True, slots=True)
class SeedResult:
    """Summary of seeded records created during an invocation."""

    users_created: int
    tasks_created: int
    reminders_created: int
    memories_created: int


async def seed_demo_data(*, uow: UnitOfWork, settings: Settings) -> SeedResult:
    """Populate idempotent sample data in development/test environments only."""
    if settings.app_env not in {"development", "test"}:
        raise ValidationError("Seed script may only run in 'development' or 'test' environments.")

    now = datetime.now(tz=UTC)
    users_created = 0
    tasks_created = 0
    reminders_created = 0
    memories_created = 0

    async with uow:
        primary = await uow.users.get_by_email(DEMO_PRIMARY_EMAIL)
        if primary is None:
            primary = await uow.users.create(
                User(
                    id=uuid.uuid4(),
                    email=DEMO_PRIMARY_EMAIL,
                    password_hash=hash_password(DEMO_PRIMARY_PASSWORD),
                    display_name="Nikhil Verma",
                    timezone="Asia/Kolkata",
                )
            )
            users_created += 1

        secondary = await uow.users.get_by_email(DEMO_SECONDARY_EMAIL)
        if secondary is None:
            secondary = await uow.users.create(
                User(
                    id=uuid.uuid4(),
                    email=DEMO_SECONDARY_EMAIL,
                    password_hash=hash_password(DEMO_SECONDARY_PASSWORD),
                    display_name="Alice",
                    timezone="UTC",
                )
            )
            users_created += 1

        existing_tasks = await uow.tasks.list_for_user(primary.id, limit=1)
        if not existing_tasks:
            sample_tasks = [
                Task(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Connect Telegram bot and verify /link flow",
                    description="Link @nikhil_pa7879_bot from Settings page.",
                    status=TaskStatus.IN_PROGRESS,
                    priority=TaskPriority.URGENT,
                    due_at=now + timedelta(hours=3),
                ),
                Task(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Review Personal AI Assistant architecture docs",
                    description="Check Clean Architecture boundaries and MCP tool contracts.",
                    status=TaskStatus.PENDING,
                    priority=TaskPriority.HIGH,
                    due_at=now + timedelta(days=1),
                ),
                Task(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Test Gemini natural-language task creation in Assistant Chat",
                    description="Try creating and completing a task via natural language.",
                    status=TaskStatus.PENDING,
                    priority=TaskPriority.MEDIUM,
                    due_at=now + timedelta(days=2),
                ),
                Task(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Plan weekend reading list",
                    description="Organise technical articles and notes.",
                    status=TaskStatus.PENDING,
                    priority=TaskPriority.LOW,
                ),
                Task(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Bootstrap Docker Compose stack",
                    description="PostgreSQL, backend, frontend, and reminder scheduler running.",
                    status=TaskStatus.COMPLETED,
                    priority=TaskPriority.HIGH,
                    completed_at=now - timedelta(hours=1),
                ),
            ]
            for task in sample_tasks:
                await uow.tasks.create(task)
            tasks_created += len(sample_tasks)

        existing_reminders = await uow.reminders.list_for_user(primary.id, limit=1)
        if not existing_reminders:
            sample_reminders = [
                Reminder(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Check Telegram notification delivery",
                    scheduled_at=now + timedelta(minutes=15),
                ),
                Reminder(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Daily task triage & review",
                    scheduled_at=now + timedelta(hours=4),
                ),
                Reminder(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    title="Weekly sprint summary",
                    scheduled_at=now + timedelta(days=1),
                ),
            ]
            for reminder in sample_reminders:
                await uow.reminders.create(reminder)
            reminders_created += len(sample_reminders)

        existing_memories = await uow.memories.search_for_user(primary.id, limit=1)
        if not existing_memories:
            sample_memories = [
                Memory(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    category="preference",
                    content="Prefer concise bullet-point task summaries.",
                    consent_metadata={"consented": True, "source": "dev_seed"},
                ),
                Memory(
                    id=uuid.uuid4(),
                    user_id=primary.id,
                    category="schedule",
                    content="Deep focus block is 09:00 to 11:30 IST on weekdays.",
                    consent_metadata={"consented": True, "source": "dev_seed"},
                ),
            ]
            for memory in sample_memories:
                await uow.memories.create(memory)
            memories_created += len(sample_memories)

        # Seed one isolated task for secondary user to facilitate isolation testing
        if not await uow.tasks.list_for_user(secondary.id, limit=1):
            await uow.tasks.create(
                Task(
                    id=uuid.uuid4(),
                    user_id=secondary.id,
                    title="Alice private task (isolated)",
                    priority=TaskPriority.MEDIUM,
                )
            )
            tasks_created += 1

        await uow.commit()

    return SeedResult(
        users_created=users_created,
        tasks_created=tasks_created,
        reminders_created=reminders_created,
        memories_created=memories_created,
    )


async def run_seed() -> SeedResult:
    """Connect to configured PostgreSQL database and apply demo seed data."""
    settings = get_settings()
    override_url = os.getenv("DATABASE_URL")
    if override_url:
        settings = settings.model_copy(update={"database_url": override_url})
    db_manager = DatabaseManager(settings)
    try:
        uow = SqlAlchemyUnitOfWork(db_manager.session_factory)
        return await seed_demo_data(uow=uow, settings=settings)
    finally:
        await db_manager.dispose()


if __name__ == "__main__":
    result = asyncio.run(run_seed())
    print(
        f"Seed complete: users={result.users_created}, "
        f"tasks={result.tasks_created}, "
        f"reminders={result.reminders_created}, "
        f"memories={result.memories_created}"
    )
