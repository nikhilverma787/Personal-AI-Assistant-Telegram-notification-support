"""Provider-independent AI interface and normalised message/tool/response models."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

MessageRoleType = Literal["system", "user", "assistant", "tool"]
FinishReason = Literal["stop", "tool_calls", "length", "error"]


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Provider-independent tool schema exposed to an AI model."""

    name: str
    description: str
    parameters_schema: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ToolCall:
    """Normalised tool invocation emitted by an AI provider."""

    id: str
    name: str
    arguments: dict[str, Any]
    thought_signature: str | None = None


@dataclass(frozen=True, slots=True)
class ChatMessage:
    """Provider-independent chat turn message."""

    role: MessageRoleType
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class TokenUsage:
    """Normalised token accounting metadata."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Normalised response returned by any AIProvider implementation."""

    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    usage: TokenUsage = field(default_factory=TokenUsage)
    finish_reason: FinishReason = "stop"
    provider: str = ""
    model: str = ""
    latency_ms: int = 0


@dataclass(frozen=True, slots=True)
class ModelCapabilities:
    """Explicit capability metadata for an allowlisted AI model."""

    supports_tools: bool = True
    max_context_tokens: int = 32768


class AIProvider(Protocol):
    """Common interface for Gemini, Groq, and Mock AI providers."""

    @property
    def provider_name(self) -> str: ...

    @property
    def default_model(self) -> str: ...

    async def generate(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolDefinition] = (),
        model: str | None = None,
    ) -> AIResponse: ...
