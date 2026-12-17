"""PostgreSQL integration tests for Phase 1 database readiness."""

from __future__ import annotations

import os

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


@pytest.mark.asyncio
@pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="Set RUN_POSTGRES_INTEGRATION=1 with a running PostgreSQL instance to run.",
)
async def test_health_ready_against_real_postgresql() -> None:
    db_url = os.getenv(
        "DATABASE_TEST_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test",
    )
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("integration-test-secret-key-at-least-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        database_url=db_url,
        database_test_url=db_url,
    )
    app = create_app(settings=settings)

    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok"},
    }
