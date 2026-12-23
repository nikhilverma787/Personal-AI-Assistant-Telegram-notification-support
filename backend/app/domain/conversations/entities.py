"""Conversation, message, and agent execution domain entities."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from app.domain.exceptions import DomainValidationError


class Channel(StrEnum):
    """Communication channels supported by the assistant."""

    WEB = "web"
    TELEGRAM = "telegram"


class MessageRole(StrEnum):
    """Message author roles within a conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"
    SYSTEM = "system"


@dataclass(slots=True)
class Conversation:
    """User-owned conversation thread."""

    id: uuid.UUID
    user_id: uuid.UUID
    channel: Channel
    title: str = ""
    pending_confirmation: list[dict[str, Any]] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))


@dataclass(slots=True)
class Message:
    """Single message within a conversation."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        if not self.content.strip():
            raise DomainValidationError("Message content must not be empty.")


@dataclass(slots=True)
class AgentRun:
    """Execution audit record for a LangGraph agent run."""

    id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    provider: str
    model: str
    status: str
    started_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    finished_at: datetime | None = None
    error_code: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    token_budget: int = 12000


@dataclass(slots=True)
class ToolExecution:
    """Individual tool invocation audit record inside an agent run."""

    id: uuid.UUID
    agent_run_id: uuid.UUID
    tool_name: str
    status: str
    duration_ms: int
    error_code: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
