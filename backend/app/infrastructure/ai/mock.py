"""Deterministic MockAIProvider for automated tests and offline development."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Sequence

from app.application.interfaces.ai_provider import (
    AIResponse,
    ChatMessage,
    TokenUsage,
    ToolDefinition,
)
from app.infrastructure.ai.base import validate_model_and_capabilities

MockResponder = Callable[[Sequence[ChatMessage], Sequence[ToolDefinition]], AIResponse]


class MockAIProvider:
    """In-memory programmable AIProvider implementation for unit and integration testing."""

    def __init__(
        self,
        *,
        default_model: str = "mock-model",
        scripted_responses: Sequence[AIResponse | Exception] = (),
        responder: MockResponder | None = None,
    ) -> None:
        validate_model_and_capabilities(provider="mock", model=default_model)
        self._default_model = default_model
        self._queue: deque[AIResponse | Exception] = deque(scripted_responses)
        self._responder = responder
        self.calls: list[tuple[tuple[ChatMessage, ...], tuple[ToolDefinition, ...], str]] = []

    @property
    def provider_name(self) -> str:
        """Return provider identifier."""
        return "mock"

    @property
    def default_model(self) -> str:
        """Return default mock model identifier."""
        return self._default_model

    def enqueue(self, item: AIResponse | Exception) -> None:
        """Queue an additional scripted response or exception."""
        self._queue.append(item)

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition] = (),
        model: str | None = None,
    ) -> AIResponse:
        """Return scripted response or invoke custom responder."""
        resolved_model = model or self._default_model
        validate_model_and_capabilities(provider="mock", model=resolved_model, tools=tools)
        self.calls.append((tuple(messages), tuple(tools), resolved_model))

        if self._queue:
            nxt = self._queue.popleft()
            if isinstance(nxt, Exception):
                raise nxt
            return nxt

        if self._responder is not None:
            return self._responder(messages, tools)

        last_user = next(
            (m.content for m in reversed(messages) if m.role == "user"),
            "Hello",
        )
        return AIResponse(
            content=f"Mock assistant response to: {last_user}",
            usage=TokenUsage(input_tokens=10, output_tokens=10, total_tokens=20),
            finish_reason="stop",
            provider="mock",
            model=resolved_model,
            latency_ms=1,
        )
