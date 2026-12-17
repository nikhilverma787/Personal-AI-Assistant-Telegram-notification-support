"""AI provider factory and configuration validation."""

from __future__ import annotations

from app.application.interfaces.ai_provider import AIProvider
from app.core.config import Settings
from app.core.exceptions import ValidationError
from app.infrastructure.ai.base import validate_model_and_capabilities
from app.infrastructure.ai.gemini import GeminiProvider
from app.infrastructure.ai.groq import GroqProvider
from app.infrastructure.ai.mock import MockAIProvider


def create_ai_provider(settings: Settings) -> AIProvider:
    """Validate provider configuration and instantiate the selected AIProvider."""
    provider = settings.ai_provider
    model = settings.ai_model.strip()

    if not model:
        raise ValidationError("AI_MODEL must be configured.")

    validate_model_and_capabilities(provider=provider, model=model)

    if provider == "gemini":
        key = settings.gemini_api_key.get_secret_value().strip() if settings.gemini_api_key else ""
        if not key:
            raise ValidationError(
                "GEMINI_API_KEY is required when AI_PROVIDER=gemini. "
                "Never silently falling back to another provider."
            )
        return GeminiProvider(
            api_key=key,
            default_model=model,
            timeout_seconds=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
        )

    if provider == "groq":
        key = settings.groq_api_key.get_secret_value().strip() if settings.groq_api_key else ""
        if not key:
            raise ValidationError(
                "GROQ_API_KEY is required when AI_PROVIDER=groq. "
                "Never silently falling back to another provider."
            )
        return GroqProvider(
            api_key=key,
            default_model=model,
            timeout_seconds=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
        )

    if provider == "mock":
        return MockAIProvider(default_model=model)

    raise ValidationError(f"Unsupported AI_PROVIDER: '{provider}'.")
