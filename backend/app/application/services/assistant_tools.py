"""Shared, Pydantic-validated tool registry delegating to application services.

Used identically by both the LangGraph agent and the authenticated MCP server.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.application.dto.memory import SaveMemoryInput
from app.application.dto.reminders import CreateReminderInput
from app.application.dto.tasks import CreateTaskInput, UpdateTaskInput
from app.application.interfaces.ai_provider import ToolDefinition
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.memory_service import MemoryService
from app.application.services.reminder_service import ReminderService
from app.application.services.task_service import TaskService
from app.core.exceptions import ValidationError
from app.domain.reminders.entities import ReminderStatus
from app.domain.tasks.entities import TaskPriority, TaskStatus

SENSITIVE_TOOLS: frozenset[str] = frozenset({"delete_task", "cancel_reminder"})
READ_ONLY_TOOLS: frozenset[str] = frozenset({"list_tasks", "list_reminders", "search_memory"})


class _StrictToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateTaskArgs(_StrictToolInput):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    priority: TaskPriority = TaskPriority.MEDIUM
    due_at: datetime | None = None


class UpdateTaskArgs(_StrictToolInput):
    task_id: uuid.UUID
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    clear_due_at: bool = False


class TaskIdArgs(_StrictToolInput):
    task_id: uuid.UUID


class ListTasksArgs(_StrictToolInput):
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    search: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=50, ge=1, le=200)


class CreateReminderArgs(_StrictToolInput):
    title: str = Field(min_length=1, max_length=255)
    scheduled_at: datetime
    task_id: uuid.UUID | None = None


class ReminderIdArgs(_StrictToolInput):
    reminder_id: uuid.UUID


class ListRemindersArgs(_StrictToolInput):
    status: ReminderStatus | None = None
    limit: int = Field(default=50, ge=1, le=200)


class SearchMemoryArgs(_StrictToolInput):
    query: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=20, ge=1, le=100)


class SaveMemoryArgs(_StrictToolInput):
    category: str = Field(min_length=1, max_length=64)
    content: str = Field(min_length=1, max_length=4000)
    consented: bool = True


TOOL_INPUT_MODELS: dict[str, type[_StrictToolInput]] = {
    "create_task": CreateTaskArgs,
    "update_task": UpdateTaskArgs,
    "complete_task": TaskIdArgs,
    "delete_task": TaskIdArgs,
    "list_tasks": ListTasksArgs,
    "create_reminder": CreateReminderArgs,
    "cancel_reminder": ReminderIdArgs,
    "list_reminders": ListRemindersArgs,
    "search_memory": SearchMemoryArgs,
    "save_memory": SaveMemoryArgs,
}


def get_agent_tool_definitions() -> list[ToolDefinition]:
    """Return provider-independent ToolDefinitions for all approved tools."""
    descriptions: dict[str, str] = {
        "create_task": "Create a new task for the user.",
        "update_task": "Update details, priority, status, or due date of an existing task.",
        "complete_task": "Mark an existing task as completed.",
        "delete_task": "Permanently delete a task (destructive; requires user confirmation).",
        "list_tasks": "List or search the user's tasks.",
        "create_reminder": "Schedule a reminder at an ISO-8601 UTC/timezone-aware timestamp.",
        "cancel_reminder": "Cancel an active scheduled reminder (requires user confirmation).",
        "list_reminders": "List the user's reminders.",
        "search_memory": "Search explicitly authorised user preferences and memories.",
        "save_memory": "Save an explicitly user-authorised preference or memory.",
    }
    return [
        ToolDefinition(
            name=name,
            description=descriptions[name],
            parameters_schema=model_cls.model_json_schema(),
        )
        for name, model_cls in TOOL_INPUT_MODELS.items()
    ]


def validate_tool_arguments(tool_name: str, raw_args: dict[str, Any]) -> _StrictToolInput:
    """Validate tool arguments strictly against the registered Pydantic schema."""
    model_cls = TOOL_INPUT_MODELS.get(tool_name)
    if model_cls is None:
        raise ValidationError(f"Unknown or unapproved tool: '{tool_name}'.")
    try:
        return model_cls.model_validate(raw_args)
    except Exception as exc:
        raise ValidationError(f"Invalid arguments for tool '{tool_name}': {exc}") from exc


class AssistantToolExecutor:
    """Executes validated assistant tools via application services."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._task_service = TaskService(uow)
        self._reminder_service = ReminderService(uow)
        self._memory_service = MemoryService(uow)

    async def execute(
        self,
        *,
        user_id: uuid.UUID,
        tool_name: str,
        raw_args: dict[str, Any],
    ) -> dict[str, Any]:
        """Validate tool inputs and execute via the corresponding application service."""
        validated = validate_tool_arguments(tool_name, raw_args)

        if isinstance(validated, CreateTaskArgs):
            task = await self._task_service.create_task(
                user_id,
                CreateTaskInput(
                    title=validated.title,
                    description=validated.description,
                    priority=validated.priority,
                    due_at=validated.due_at,
                ),
            )
            return {"ok": True, "tool": tool_name, "task": task.model_dump(mode="json")}

        if isinstance(validated, UpdateTaskArgs):
            task = await self._task_service.update_task(
                user_id,
                validated.task_id,
                UpdateTaskInput(
                    title=validated.title,
                    description=validated.description,
                    status=validated.status,
                    priority=validated.priority,
                    due_at=validated.due_at,
                    clear_due_at=validated.clear_due_at,
                ),
            )
            return {"ok": True, "tool": tool_name, "task": task.model_dump(mode="json")}

        if isinstance(validated, TaskIdArgs) and tool_name == "complete_task":
            task = await self._task_service.complete_task(user_id, validated.task_id)
            return {"ok": True, "tool": tool_name, "task": task.model_dump(mode="json")}

        if isinstance(validated, TaskIdArgs) and tool_name == "delete_task":
            await self._task_service.delete_task(user_id, validated.task_id)
            return {"ok": True, "tool": tool_name, "deleted_task_id": str(validated.task_id)}

        if isinstance(validated, ListTasksArgs):
            tasks = await self._task_service.list_tasks(
                user_id,
                status=validated.status,
                priority=validated.priority,
                search=validated.search,
                limit=validated.limit,
            )
            return {
                "ok": True,
                "tool": tool_name,
                "count": len(tasks),
                "tasks": [t.model_dump(mode="json") for t in tasks],
            }

        if isinstance(validated, CreateReminderArgs):
            reminder = await self._reminder_service.create_reminder(
                user_id,
                CreateReminderInput(
                    title=validated.title,
                    scheduled_at=validated.scheduled_at,
                    task_id=validated.task_id,
                ),
            )
            return {"ok": True, "tool": tool_name, "reminder": reminder.model_dump(mode="json")}

        if isinstance(validated, ReminderIdArgs) and tool_name == "cancel_reminder":
            reminder = await self._reminder_service.cancel_reminder(user_id, validated.reminder_id)
            return {"ok": True, "tool": tool_name, "reminder": reminder.model_dump(mode="json")}

        if isinstance(validated, ListRemindersArgs):
            reminders = await self._reminder_service.list_reminders(
                user_id,
                status=validated.status,
                limit=validated.limit,
            )
            return {
                "ok": True,
                "tool": tool_name,
                "count": len(reminders),
                "reminders": [r.model_dump(mode="json") for r in reminders],
            }

        if isinstance(validated, SearchMemoryArgs):
            memories = await self._memory_service.search_memory(
                user_id,
                query=validated.query,
                category=validated.category,
                limit=validated.limit,
            )
            return {
                "ok": True,
                "tool": tool_name,
                "count": len(memories),
                "memories": [m.model_dump(mode="json") for m in memories],
            }

        if isinstance(validated, SaveMemoryArgs):
            memory = await self._memory_service.save_memory(
                user_id,
                SaveMemoryInput(
                    category=validated.category,
                    content=validated.content,
                    consent_metadata={"consented": validated.consented, "source": "assistant"},
                ),
            )
            return {"ok": True, "tool": tool_name, "memory": memory.model_dump(mode="json")}

        raise ValidationError(f"Unsupported tool '{tool_name}'.")
