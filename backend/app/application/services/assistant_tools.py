"""Shared, Pydantic-validated tool registry delegating to application services.

Used identically by both the LangGraph agent and the authenticated MCP server.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.dto.knowledge import IngestDocumentInput
from app.application.dto.memory import SaveMemoryInput
from app.application.dto.reminders import CreateReminderInput
from app.application.dto.tasks import CreateTaskInput, UpdateTaskInput
from app.application.interfaces.ai_provider import ToolDefinition
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.knowledge_service import KnowledgeService
from app.application.services.memory_service import MemoryService
from app.application.services.reminder_service import ReminderService
from app.application.services.task_service import TaskService
from app.core.exceptions import ValidationError
from app.domain.reminders.entities import ReminderStatus
from app.domain.tasks.entities import TaskPriority, TaskStatus

SENSITIVE_TOOLS: frozenset[str] = frozenset({"delete_task", "cancel_reminder"})
READ_ONLY_TOOLS: frozenset[str] = frozenset(
    {"list_tasks", "list_reminders", "search_memory", "search_knowledge"}
)


def normalize_tool_datetime(
    value: Any,
    *,
    user_timezone: str = "UTC",
) -> datetime | None:
    """Parse ISO-8601 string/datetime and localize naive timestamps in user_timezone to UTC."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        try:
            dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(
                f"Invalid ISO-8601 datetime '{value}'. Use YYYY-MM-DDTHH:MM:SS+HH:MM."
            ) from exc
    elif isinstance(value, datetime):
        dt = value
    else:
        raise ValidationError(
            f"Invalid datetime value '{value}'. Expected ISO-8601 string or datetime."
        )

    if dt.tzinfo is None or dt.utcoffset() is None:
        try:
            tz = ZoneInfo(user_timezone)
        except ZoneInfoNotFoundError:
            tz = ZoneInfo("UTC")
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(UTC)


class _StrictToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateTaskArgs(_StrictToolInput):
    title: str = Field(
        min_length=1,
        max_length=255,
        description="Concise, actionable task title.",
    )
    description: str = Field(
        default="",
        max_length=5000,
        description="Optional detailed notes for the task.",
    )
    priority: TaskPriority = Field(
        default=TaskPriority.MEDIUM,
        description="Task priority: low, medium, high, or urgent.",
    )
    due_at: datetime | None = Field(
        default=None,
        description=(
            "Optional due date/time as ISO-8601 timestamp with timezone offset "
            "(e.g. 2026-12-23T17:00:00+05:30). Omit if no due date was mentioned."
        ),
    )


class UpdateTaskArgs(_StrictToolInput):
    task_id: uuid.UUID = Field(
        description="Exact UUID of the task to update (from list_tasks or create_task)."
    )
    title: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
        description="Updated task title.",
    )
    description: str | None = Field(
        default=None,
        max_length=5000,
        description="Updated task description.",
    )
    status: TaskStatus | None = Field(
        default=None,
        description="New status: pending, in_progress, completed, or cancelled.",
    )
    priority: TaskPriority | None = Field(
        default=None,
        description="New priority: low, medium, high, or urgent.",
    )
    due_at: datetime | None = Field(
        default=None,
        description="New due date/time as ISO-8601 timestamp with timezone offset.",
    )
    clear_due_at: bool = Field(
        default=False,
        description="Set true to remove the existing due date.",
    )


class TaskIdArgs(_StrictToolInput):
    task_id: uuid.UUID = Field(
        description="Exact UUID of the target task (from list_tasks or create_task)."
    )


class ListTasksArgs(_StrictToolInput):
    status: TaskStatus | None = Field(
        default=None,
        description="Optional filter by task status (pending, in_progress, completed, cancelled).",
    )
    priority: TaskPriority | None = Field(
        default=None,
        description="Optional filter by priority (low, medium, high, urgent).",
    )
    search: str | None = Field(
        default=None,
        max_length=200,
        description="Optional keyword filter matching task title or description.",
    )
    limit: int = Field(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of tasks to return (1-200).",
    )


class CreateReminderArgs(_StrictToolInput):
    title: str = Field(
        min_length=1,
        max_length=255,
        description="Clear reminder message to send to the user.",
    )
    scheduled_at: datetime | None = Field(
        default=None,
        description=(
            "Target notification time as ISO-8601 timestamp with timezone offset "
            "(e.g. 2026-12-23T09:00:00+05:30). Required unless relative_minutes is provided."
        ),
    )
    relative_minutes: int | None = Field(
        default=None,
        ge=1,
        le=525600,
        description=(
            "Use for relative delays like 'in 5 minutes' (5) or 'in 2 hours' (120) "
            "instead of calculating timestamps manually."
        ),
    )
    task_id: uuid.UUID | None = Field(
        default=None,
        description="Optional UUID of a linked task to attach to this reminder.",
    )

    @model_validator(mode="after")
    def _require_schedule(self) -> CreateReminderArgs:
        if self.scheduled_at is None and self.relative_minutes is None:
            raise ValueError(
                "Either scheduled_at (ISO-8601 datetime) or relative_minutes must be provided."
            )
        return self


class ReminderIdArgs(_StrictToolInput):
    reminder_id: uuid.UUID = Field(
        description="Exact UUID of the reminder (from list_reminders or create_reminder)."
    )


class ListRemindersArgs(_StrictToolInput):
    status: ReminderStatus | None = Field(
        default=None,
        description=(
            "Optional filter: scheduled, processing, delivered, retryable_failure, "
            "permanent_failure, or cancelled."
        ),
    )
    limit: int = Field(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of reminders to return (1-200).",
    )


class SearchMemoryArgs(_StrictToolInput):
    query: str | None = Field(
        default=None,
        max_length=200,
        description="Optional search keywords for matching saved user memories.",
    )
    category: str | None = Field(
        default=None,
        max_length=64,
        description="Optional memory category filter (e.g. preference, schedule, note).",
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum number of memory entries to return.",
    )


class SaveMemoryArgs(_StrictToolInput):
    category: str = Field(
        min_length=1,
        max_length=64,
        description="Short lowercase category such as preference, schedule, or work.",
    )
    content: str = Field(
        min_length=1,
        max_length=4000,
        description="The explicit preference or fact the user asked to remember.",
    )
    consented: bool = Field(
        description="Must be true when the user explicitly consented to saving this memory.",
    )


class SearchKnowledgeArgs(_StrictToolInput):
    query: str = Field(
        min_length=1,
        max_length=300,
        description="Natural-language question or keywords to search the user's knowledge base.",
    )
    document_id: uuid.UUID | None = Field(
        default=None,
        description="Optional UUID to restrict search to a single knowledge document.",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of matching chunks to return (1-20).",
    )


class SaveKnowledgeNoteArgs(_StrictToolInput):
    title: str = Field(
        min_length=1,
        max_length=255,
        description="Clear title for the knowledge note.",
    )
    content: str = Field(
        min_length=1,
        max_length=100_000,
        description="Full note or reference text to index into the knowledge base.",
    )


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
    "search_knowledge": SearchKnowledgeArgs,
    "save_knowledge_note": SaveKnowledgeNoteArgs,
}


def get_agent_tool_definitions() -> list[ToolDefinition]:
    """Return provider-independent ToolDefinitions for all approved tools."""
    descriptions: dict[str, str] = {
        "create_task": "Create a new task for the user.",
        "update_task": "Update details, priority, status, or due date of an existing task.",
        "complete_task": "Mark an existing task as completed.",
        "delete_task": "Permanently delete a task (destructive; requires user confirmation).",
        "list_tasks": "List or search the user's tasks.",
        "create_reminder": (
            "Schedule a reminder using either relative_minutes (for 'in X minutes/hours') "
            "or an ISO-8601 timezone-aware scheduled_at timestamp."
        ),
        "cancel_reminder": "Cancel an active scheduled reminder (requires user confirmation).",
        "list_reminders": "List the user's reminders.",
        "search_memory": "Search explicitly authorised user preferences and memories.",
        "save_memory": "Save an explicitly user-authorised preference or memory.",
        "search_knowledge": (
            "Hybrid semantic + full-text search across the user's uploaded documents and notes."
        ),
        "save_knowledge_note": (
            "Save and index a structured note or reference document into the user's knowledge base."
        ),
    }
    return [
        ToolDefinition(
            name=name,
            description=descriptions[name],
            parameters_schema=model_cls.model_json_schema(),
        )
        for name, model_cls in TOOL_INPUT_MODELS.items()
    ]


def validate_tool_arguments(
    tool_name: str,
    raw_args: dict[str, Any],
    *,
    user_timezone: str = "UTC",
) -> _StrictToolInput:
    """Validate tool arguments strictly and normalize naive datetimes in user_timezone."""
    model_cls = TOOL_INPUT_MODELS.get(tool_name)
    if model_cls is None:
        raise ValidationError(f"Unknown or unapproved tool: '{tool_name}'.")
    normalized_args = dict(raw_args)
    for dt_field in ("due_at", "scheduled_at"):
        if dt_field in normalized_args:
            normalized_args[dt_field] = normalize_tool_datetime(
                normalized_args[dt_field],
                user_timezone=user_timezone,
            )
    try:
        return model_cls.model_validate(normalized_args)
    except Exception as exc:
        raise ValidationError(f"Invalid arguments for tool '{tool_name}': {exc}") from exc


class AssistantToolExecutor:
    """Executes validated assistant tools via application services."""

    def __init__(
        self,
        uow: UnitOfWork,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self._task_service = TaskService(uow)
        self._reminder_service = ReminderService(uow)
        self._memory_service = MemoryService(uow, embedding_provider=embedding_provider)
        self._knowledge_service = KnowledgeService(uow, embedding_provider=embedding_provider)

    async def execute(
        self,
        *,
        user_id: uuid.UUID,
        tool_name: str,
        raw_args: dict[str, Any],
        user_timezone: str = "UTC",
    ) -> dict[str, Any]:
        """Validate tool inputs and execute via the corresponding application service."""
        validated = validate_tool_arguments(
            tool_name,
            raw_args,
            user_timezone=user_timezone,
        )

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
            resolved_scheduled_at = validated.scheduled_at
            if resolved_scheduled_at is None and validated.relative_minutes is not None:
                resolved_scheduled_at = datetime.now(tz=UTC) + timedelta(
                    minutes=validated.relative_minutes
                )
            if resolved_scheduled_at is None:
                raise ValidationError("Reminder scheduled_at could not be resolved.")

            reminder = await self._reminder_service.create_reminder(
                user_id,
                CreateReminderInput(
                    title=validated.title,
                    scheduled_at=resolved_scheduled_at,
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

        if isinstance(validated, SearchKnowledgeArgs):
            hits = await self._knowledge_service.search(
                user_id,
                query=validated.query,
                document_id=validated.document_id,
                limit=validated.limit,
            )
            return {
                "ok": True,
                "tool": tool_name,
                "count": len(hits),
                "hits": [hit.model_dump(mode="json") for hit in hits],
            }

        if isinstance(validated, SaveKnowledgeNoteArgs):
            doc = await self._knowledge_service.ingest_document(
                user_id,
                IngestDocumentInput(
                    title=validated.title,
                    content=validated.content,
                    source_type="note",
                    metadata={"source": "assistant"},
                ),
            )
            return {"ok": True, "tool": tool_name, "document": doc.model_dump(mode="json")}

        raise ValidationError(f"Unsupported tool '{tool_name}'.")
