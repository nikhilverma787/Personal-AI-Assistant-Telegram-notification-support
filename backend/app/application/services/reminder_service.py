"""Reminder management application service enforcing ownership and UTC schedules."""

from __future__ import annotations

import uuid

from app.application.dto.reminders import (
    CreateReminderInput,
    ReminderDTO,
    UpdateReminderInput,
)
from app.application.interfaces.repositories import UnitOfWork
from app.core.exceptions import ResourceNotFoundError
from app.domain.reminders.entities import Reminder, ReminderStatus
from app.workers.reminder_dispatch import notify_reminder_schedule_changed


def _to_dto(reminder: Reminder) -> ReminderDTO:
    return ReminderDTO(
        id=reminder.id,
        user_id=reminder.user_id,
        task_id=reminder.task_id,
        title=reminder.title,
        scheduled_at=reminder.scheduled_at,
        status=reminder.status,
        claimed_at=reminder.claimed_at,
        delivered_at=reminder.delivered_at,
        created_at=reminder.created_at,
        updated_at=reminder.updated_at,
    )


class ReminderService:
    """Use-case service for scheduling, listing, updating, and cancelling reminders."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def create_reminder(
        self, user_id: uuid.UUID, payload: CreateReminderInput
    ) -> ReminderDTO:
        """Create a scheduled reminder, validating optional task ownership."""
        async with self._uow:
            if payload.task_id is not None:
                task = await self._uow.tasks.get_by_id_for_user(payload.task_id, user_id)
                if task is None:
                    raise ResourceNotFoundError("Linked task not found.")

            reminder = Reminder(
                id=uuid.uuid4(),
                user_id=user_id,
                task_id=payload.task_id,
                title=payload.title,
                scheduled_at=payload.scheduled_at,
            )
            created = await self._uow.reminders.create(reminder)
            await self._uow.commit()
        notify_reminder_schedule_changed()
        return _to_dto(created)

    async def get_reminder(self, user_id: uuid.UUID, reminder_id: uuid.UUID) -> ReminderDTO:
        """Fetch a single reminder owned by the authenticated user."""
        async with self._uow:
            reminder = await self._uow.reminders.get_by_id_for_user(reminder_id, user_id)
            if reminder is None:
                raise ResourceNotFoundError("Reminder not found.")
        return _to_dto(reminder)

    async def list_reminders(
        self,
        user_id: uuid.UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ReminderDTO]:
        """List reminders owned by the authenticated user."""
        async with self._uow:
            reminders = await self._uow.reminders.list_for_user(
                user_id,
                status=status,
                limit=limit,
                offset=offset,
            )
        return [_to_dto(item) for item in reminders]

    async def update_reminder(
        self, user_id: uuid.UUID, reminder_id: uuid.UUID, payload: UpdateReminderInput
    ) -> ReminderDTO:
        """Reschedule or rename a reminder owned by the authenticated user."""
        async with self._uow:
            reminder = await self._uow.reminders.get_by_id_for_user(reminder_id, user_id)
            if reminder is None:
                raise ResourceNotFoundError("Reminder not found.")
            reminder.reschedule(
                scheduled_at=payload.scheduled_at,
                title=payload.title,
            )
            updated = await self._uow.reminders.update(reminder)
            await self._uow.commit()
        notify_reminder_schedule_changed()
        return _to_dto(updated)

    async def cancel_reminder(self, user_id: uuid.UUID, reminder_id: uuid.UUID) -> ReminderDTO:
        """Cancel a scheduled reminder owned by the authenticated user."""
        async with self._uow:
            reminder = await self._uow.reminders.get_by_id_for_user(reminder_id, user_id)
            if reminder is None:
                raise ResourceNotFoundError("Reminder not found.")
            reminder.cancel()
            updated = await self._uow.reminders.update(reminder)
            await self._uow.commit()
        notify_reminder_schedule_changed()
        return _to_dto(updated)
