"""Pytest configuration and shared fixtures for backend tests."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide deterministic test settings without external secret dependencies."""
    return Settings(
        app_env="test",
        app_name="personal-ai-assistant-test",
        secret_key=SecretStr("test-secret-key-that-is-at-least-32-characters"),
        log_level="INFO",
        ai_provider="mock",
        ai_model="mock-model",
        gemini_api_key=SecretStr("super-secret-gemini-key-12345"),
        groq_api_key=SecretStr("super-secret-groq-key-67890"),
        database_url="postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test",
        database_test_url="postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test",
        cors_origins="http://localhost:5173",
        mcp_enabled=False,
    )


@pytest.fixture
def app_instance(test_settings: Settings) -> FastAPI:
    """Build a FastAPI application instance configured for testing."""
    return create_app(settings=test_settings)


@pytest.fixture
async def async_client(app_instance: FastAPI) -> AsyncIterator[AsyncClient]:
    """Provide an async HTTP client wired directly to the FastAPI ASGI app."""
    async with app_instance.router.lifespan_context(app_instance):
        transport = ASGITransport(app=app_instance, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            yield client
