"""Application DTOs for task operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.tasks.entities import TaskPriority, TaskStatus


class CreateTaskInput(BaseModel):
    """Input payload for creating a task."""

    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    priority: TaskPriority = TaskPriority.MEDIUM
    due_at: datetime | None = None


class UpdateTaskInput(BaseModel):
    """Input payload for updating an existing task."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_at: datetime | None = None
    clear_due_at: bool = False


class TaskDTO(BaseModel):
    """Output DTO for a task."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    due_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
