"""Shared AI provider model allowlist, capability checks, and retry helpers."""

from __future__ import annotations

from collections.abc import Sequence

from app.application.interfaces.ai_provider import ModelCapabilities, ToolDefinition
from app.core.exceptions import ValidationError

SUPPORTED_MODELS: dict[str, dict[str, ModelCapabilities]] = {
    "gemini": {
        "gemini-3.5-pro": ModelCapabilities(supports_tools=True, max_context_tokens=1_000_000),
        "gemini-3.5-flash": ModelCapabilities(supports_tools=True, max_context_tokens=1_000_000),
        "gemini-3.5-flash-lite": ModelCapabilities(
            supports_tools=True, max_context_tokens=1_000_000
        ),
        "gemini-2.5-flash": ModelCapabilities(supports_tools=True, max_context_tokens=1_000_000),
        "gemini-2.5-flash-lite": ModelCapabilities(
            supports_tools=True, max_context_tokens=1_000_000
        ),
        "gemini-2.5-pro": ModelCapabilities(supports_tools=True, max_context_tokens=1_000_000),
        "gemini-2.0-flash": ModelCapabilities(supports_tools=True, max_context_tokens=1_000_000),
        "gemini-2.0-flash-lite": ModelCapabilities(
            supports_tools=False, max_context_tokens=1_000_000
        ),
    },
    "groq": {
        "llama-3.3-70b-versatile": ModelCapabilities(
            supports_tools=True, max_context_tokens=128_000
        ),
        "llama-3.1-8b-instant": ModelCapabilities(supports_tools=True, max_context_tokens=128_000),
        "qwen-qwq-32b": ModelCapabilities(supports_tools=True, max_context_tokens=128_000),
        "gemma2-9b-it": ModelCapabilities(supports_tools=False, max_context_tokens=8_192),
    },
    "mock": {
        "mock-model": ModelCapabilities(supports_tools=True, max_context_tokens=128_000),
    },
}


def validate_model_and_capabilities(
    *,
    provider: str,
    model: str,
    tools: Sequence[ToolDefinition] = (),
) -> ModelCapabilities:
    """Ensure the requested model is allowlisted and supports requested tools."""
    provider_models = SUPPORTED_MODELS.get(provider)
    if provider_models is None:
        raise ValidationError(f"Unsupported AI provider: '{provider}'.")

    capabilities = provider_models.get(model)
    if capabilities is None:
        allowed = ", ".join(sorted(provider_models))
        raise ValidationError(
            f"Unsupported model '{model}' for provider '{provider}'. Supported models: {allowed}."
        )

    if tools and not capabilities.supports_tools:
        raise ValidationError(
            f"Model '{model}' on provider '{provider}' does not support tool calling."
        )
    return capabilities


def parse_retry_after_seconds(header_value: str | None) -> float | None:
    """Parse HTTP Retry-After header seconds if numeric."""
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
        return parsed if parsed >= 0 else None
    except ValueError:
        return None
