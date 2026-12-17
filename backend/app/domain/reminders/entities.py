"""Reminder domain entities and scheduling state machine."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from app.domain.exceptions import DomainConflictError, DomainValidationError
from app.domain.tasks.entities import normalize_utc_datetime


class ReminderStatus(StrEnum):
    """States of a scheduled reminder."""

    SCHEDULED = "scheduled"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    RETRYABLE_FAILURE = "retryable_failure"
    PERMANENT_FAILURE = "permanent_failure"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class Reminder:
    """User-owned scheduled reminder entity."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    scheduled_at: datetime
    task_id: uuid.UUID | None = None
    status: ReminderStatus = ReminderStatus.SCHEDULED
    claimed_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        cleaned = self.title.strip()
        if not cleaned:
            raise DomainValidationError("Reminder title must not be empty.")
        if len(cleaned) > 255:
            raise DomainValidationError("Reminder title must not exceed 255 characters.")
        self.title = cleaned
        normalized_sched = normalize_utc_datetime(self.scheduled_at)
        if normalized_sched is None:
            raise DomainValidationError("Reminder scheduled_at is required.")
        self.scheduled_at = normalized_sched
        self.claimed_at = normalize_utc_datetime(self.claimed_at)
        self.delivered_at = normalize_utc_datetime(self.delivered_at)

    def reschedule(self, *, scheduled_at: datetime, title: str | None = None) -> None:
        """Update reminder schedule or message when not delivered or cancelled."""
        if self.status in {ReminderStatus.DELIVERED, ReminderStatus.CANCELLED}:
            raise DomainConflictError(
                f"Cannot update a reminder with status '{self.status.value}'."
            )
        normalized = normalize_utc_datetime(scheduled_at)
        if normalized is None:
            raise DomainValidationError("Reminder scheduled_at is required.")
        self.scheduled_at = normalized
        if title is not None:
            cleaned = title.strip()
            if not cleaned:
                raise DomainValidationError("Reminder title must not be empty.")
            self.title = cleaned
        self.status = ReminderStatus.SCHEDULED
        self.claimed_at = None
        self.updated_at = datetime.now(tz=UTC)

    def cancel(self) -> None:
        """Cancel a pending reminder if not already delivered."""
        if self.status == ReminderStatus.DELIVERED:
            raise DomainConflictError("Cannot cancel a reminder that has already been delivered.")
        self.status = ReminderStatus.CANCELLED
        self.updated_at = datetime.now(tz=UTC)


@dataclass(slots=True)
class ReminderDelivery:
    """Idempotent delivery attempt log for a reminder."""

    id: uuid.UUID
    reminder_id: uuid.UUID
    idempotency_key: str
    status: str
    attempt_count: int = 1
    last_error_code: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
