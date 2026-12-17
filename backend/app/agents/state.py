"""Explicit typed state definition for the LangGraph assistant workflow."""

from __future__ import annotations

import uuid
from typing import Any, Literal, TypedDict

from app.application.interfaces.ai_provider import ChatMessage, ToolCall

IntentType = Literal["task", "reminder", "memory", "general", "clarification"]


class AgentGraphState(TypedDict, total=False):
    """Structured state passed deterministically across LangGraph workflow nodes."""

    user_id: uuid.UUID
    user_timezone: str
    conversation_id: uuid.UUID
    agent_run_id: uuid.UUID
    user_message: str
    confirmed_action: bool | None
    pending_tool_calls: list[dict[str, Any]]

    # Loaded context
    history: list[ChatMessage]
    memories_context: list[str]

    # Planning & governance
    intent: IntentType
    planned_tool_calls: list[ToolCall]
    direct_reply: str
    permission_granted: bool
    requires_confirmation: bool
    awaiting_confirmation: bool
    confirmation_prompt: str | None

    # Execution & verification
    tool_results: list[dict[str, Any]]
    tool_executions_log: list[dict[str, Any]]
    all_tools_succeeded: bool
    final_response: str
    run_status: str
    error_code: str | None

    # Bounds
    steps_executed: int
    max_steps: int
    max_tool_calls: int
