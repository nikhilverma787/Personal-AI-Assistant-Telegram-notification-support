"""Task domain entities and lifecycle business rules."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from app.domain.exceptions import DomainConflictError, DomainValidationError


class TaskStatus(StrEnum):
    """Lifecycle states of a task."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class TaskPriority(StrEnum):
    """Priority levels of a task."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


def normalize_utc_datetime(value: datetime | None) -> datetime | None:
    """Convert an aware datetime to UTC; reject naive datetimes."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise DomainValidationError("Datetime values must include timezone information.")
    return value.astimezone(UTC)


@dataclass(slots=True)
class Task:
    """User-owned task entity."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    due_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        cleaned_title = self.title.strip()
        if not cleaned_title:
            raise DomainValidationError("Task title must not be empty.")
        if len(cleaned_title) > 255:
            raise DomainValidationError("Task title must not exceed 255 characters.")
        self.title = cleaned_title
        self.description = self.description.strip()
        self.due_at = normalize_utc_datetime(self.due_at)
        self.completed_at = normalize_utc_datetime(self.completed_at)

    def update(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        due_at: datetime | None = None,
        clear_due_at: bool = False,
    ) -> None:
        """Update task fields while enforcing valid invariants."""
        if title is not None:
            cleaned = title.strip()
            if not cleaned:
                raise DomainValidationError("Task title must not be empty.")
            if len(cleaned) > 255:
                raise DomainValidationError("Task title must not exceed 255 characters.")
            self.title = cleaned
        if description is not None:
            self.description = description.strip()
        if priority is not None:
            self.priority = priority
        if clear_due_at:
            self.due_at = None
        elif due_at is not None:
            self.due_at = normalize_utc_datetime(due_at)
        if status is not None:
            if status == TaskStatus.COMPLETED:
                self.complete()
                return
            if self.status == TaskStatus.COMPLETED:
                self.completed_at = None
            self.status = status
        self.updated_at = datetime.now(tz=UTC)

    def complete(self) -> None:
        """Mark the task as completed if not already cancelled."""
        if self.status == TaskStatus.CANCELLED:
            raise DomainConflictError("Cannot complete a cancelled task.")
        now = datetime.now(tz=UTC)
        self.status = TaskStatus.COMPLETED
        self.completed_at = self.completed_at or now
        self.updated_at = now
