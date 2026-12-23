"""Application DTOs for assistant chat, conversations, and agent runs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.conversations.entities import Channel, MessageRole


class PendingToolCallDTO(BaseModel):
    """Serialised pending tool call awaiting explicit user confirmation."""

    id: str
    name: str
    arguments: dict[str, Any]


class ChatRequestInput(BaseModel):
    """Input payload for sending a natural-language message to the assistant."""

    message: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    confirmed_action: bool | None = None
    pending_tool_calls: list[PendingToolCallDTO] = Field(default_factory=list)


class ToolExecutionDTO(BaseModel):
    """Output DTO for a single tool execution inside an agent run."""

    id: uuid.UUID | None = None
    tool_name: str
    status: str
    duration_ms: int
    error_code: str | None = None
    created_at: datetime | None = None


class ChatResponseDTO(BaseModel):
    """Structured response returned by the assistant workflow."""

    conversation_id: uuid.UUID
    agent_run_id: uuid.UUID
    response: str
    intent: str
    status: str
    awaiting_confirmation: bool = False
    confirmation_prompt: str | None = None
    pending_tool_calls: list[PendingToolCallDTO] = Field(default_factory=list)
    tool_executions: list[ToolExecutionDTO] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    token_budget: int = 12000


class ConversationDTO(BaseModel):
    """Output DTO for a conversation thread."""

    id: uuid.UUID
    channel: Channel
    title: str
    pending_confirmation: list[PendingToolCallDTO] = Field(default_factory=list)
    created_at: datetime


class MessageDTO(BaseModel):
    """Output DTO for a conversation message."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime


class AgentRunDTO(BaseModel):
    """Output DTO for an agent execution run and its tool executions."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    provider: str
    model: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    error_code: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    token_budget: int = 12000
    tool_executions: list[ToolExecutionDTO] = Field(default_factory=list)
