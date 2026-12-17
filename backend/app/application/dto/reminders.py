"""Application DTOs for reminder operations."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.domain.reminders.entities import ReminderStatus


class CreateReminderInput(BaseModel):
    """Input payload for creating a scheduled reminder."""

    title: str = Field(min_length=1, max_length=255)
    scheduled_at: datetime
    task_id: uuid.UUID | None = None


class UpdateReminderInput(BaseModel):
    """Input payload for rescheduling or editing a reminder."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    scheduled_at: datetime


class ReminderDTO(BaseModel):
    """Output DTO for a reminder."""

    id: uuid.UUID
    user_id: uuid.UUID
    task_id: uuid.UUID | None
    title: str
    scheduled_at: datetime
    status: ReminderStatus
    claimed_at: datetime | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
