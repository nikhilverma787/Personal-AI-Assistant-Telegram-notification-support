"""Unit tests for Phase 3 AI provider abstraction, factory, and adapters."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from app.application.interfaces.ai_provider import (
    AIResponse,
    ChatMessage,
    ToolCall,
    ToolDefinition,
)
from app.core.config import Settings
from app.core.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ValidationError,
)
from app.infrastructure.ai.factory import create_ai_provider
from app.infrastructure.ai.gemini import GeminiProvider
from app.infrastructure.ai.groq import GroqProvider
from app.infrastructure.ai.mock import MockAIProvider


def _sample_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="create_task",
            description="Create a user task",
            parameters_schema={
                "type": "object",
                "properties": {"title": {"type": "string"}},
                "required": ["title"],
            },
        )
    ]


def test_provider_switching_and_missing_key_validation() -> None:
    gemini_settings = Settings(
        app_env="test",
        ai_provider="gemini",
        ai_model="gemini-2.5-flash",
        gemini_api_key=SecretStr("gem-key-123"),
    )
    provider_g = create_ai_provider(gemini_settings)
    assert provider_g.provider_name == "gemini"
    assert provider_g.default_model == "gemini-2.5-flash"

    gemini_35_settings = Settings(
        app_env="test",
        ai_provider="gemini",
        ai_model="gemini-3.5-flash-lite",
        gemini_api_key=SecretStr("gem-key-123"),
    )
    provider_g35 = create_ai_provider(gemini_35_settings)
    assert provider_g35.default_model == "gemini-3.5-flash-lite"

    groq_settings = Settings(
        app_env="test",
        ai_provider="groq",
        ai_model="llama-3.3-70b-versatile",
        groq_api_key=SecretStr("groq-key-123"),
    )
    provider_q = create_ai_provider(groq_settings)
    assert provider_q.provider_name == "groq"
    assert provider_q.default_model == "llama-3.3-70b-versatile"

    mock_settings = Settings(
        app_env="test",
        ai_provider="mock",
        ai_model="mock-model",
    )
    provider_m = create_ai_provider(mock_settings)
    assert provider_m.provider_name == "mock"

    # Missing selected key fails clearly without silent fallback
    with pytest.raises(ValidationError, match="GEMINI_API_KEY"):
        create_ai_provider(
            Settings(
                _env_file=None,
                app_env="test",
                ai_provider="gemini",
                ai_model="gemini-2.5-flash",
                groq_api_key=SecretStr("groq-present-but-unused"),
            )
        )

    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        create_ai_provider(
            Settings(
                _env_file=None,
                app_env="test",
                ai_provider="groq",
                ai_model="llama-3.3-70b-versatile",
                gemini_api_key=SecretStr("gemini-present-but-unused"),
            )
        )


def test_unsupported_model_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Unsupported model"):
        create_ai_provider(
            Settings(
                app_env="test",
                ai_provider="gemini",
                ai_model="nonexistent-model",
                gemini_api_key=SecretStr("gem-key"),
            )
        )


@pytest.mark.asyncio
async def test_capability_check_blocks_tools_on_non_tool_model() -> None:
    provider = GroqProvider(api_key="test-key", default_model="gemma2-9b-it")
    with pytest.raises(ValidationError, match="does not support tool calling"):
        await provider.generate(
            [ChatMessage(role="user", content="Create a task")],
            tools=_sample_tools(),
        )


@pytest.mark.asyncio
async def test_gemini_normalises_text_and_tool_calls() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Creating your task now."},
                                {
                                    "functionCall": {
                                        "name": "create_task",
                                        "args": {"title": "Buy groceries"},
                                    }
                                },
                            ]
                        },
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 18,
                    "totalTokenCount": 30,
                },
            },
        )

    provider = GeminiProvider(
        api_key="secret-gemini-token",
        default_model="gemini-2.5-flash",
        transport=httpx.MockTransport(handler),
    )

    resp = await provider.generate(
        [
            ChatMessage(role="system", content="You are helpful."),
            ChatMessage(role="user", content="Add buy groceries"),
        ],
        tools=_sample_tools(),
    )

    assert captured["headers"]["x-goog-api-key"] == "secret-gemini-token"
    assert resp.provider == "gemini"
    assert resp.model == "gemini-2.5-flash"
    assert resp.content == "Creating your task now."
    assert resp.finish_reason == "tool_calls"
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "create_task"
    assert resp.tool_calls[0].arguments == {"title": "Buy groceries"}
    assert resp.usage.total_tokens == 30


@pytest.mark.asyncio
async def test_groq_normalises_text_and_tool_calls() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "create_task",
                                        "arguments": '{"title": "Read architecture doc"}',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ],
                "usage": {"prompt_tokens": 14, "completion_tokens": 9, "total_tokens": 23},
            },
        )

    provider = GroqProvider(
        api_key="secret-groq-token",
        default_model="llama-3.3-70b-versatile",
        transport=httpx.MockTransport(handler),
    )

    resp = await provider.generate(
        [ChatMessage(role="user", content="Add read architecture doc")],
        tools=_sample_tools(),
    )

    assert resp.provider == "groq"
    assert resp.finish_reason == "tool_calls"
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].id == "call_1"
    assert resp.tool_calls[0].arguments == {"title": "Read architecture doc"}
    assert resp.usage.total_tokens == 23


@pytest.mark.asyncio
async def test_provider_timeout_rate_limit_and_invalid_tool_json() -> None:
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    gem_timeout = GeminiProvider(
        api_key="key",
        max_retries=1,
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(ProviderTimeoutError):
        await gem_timeout.generate([ChatMessage(role="user", content="hi")])

    def rate_limit_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "12"})

    groq_rl = GroqProvider(
        api_key="key",
        max_retries=1,
        transport=httpx.MockTransport(rate_limit_handler),
    )
    with pytest.raises(ProviderRateLimitError) as exc_info:
        await groq_rl.generate([ChatMessage(role="user", content="hi")])
    assert exc_info.value.details["retry_after_seconds"] == 12.0

    def bad_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "tool_calls": [
                                {
                                    "id": "bad",
                                    "function": {
                                        "name": "create_task",
                                        "arguments": "{invalid json",
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    groq_bad = GroqProvider(
        api_key="key",
        transport=httpx.MockTransport(bad_json_handler),
    )
    with pytest.raises(ProviderError, match="malformed tool arguments JSON"):
        await groq_bad.generate([ChatMessage(role="user", content="hi")], tools=_sample_tools())


@pytest.mark.asyncio
async def test_mock_ai_provider_scripting() -> None:
    mock = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="Calling tool",
                tool_calls=(ToolCall(id="t1", name="list_tasks", arguments={}),),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            )
        ]
    )
    first = await mock.generate([ChatMessage(role="user", content="Show tasks")])
    assert first.finish_reason == "tool_calls"
    assert first.tool_calls[0].name == "list_tasks"

    second = await mock.generate([ChatMessage(role="user", content="Hello")])
    assert "Hello" in second.content


def test_gemini_sanitizes_pydantic_tool_schemas() -> None:
    from app.application.services.assistant_tools import get_agent_tool_definitions

    payload = GeminiProvider._build_request_payload(
        messages=[ChatMessage(role="user", content="hi")],
        tools=get_agent_tool_definitions(),
    )
    decls = payload["tools"][0]["functionDeclarations"]
    serialized = json.dumps(decls)
    assert '"$defs"' not in serialized
    assert '"$ref"' not in serialized
    assert '"additionalProperties"' not in serialized
    assert '"anyOf"' not in serialized
    assert payload["toolConfig"] == {"functionCallingConfig": {"mode": "AUTO"}}


@pytest.mark.asyncio
async def test_providers_surface_upstream_400_detail() -> None:
    def bad_request_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "Invalid schema property"}},
        )

    gem = GeminiProvider(
        api_key="key",
        transport=httpx.MockTransport(bad_request_handler),
    )
    with pytest.raises(ProviderError, match="Invalid schema property"):
        await gem.generate([ChatMessage(role="user", content="hi")])

    groq = GroqProvider(
        api_key="key",
        transport=httpx.MockTransport(bad_request_handler),
    )
    with pytest.raises(ProviderError, match="Invalid schema property"):
        await groq.generate([ChatMessage(role="user", content="hi")])


def test_gemini_merges_parallel_tool_responses_into_single_turn() -> None:
    payload = GeminiProvider._build_request_payload(
        messages=[
            ChatMessage(role="user", content="Create two tasks"),
            ChatMessage(
                role="assistant",
                content="",
                tool_calls=(
                    ToolCall(id="t1", name="create_task", arguments={"title": "A"}),
                    ToolCall(id="t2", name="create_task", arguments={"title": "B"}),
                ),
            ),
            ChatMessage(role="tool", name="create_task", tool_call_id="t1", content='{"ok":true}'),
            ChatMessage(role="tool", name="create_task", tool_call_id="t2", content='{"ok":true}'),
        ],
        tools=(),
    )
    assert len(payload["contents"]) == 3
    assert payload["contents"][1]["role"] == "model"
    assert payload["contents"][2]["role"] == "user"
    assert len(payload["contents"][2]["parts"]) == 2
    assert all("functionResponse" in part for part in payload["contents"][2]["parts"])
