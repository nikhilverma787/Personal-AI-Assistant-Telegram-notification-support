"""Centralised Pydantic settings and startup configuration validation."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import REDACTED_VALUE, redact_secrets

DEFAULT_DEV_SECRET_KEY = "replace_me_with_a_secure_random_secret_at_least_32_chars"
SUPPORTED_DB_SCHEMES: tuple[str, ...] = (
    "postgresql+asyncpg://",
    "postgresql://",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "personal-ai-assistant"
    secret_key: SecretStr = Field(default=SecretStr(DEFAULT_DEV_SECRET_KEY))
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=1440, ge=5, le=43200)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # AI
    ai_provider: Literal["gemini", "groq", "mock"] = "gemini"
    ai_model: str = "gemini-2.5-flash"
    embedding_model: str = "gemini-embedding-001"
    ai_timeout_seconds: float = Field(default=20.0, gt=0.1, le=120.0)
    ai_max_retries: int = Field(default=1, ge=0, le=5)
    ai_context_token_budget: int = Field(default=6000, ge=500, le=128000)
    ai_run_token_budget: int = Field(default=12000, ge=1000, le=256000)
    agent_max_steps: int = Field(default=16, ge=4, le=40)
    agent_max_tool_rounds: int = Field(default=3, ge=1, le=8)
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai"
    database_test_url: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test"
    )
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=50)
    database_health_timeout_seconds: float = Field(default=2.0, gt=0.1, le=30.0)

    # Telegram
    telegram_bot_token: SecretStr | None = None
    telegram_webhook_secret: SecretStr | None = None
    telegram_tunnel_metrics_url: str = ""

    # Frontend
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173"

    # MCP
    mcp_enabled: bool = True
    mcp_auth_token: SecretStr | None = None

    # Reminder worker
    reminder_worker_secret: SecretStr | None = None
    reminder_batch_size: int = Field(default=50, ge=1, le=500)
    embedded_reminder_scheduler: bool = False

    # Optional document storage
    storage_provider: str = ""
    supabase_url: str = ""
    supabase_service_role_key: SecretStr | None = None

    @field_validator("database_url", "database_test_url")
    @classmethod
    def validate_database_scheme(cls, value: str) -> str:
        """Ensure PostgreSQL connection strings use the asyncpg driver."""
        stripped = value.strip()
        if not stripped.startswith(SUPPORTED_DB_SCHEMES):
            raise ValueError(
                "Database URL must start with one of: " + ", ".join(SUPPORTED_DB_SCHEMES)
            )
        if stripped.startswith("postgresql://"):
            return "postgresql+asyncpg://" + stripped.removeprefix("postgresql://")
        return stripped

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated or JSON-array CORS origins into a clean list."""
        raw = self.cors_origins.strip()
        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            except json.JSONDecodeError:
                pass
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    def secret_values_for_redaction(self) -> list[str]:
        """Return configured non-empty secret strings for log redaction."""
        candidates = [
            self.secret_key,
            self.gemini_api_key,
            self.groq_api_key,
            self.telegram_bot_token,
            self.telegram_webhook_secret,
            self.mcp_auth_token,
            self.reminder_worker_secret,
            self.supabase_service_role_key,
        ]
        return [item.get_secret_value() for item in candidates if item and item.get_secret_value()]

    def redacted_summary(self) -> dict[str, Any]:
        """Return a safe configuration summary with all secrets masked."""

        def _mask(secret: SecretStr | None) -> str:
            if secret is None or not secret.get_secret_value():
                return ""
            return REDACTED_VALUE

        return {
            "app_env": self.app_env,
            "app_name": self.app_name,
            "log_level": self.log_level,
            "secret_key": _mask(self.secret_key),
            "ai_provider": self.ai_provider,
            "ai_model": self.ai_model,
            "gemini_api_key": _mask(self.gemini_api_key),
            "groq_api_key": _mask(self.groq_api_key),
            "database_url": redact_secrets(self.database_url),
            "frontend_url": self.frontend_url,
            "cors_origins": self.cors_origins_list,
            "mcp_enabled": self.mcp_enabled,
            "mcp_auth_token": _mask(self.mcp_auth_token),
            "reminder_batch_size": self.reminder_batch_size,
            "storage_provider": self.storage_provider,
        }


def validate_startup_config(settings: Settings) -> None:
    """Validate critical configuration invariants before starting the application."""
    if settings.app_env in {"staging", "production"}:
        raw_secret = settings.secret_key.get_secret_value()
        if not raw_secret or raw_secret == DEFAULT_DEV_SECRET_KEY or len(raw_secret) < 32:
            raise ValueError(
                "SECRET_KEY must be set to a strong secret (>= 32 chars) in staging/production."
            )
        if not settings.cors_origins_list:
            raise ValueError("CORS_ORIGINS must define at least one origin in staging/production.")
        if "*" in settings.cors_origins_list:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' when credentials are enabled in "
                "staging/production."
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
