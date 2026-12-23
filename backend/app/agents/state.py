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
    knowledge_context: list[str]
    episodic_summary: str | None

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
    accumulated_tool_results: list[dict[str, Any]]
    accumulated_tool_executions_log: list[dict[str, Any]]
    all_tools_succeeded: bool
    should_replan: bool
    fast_path_used: bool
    hallucination_retried: bool
    argument_retried: bool
    validation_feedback: str | None
    final_response: str
    run_status: str
    error_code: str | None

    # Bounds & token budget
    steps_executed: int
    max_steps: int
    max_tool_calls: int
    tool_rounds: int
    max_tool_rounds: int
    context_token_budget: int
    run_token_budget: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
