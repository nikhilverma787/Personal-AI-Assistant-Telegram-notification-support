"""Shared AI provider model allowlist, capability checks, and retry helpers."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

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


def extract_upstream_error_detail(response: httpx.Response) -> str:
    """Extract a concise non-secret error message from an upstream provider HTTP error."""
    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return text[:300] if text else ""
    if isinstance(payload, dict):
        err = payload.get("error")
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])[:300]
        if payload.get("message"):
            return str(payload["message"])[:300]
    return ""


def sanitize_tool_schema(
    schema: dict[str, Any],
    *,
    use_nullable: bool = True,
) -> dict[str, Any]:
    """Resolve $defs/$ref and simplify Pydantic JSON Schema for LLM tool-calling APIs."""
    defs = schema.get("$defs") or {}
    allowed_keys = (
        ("type", "description", "enum", "properties", "required", "items", "nullable")
        if use_nullable
        else ("type", "description", "enum", "properties", "required", "items")
    )

    def _resolve(node: Any) -> Any:
        if not isinstance(node, dict):
            return node

        if "$ref" in node:
            ref_name = str(node["$ref"]).rsplit("/", 1)[-1]
            resolved = defs.get(ref_name, {})
            merged = {**resolved, **{k: v for k, v in node.items() if k != "$ref"}}
            return _resolve(merged)

        if "anyOf" in node and isinstance(node["anyOf"], list):
            non_null = [
                opt
                for opt in node["anyOf"]
                if not (isinstance(opt, dict) and opt.get("type") == "null")
            ]
            chosen = non_null[0] if non_null else {"type": "string"}
            resolved_choice = _resolve(chosen)
            if isinstance(resolved_choice, dict):
                result = dict(resolved_choice)
                if "description" in node and "description" not in result:
                    result["description"] = node["description"]
                if len(non_null) < len(node["anyOf"]):
                    if use_nullable:
                        result["nullable"] = True
                    elif isinstance(result.get("type"), str):
                        result["type"] = [result["type"], "null"]
                    elif "enum" in result:
                        return {"anyOf": [result, {"type": "null"}]}
                return result
            return resolved_choice

        cleaned: dict[str, Any] = {}
        for key in allowed_keys:
            if key not in node:
                continue
            val = node[key]
            if key == "properties" and isinstance(val, dict):
                cleaned["properties"] = {prop_k: _resolve(prop_v) for prop_k, prop_v in val.items()}
            elif key == "items" and isinstance(val, dict):
                cleaned["items"] = _resolve(val)
            else:
                cleaned[key] = val

        if "type" not in cleaned and "properties" in cleaned:
            cleaned["type"] = "object"
        return cleaned

    resolved_root = _resolve(schema)
    return resolved_root if isinstance(resolved_root, dict) else {"type": "object"}
