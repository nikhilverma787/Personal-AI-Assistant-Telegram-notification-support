"""Reminder management REST endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status

from app.application.dto.auth import UserDTO
from app.application.dto.reminders import (
    CreateReminderInput,
    ReminderDTO,
    UpdateReminderInput,
)
from app.application.services.reminder_service import ReminderService
from app.core.dependencies import get_current_user, get_reminder_service
from app.domain.reminders.entities import ReminderStatus

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=list[ReminderDTO])
async def list_reminders(
    reminder_status: ReminderStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: UserDTO = Depends(get_current_user),
    reminder_service: ReminderService = Depends(get_reminder_service),
) -> list[ReminderDTO]:
    """List reminders belonging to the authenticated user."""
    return await reminder_service.list_reminders(
        current_user.id,
        status=reminder_status,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ReminderDTO, status_code=status.HTTP_201_CREATED)
async def create_reminder(
    payload: CreateReminderInput,
    current_user: UserDTO = Depends(get_current_user),
    reminder_service: ReminderService = Depends(get_reminder_service),
) -> ReminderDTO:
    """Schedule a reminder for the authenticated user."""
    return await reminder_service.create_reminder(current_user.id, payload)


@router.get("/{reminder_id}", response_model=ReminderDTO)
async def get_reminder(
    reminder_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    reminder_service: ReminderService = Depends(get_reminder_service),
) -> ReminderDTO:
    """Fetch a single reminder owned by the authenticated user."""
    return await reminder_service.get_reminder(current_user.id, reminder_id)


@router.patch("/{reminder_id}", response_model=ReminderDTO)
async def update_reminder(
    reminder_id: uuid.UUID,
    payload: UpdateReminderInput,
    current_user: UserDTO = Depends(get_current_user),
    reminder_service: ReminderService = Depends(get_reminder_service),
) -> ReminderDTO:
    """Reschedule or rename a reminder owned by the authenticated user."""
    return await reminder_service.update_reminder(current_user.id, reminder_id, payload)


@router.post("/{reminder_id}/cancel", response_model=ReminderDTO)
async def cancel_reminder(
    reminder_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    reminder_service: ReminderService = Depends(get_reminder_service),
) -> ReminderDTO:
    """Cancel a scheduled reminder owned by the authenticated user."""
    return await reminder_service.cancel_reminder(current_user.id, reminder_id)
