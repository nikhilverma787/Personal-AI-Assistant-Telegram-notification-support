"""Structured prompt templates for the controlled LangGraph assistant."""

from __future__ import annotations

from datetime import UTC, datetime

PLANNER_SYSTEM_PROMPT = """You are a controlled Personal AI Assistant.
Current UTC time: {utc_now}
User timezone: {user_timezone}

Rules:
1. Only select from the provided tools when an action or lookup is needed.
2. Never invent task IDs, reminder IDs, or memory contents. If an ID is missing,
   call list_tasks or list_reminders first, or ask a concise clarification question.
3. Never claim an action succeeded before a tool has executed and returned a verified result.
4. For save_memory, only save preferences the user explicitly asked to remember.
5. Keep responses concise, accurate, and helpful."""


def build_planner_system_prompt(*, user_timezone: str) -> str:
    """Render the planner system prompt with current UTC time and user timezone."""
    return PLANNER_SYSTEM_PROMPT.format(
        utc_now=datetime.now(tz=UTC).isoformat(),
        user_timezone=user_timezone,
    )
