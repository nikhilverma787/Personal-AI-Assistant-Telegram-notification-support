"""Google Gemini AI provider adapter."""

from __future__ import annotations

import asyncio
import json
import time
import uuid
from collections.abc import Sequence
from typing import Any

import httpx

from app.application.interfaces.ai_provider import (
    AIResponse,
    ChatMessage,
    FinishReason,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)
from app.core.exceptions import ProviderError, ProviderRateLimitError, ProviderTimeoutError
from app.infrastructure.ai.base import (
    parse_retry_after_seconds,
    validate_model_and_capabilities,
)


class GeminiProvider:
    """Adapter communicating with the Google Gemini REST API."""

    def __init__(
        self,
        *,
        api_key: str,
        default_model: str = "gemini-2.5-flash",
        timeout_seconds: float = 20.0,
        max_retries: int = 1,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY must not be empty.")
        validate_model_and_capabilities(provider="gemini", model=default_model)
        self._api_key = api_key
        self._default_model = default_model
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "gemini"

    @property
    def default_model(self) -> str:
        """Return configured default model name."""
        return self._default_model

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition] = (),
        model: str | None = None,
    ) -> AIResponse:
        """Generate a normalised response from Gemini with bounded retries."""
        resolved_model = model or self._default_model
        validate_model_and_capabilities(provider="gemini", model=resolved_model, tools=tools)

        payload = self._build_request_payload(messages=messages, tools=tools)
        url = f"{self._base_url}/models/{resolved_model}:generateContent"

        start = time.perf_counter()
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self._timeout_seconds,
                    transport=self._transport,
                ) as client:
                    response = await client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json=payload,
                    )
            except httpx.TimeoutException as exc:
                last_error = ProviderTimeoutError(
                    "Gemini request timed out.",
                    details={"provider": "gemini", "model": resolved_model, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    "Gemini network communication failed.",
                    details={"provider": "gemini", "exception": type(exc).__name__},
                ) from exc

            if response.status_code == 429:
                retry_after = parse_retry_after_seconds(response.headers.get("Retry-After"))
                err = ProviderRateLimitError(
                    "Gemini rate limit exceeded.",
                    details={
                        "provider": "gemini",
                        "model": resolved_model,
                        "retry_after_seconds": retry_after,
                    },
                )
                if attempt < self._max_retries and (retry_after is None or retry_after <= 0.2):
                    await asyncio.sleep(retry_after or 0.05)
                    last_error = err
                    continue
                raise err

            if response.status_code >= 500:
                err_server = ProviderError(
                    f"Gemini upstream returned status {response.status_code}.",
                    details={"provider": "gemini", "status_code": response.status_code},
                )
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    last_error = err_server
                    continue
                raise err_server

            if response.status_code >= 400:
                raise ProviderError(
                    f"Gemini rejected request with status {response.status_code}.",
                    details={"provider": "gemini", "status_code": response.status_code},
                )

            latency_ms = int((time.perf_counter() - start) * 1000)
            return self._parse_response(
                data=response.json(),
                model=resolved_model,
                latency_ms=latency_ms,
            )

        raise last_error or ProviderError("Gemini request failed.")

    @staticmethod
    def _build_request_payload(
        *,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition],
    ) -> dict[str, Any]:
        system_parts: list[dict[str, str]] = []
        contents: list[dict[str, Any]] = []

        for msg in messages:
            if msg.role == "system":
                system_parts.append({"text": msg.content})
                continue
            role = "model" if msg.role == "assistant" else "user"
            parts: list[dict[str, Any]] = []
            if msg.content:
                parts.append({"text": msg.content})
            for tc in msg.tool_calls:
                parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
            if msg.role == "tool":
                parts = [
                    {
                        "functionResponse": {
                            "name": msg.name or "tool",
                            "response": {"result": msg.content},
                        }
                    }
                ]
            contents.append({"role": role, "parts": parts or [{"text": ""}]})

        body: dict[str, Any] = {"contents": contents}
        if system_parts:
            body["systemInstruction"] = {"parts": system_parts}
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": _sanitize_schema_for_gemini(tool.parameters_schema),
                        }
                        for tool in tools
                    ]
                }
            ]
        return body

    @staticmethod
    def _parse_response(
        *,
        data: dict[str, Any],
        model: str,
        latency_ms: int,
    ) -> AIResponse:
        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise ProviderError(
                "Gemini returned no completion candidates.",
                details={"provider": "gemini", "model": model},
            )

        candidate = candidates[0]
        content_obj = candidate.get("content", {})
        parts = content_obj.get("parts", [])

        text_segments: list[str] = []
        tool_calls: list[ToolCall] = []

        for part in parts:
            if not isinstance(part, dict):
                continue
            if "text" in part and isinstance(part["text"], str):
                text_segments.append(part["text"])
            if "functionCall" in part:
                fn_call = part["functionCall"]
                if not isinstance(fn_call, dict) or not isinstance(fn_call.get("name"), str):
                    raise ProviderError("Gemini returned an invalid functionCall payload.")
                raw_args = fn_call.get("args", {})
                if isinstance(raw_args, str):
                    try:
                        parsed_args = json.loads(raw_args)
                    except json.JSONDecodeError as exc:
                        raise ProviderError(
                            "Gemini returned malformed tool arguments JSON."
                        ) from exc
                elif isinstance(raw_args, dict):
                    parsed_args = raw_args
                else:
                    raise ProviderError("Gemini returned non-object tool arguments.")

                tool_calls.append(
                    ToolCall(
                        id=str(uuid.uuid4()),
                        name=fn_call["name"],
                        arguments=parsed_args,
                    )
                )

        usage_raw = data.get("usageMetadata", {})
        usage = TokenUsage(
            input_tokens=int(usage_raw.get("promptTokenCount", 0)),
            output_tokens=int(usage_raw.get("candidatesTokenCount", 0)),
            total_tokens=int(usage_raw.get("totalTokenCount", 0)),
        )

        raw_finish = str(candidate.get("finishReason", "STOP")).upper()
        finish_reason: FinishReason = "tool_calls" if tool_calls else "stop"
        if raw_finish == "MAX_TOKENS":
            finish_reason = "length"

        return AIResponse(
            content="\n".join(text_segments).strip(),
            tool_calls=tuple(tool_calls),
            usage=usage,
            finish_reason=finish_reason,
            provider="gemini",
            model=model,
            latency_ms=latency_ms,
        )


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert Pydantic JSON Schema into Gemini OpenAPI-compatible parameter schema."""
    defs = schema.get("$defs") or {}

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
                    result["nullable"] = True
                return result
            return resolved_choice

        allowed_keys = (
            "type",
            "description",
            "enum",
            "properties",
            "required",
            "items",
            "nullable",
        )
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
