"""Unit tests for Phase 1 project foundation."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, SecretStr

from app.core.config import Settings, validate_startup_config
from app.core.dependencies import get_database_manager
from app.core.exceptions import (
    ConflictError,
    DatabaseError,
    PermissionDeniedError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ResourceNotFoundError,
    TelegramDeliveryError,
    ValidationError,
)
from app.core.logging import JsonLogFormatter
from app.core.security import REDACTED_VALUE, redact_mapping, redact_secrets


class _HealthyDatabaseStub:
    def __init__(self, *, healthy: bool) -> None:
        self._healthy = healthy

    async def check_health(self) -> bool:
        return self._healthy


@pytest.mark.asyncio
async def test_health_live_returns_ok_and_request_id(async_client: AsyncClient) -> None:
    response = await async_client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "personal-ai-assistant-test",
        "environment": "test",
    }
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0


@pytest.mark.asyncio
async def test_health_live_preserves_client_request_id(async_client: AsyncClient) -> None:
    response = await async_client.get(
        "/health/live",
        headers={"X-Request-ID": "trace-corr-123"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "trace-corr-123"


@pytest.mark.asyncio
async def test_health_ready_returns_200_when_database_ok(
    app_instance: FastAPI, async_client: AsyncClient
) -> None:
    app_instance.dependency_overrides[get_database_manager] = lambda: _HealthyDatabaseStub(
        healthy=True
    )

    response = await async_client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "ok"},
    }


@pytest.mark.asyncio
async def test_health_ready_returns_503_when_database_unavailable(
    app_instance: FastAPI, async_client: AsyncClient
) -> None:
    app_instance.dependency_overrides[get_database_manager] = lambda: _HealthyDatabaseStub(
        healthy=False
    )

    response = await async_client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"database": "error"},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("exc", "expected_status", "expected_code"),
    [
        (ValidationError("Invalid field"), 422, "validation_error"),
        (ResourceNotFoundError("Task not found"), 404, "resource_not_found"),
        (PermissionDeniedError("Forbidden"), 403, "permission_denied"),
        (ConflictError("Duplicate state"), 409, "conflict_error"),
        (ProviderTimeoutError("AI timed out"), 504, "provider_timeout"),
        (ProviderRateLimitError("Rate limited"), 429, "provider_rate_limit"),
        (DatabaseError("DB unavailable"), 503, "database_error"),
        (TelegramDeliveryError("Telegram error"), 502, "telegram_delivery_error"),
    ],
)
async def test_central_exception_handlers_map_application_errors(
    app_instance: FastAPI,
    exc: Exception,
    expected_status: int,
    expected_code: str,
) -> None:
    @app_instance.get("/_test/error")
    async def raise_error() -> None:
        raise exc

    async with app_instance.router.lifespan_context(app_instance):
        transport = ASGITransport(app=app_instance, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get(
                "/_test/error",
                headers={"X-Request-ID": "err-req-1"},
            )

    assert response.status_code == expected_status
    payload = response.json()
    assert payload["error"]["code"] == expected_code
    assert payload["error"]["message"] == str(exc)
    assert payload["error"]["request_id"] == "err-req-1"


@pytest.mark.asyncio
async def test_unhandled_exception_does_not_leak_internal_details(
    app_instance: FastAPI,
) -> None:
    @app_instance.get("/_test/crash")
    async def crash() -> None:
        raise RuntimeError("sensitive internal stack trace detail")

    async with app_instance.router.lifespan_context(app_instance):
        transport = ASGITransport(app=app_instance, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/_test/crash")

    assert response.status_code == 500
    payload = response.json()
    assert payload["error"]["code"] == "internal_server_error"
    assert payload["error"]["message"] == "An unexpected internal error occurred."
    assert "sensitive internal stack trace detail" not in response.text


@pytest.mark.asyncio
async def test_request_validation_error_returns_structured_422(
    app_instance: FastAPI,
) -> None:
    class SamplePayload(BaseModel):
        count: int

    @app_instance.post("/_test/validate")
    async def validate_endpoint(body: SamplePayload) -> dict[str, int]:
        return {"count": body.count}

    async with app_instance.router.lifespan_context(app_instance):
        transport = ASGITransport(app=app_instance, raise_app_exceptions=False)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post("/_test/validate", json={"count": "not-an-int"})

    assert response.status_code == 422
    payload = response.json()
    assert payload["error"]["code"] == "request_validation_error"
    assert isinstance(payload["error"]["details"]["errors"], list)


def test_settings_redaction_and_cors_parsing(test_settings: Settings) -> None:
    summary = test_settings.redacted_summary()
    assert summary["secret_key"] == REDACTED_VALUE
    assert summary["gemini_api_key"] == REDACTED_VALUE
    assert summary["groq_api_key"] == REDACTED_VALUE
    assert "postgres:postgres@" not in summary["database_url"]
    assert REDACTED_VALUE in summary["database_url"]

    multi_origin_settings = Settings(
        app_env="test",
        cors_origins="http://localhost:5173, https://app.example.com ",
    )
    assert multi_origin_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://app.example.com",
    ]

    json_origin_settings = Settings(
        app_env="test",
        cors_origins='["http://localhost:5173", "https://app.example.com"]',
    )
    assert json_origin_settings.cors_origins_list == [
        "http://localhost:5173",
        "https://app.example.com",
    ]


def test_startup_validation_rejects_weak_secret_in_production() -> None:
    prod_settings = Settings(_env_file=None, app_env="production")
    with pytest.raises(ValueError, match="SECRET_KEY"):
        validate_startup_config(prod_settings)

    valid_prod = Settings(
        _env_file=None,
        app_env="production",
        secret_key=SecretStr("a-very-strong-random-production-secret-value-123"),
        cors_origins="https://assistant.example.com",
    )
    validate_startup_config(valid_prod)


def test_settings_rejects_non_postgres_database_url() -> None:
    with pytest.raises(ValueError, match="Database URL"):
        Settings(database_url="sqlite+aiosqlite:///./local.db")


def test_json_log_formatter_redacts_secrets() -> None:
    secret = "my-super-secret-token-999"
    formatter = JsonLogFormatter(app_env="test", extra_secrets=[secret])

    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=f"Auth header Bearer abc123secret and token {secret}",
        args=(),
        exc_info=None,
    )
    record.api_key = "should-be-masked"
    record.database_url = "postgresql+asyncpg://user:pass123@db:5432/app"

    parsed: dict[str, Any] = json.loads(formatter.format(record))
    assert parsed["level"] == "INFO"
    assert parsed["app_env"] == "test"
    assert secret not in parsed["message"]
    assert "abc123secret" not in parsed["message"]
    assert parsed["context"]["api_key"] == REDACTED_VALUE
    assert "pass123" not in parsed["context"]["database_url"]


def test_security_redaction_helpers() -> None:
    raw = "Connecting with postgresql+asyncpg://postgres:mysecretpw@localhost:5432/db"
    assert "mysecretpw" not in redact_secrets(raw)

    nested = redact_mapping(
        {
            "token": "abc",
            "nested": {"password": "pw", "safe": "ok"},
            "items": [{"secret_value": "s1"}],
        }
    )
    assert nested["token"] == REDACTED_VALUE
    assert nested["nested"]["password"] == REDACTED_VALUE
    assert nested["nested"]["safe"] == "ok"
    assert nested["items"][0]["secret_value"] == REDACTED_VALUE
