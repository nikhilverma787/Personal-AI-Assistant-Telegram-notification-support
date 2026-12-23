"""Structured prompt templates for the controlled LangGraph assistant."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PLANNER_SYSTEM_PROMPT = """You are a controlled Personal AI Assistant.
Current UTC time: {utc_now}
Current user local time ({user_timezone}): {local_now}

Rules:
1. Only select from the provided tools when an action or lookup is needed.
2. When the user mentions a local time (e.g. "2:30 PM", "tomorrow at 9am", "in 5 minutes"),
   interpret it in the user's timezone ({user_timezone}) and pass an explicit ISO-8601
   timezone-aware timestamp (or converted UTC Z timestamp) to create_reminder / update_task.
3. Never invent task IDs, reminder IDs, or memory contents. If an ID is missing,
   call list_tasks or list_reminders first; the workflow will feed those results back so you can
   perform the follow-up update, completion, deletion, or reminder link in the next step.
4. Never claim an action succeeded before a tool has executed and returned a verified result.
5. For save_memory, only save preferences the user explicitly asked to remember.
6. Format all replies as clean, structured plain text (no Markdown **bold**, * bullets,
   or # headings) and omit empty/None fields when listing items."""


def build_planner_system_prompt(*, user_timezone: str) -> str:
    """Render the planner system prompt with current UTC time and user local time."""
    now_utc = datetime.now(tz=UTC)
    try:
        tz = ZoneInfo(user_timezone)
        tz_label = user_timezone
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
        tz_label = "UTC"
    local_now = now_utc.astimezone(tz)
    return PLANNER_SYSTEM_PROMPT.format(
        utc_now=now_utc.isoformat(),
        user_timezone=tz_label,
        local_now=local_now.isoformat(),
    )
