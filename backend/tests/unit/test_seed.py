"""Unit tests for the idempotent development seed worker."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.workers.seed import DEMO_PRIMARY_EMAIL, DEMO_SECONDARY_EMAIL, seed_demo_data
from tests.unit.test_phase4_agent import _FullFakeUnitOfWork


@pytest.mark.asyncio
async def test_seed_demo_data_is_idempotent() -> None:
    uow = _FullFakeUnitOfWork()
    settings = Settings(
        _env_file=None,
        app_env="development",
        secret_key=SecretStr("seed-test-secret-key-at-least-32-characters"),
    )

    first = await seed_demo_data(uow=uow, settings=settings)
    assert first.users_created == 2
    assert first.tasks_created == 6
    assert first.reminders_created == 3
    assert first.memories_created == 2

    second = await seed_demo_data(uow=uow, settings=settings)
    assert second.users_created == 0
    assert second.tasks_created == 0
    assert second.reminders_created == 0
    assert second.memories_created == 0

    async with uow:
        primary = await uow.users.get_by_email(DEMO_PRIMARY_EMAIL)
        secondary = await uow.users.get_by_email(DEMO_SECONDARY_EMAIL)
        assert primary is not None
        assert secondary is not None
        assert len(await uow.tasks.list_for_user(primary.id)) == 5
        assert len(await uow.tasks.list_for_user(secondary.id)) == 1


@pytest.mark.asyncio
async def test_seed_demo_data_blocks_production_env() -> None:
    uow = _FullFakeUnitOfWork()
    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key=SecretStr("prod-secret-key-that-is-at-least-32-characters"),
        cors_origins="https://app.example.com",
    )

    with pytest.raises(ValidationError, match="development"):
        await seed_demo_data(uow=uow, settings=prod_settings)
