"""Groq AI provider adapter."""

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
    extract_upstream_error_detail,
    parse_retry_after_seconds,
    sanitize_tool_schema,
    validate_model_and_capabilities,
)


class GroqProvider:
    """Adapter communicating with Groq's OpenAI-compatible chat completions API."""

    def __init__(
        self,
        *,
        api_key: str,
        default_model: str = "llama-3.3-70b-versatile",
        timeout_seconds: float = 20.0,
        max_retries: int = 1,
        base_url: str = "https://api.groq.com/openai/v1",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("GROQ_API_KEY must not be empty.")
        validate_model_and_capabilities(provider="groq", model=default_model)
        self._api_key = api_key
        self._default_model = default_model
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "groq"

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
        """Generate a normalised response from Groq with bounded retries."""
        resolved_model = model or self._default_model
        validate_model_and_capabilities(provider="groq", model=resolved_model, tools=tools)

        payload = self._build_request_payload(
            model=resolved_model,
            messages=messages,
            tools=tools,
        )
        url = f"{self._base_url}/chat/completions"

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
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json=payload,
                    )
            except httpx.TimeoutException as exc:
                last_error = ProviderTimeoutError(
                    "Groq request timed out.",
                    details={"provider": "groq", "model": resolved_model, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    continue
                raise last_error from exc
            except httpx.HTTPError as exc:
                raise ProviderError(
                    "Groq network communication failed.",
                    details={"provider": "groq", "exception": type(exc).__name__},
                ) from exc

            if response.status_code == 429:
                retry_after = parse_retry_after_seconds(response.headers.get("Retry-After"))
                err = ProviderRateLimitError(
                    "Groq rate limit exceeded.",
                    details={
                        "provider": "groq",
                        "model": resolved_model,
                        "retry_after_seconds": retry_after,
                    },
                )
                if attempt < self._max_retries and (retry_after is None or retry_after <= 2.0):
                    await asyncio.sleep(retry_after if retry_after is not None else 0.05)
                    last_error = err
                    continue
                raise err

            if response.status_code >= 500:
                detail = extract_upstream_error_detail(response)
                err_server = ProviderError(
                    f"Groq upstream returned status {response.status_code}"
                    + (f": {detail}" if detail else "."),
                    details={
                        "provider": "groq",
                        "status_code": response.status_code,
                        "upstream_message": detail,
                    },
                )
                if attempt < self._max_retries:
                    await asyncio.sleep(0.05 * (attempt + 1))
                    last_error = err_server
                    continue
                raise err_server

            if response.status_code >= 400:
                detail = extract_upstream_error_detail(response)
                raise ProviderError(
                    f"Groq rejected request with status {response.status_code}"
                    + (f": {detail}" if detail else "."),
                    details={
                        "provider": "groq",
                        "status_code": response.status_code,
                        "upstream_message": detail,
                    },
                )

            latency_ms = int((time.perf_counter() - start) * 1000)
            try:
                parsed_body = response.json()
            except ValueError as exc:
                raise ProviderError(
                    "Groq returned invalid JSON response.",
                    details={"provider": "groq", "model": resolved_model},
                ) from exc
            return self._parse_response(
                data=parsed_body,
                model=resolved_model,
                latency_ms=latency_ms,
            )

        raise last_error or ProviderError("Groq request failed.")

    @staticmethod
    def _build_request_payload(
        *,
        model: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition],
    ) -> dict[str, Any]:
        serialized_messages: list[dict[str, Any]] = []
        for msg in messages:
            item: dict[str, Any] = {"role": msg.role, "content": msg.content}
            if msg.tool_call_id:
                item["tool_call_id"] = msg.tool_call_id
            if msg.name:
                item["name"] = msg.name
            if msg.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            serialized_messages.append(item)

        body: dict[str, Any] = {
            "model": model,
            "messages": serialized_messages,
        }
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": sanitize_tool_schema(
                            tool.parameters_schema, use_nullable=False
                        ),
                    },
                }
                for tool in tools
            ]
            body["tool_choice"] = "auto"
        return body

    @staticmethod
    def _parse_response(
        *,
        data: dict[str, Any],
        model: str,
        latency_ms: int,
    ) -> AIResponse:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(
                "Groq returned no completion choices.",
                details={"provider": "groq", "model": model},
            )

        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        if not isinstance(content, str):
            content = str(content)

        tool_calls: list[ToolCall] = []
        for raw_tc in message.get("tool_calls") or []:
            if not isinstance(raw_tc, dict):
                continue
            fn = raw_tc.get("function") or {}
            fn_name = fn.get("name")
            if not isinstance(fn_name, str) or not fn_name:
                raise ProviderError("Groq returned an invalid tool call name.")
            raw_args = fn.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError as exc:
                    raise ProviderError("Groq returned malformed tool arguments JSON.") from exc
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                raise ProviderError("Groq returned non-object tool arguments.")
            if not isinstance(parsed_args, dict):
                raise ProviderError("Groq tool arguments must decode to a JSON object.")

            tool_calls.append(
                ToolCall(
                    id=str(raw_tc.get("id") or uuid.uuid4()),
                    name=fn_name,
                    arguments=parsed_args,
                )
            )

        usage_raw = data.get("usage") or {}
        usage = TokenUsage(
            input_tokens=int(usage_raw.get("prompt_tokens", 0)),
            output_tokens=int(usage_raw.get("completion_tokens", 0)),
            total_tokens=int(usage_raw.get("total_tokens", 0)),
        )

        raw_finish = str(choice.get("finish_reason") or "stop").lower()
        finish_reason: FinishReason = "tool_calls" if tool_calls else "stop"
        if raw_finish == "length":
            finish_reason = "length"

        return AIResponse(
            content=content.strip(),
            tool_calls=tuple(tool_calls),
            usage=usage,
            finish_reason=finish_reason,
            provider="groq",
            model=model,
            latency_ms=latency_ms,
        )
