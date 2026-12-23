"""Idempotent development seed script creating the single test user."""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass

from app.application.interfaces.repositories import UnitOfWork
from app.core.config import Settings, get_settings
from app.core.exceptions import ValidationError
from app.core.security import hash_password
from app.domain.users.entities import User
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork

DEMO_PRIMARY_EMAIL = "nikhil@example.com"
DEMO_PRIMARY_PASSWORD = "DemoPassword123!"


@dataclass(frozen=True, slots=True)
class SeedResult:
    """Summary of seeded records created during an invocation."""

    users_created: int


async def seed_demo_data(*, uow: UnitOfWork, settings: Settings) -> SeedResult:
    """Create the single test user in development/test environments only."""
    if settings.app_env not in {"development", "test"}:
        raise ValidationError("Seed script may only run in 'development' or 'test' environments.")

    users_created = 0

    async with uow:
        primary = await uow.users.get_by_email(DEMO_PRIMARY_EMAIL)
        if primary is None:
            await uow.users.create(
                User(
                    id=uuid.uuid4(),
                    email=DEMO_PRIMARY_EMAIL,
                    password_hash=hash_password(DEMO_PRIMARY_PASSWORD),
                    display_name="Nikhil Verma",
                    timezone="Asia/Kolkata",
                )
            )
            users_created += 1

        await uow.commit()

    return SeedResult(users_created=users_created)


async def run_seed() -> SeedResult:
    """Connect to configured PostgreSQL database and create the test user."""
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
    print(f"Seed complete: users={result.users_created}")
