"""Task management REST endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status

from app.application.dto.auth import UserDTO
from app.application.dto.tasks import CreateTaskInput, TaskDTO, UpdateTaskInput
from app.application.services.task_service import TaskService
from app.core.dependencies import get_current_user, get_task_service
from app.domain.tasks.entities import TaskPriority, TaskStatus

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskDTO])
async def list_tasks(
    task_status: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> list[TaskDTO]:
    """List tasks belonging to the authenticated user."""
    return await task_service.list_tasks(
        current_user.id,
        status=task_status,
        priority=priority,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TaskDTO, status_code=status.HTTP_201_CREATED)
async def create_task(
    payload: CreateTaskInput,
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> TaskDTO:
    """Create a task for the authenticated user."""
    return await task_service.create_task(current_user.id, payload)


@router.get("/{task_id}", response_model=TaskDTO)
async def get_task(
    task_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> TaskDTO:
    """Retrieve a single task owned by the authenticated user."""
    return await task_service.get_task(current_user.id, task_id)


@router.patch("/{task_id}", response_model=TaskDTO)
async def update_task(
    task_id: uuid.UUID,
    payload: UpdateTaskInput,
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> TaskDTO:
    """Update a task owned by the authenticated user."""
    return await task_service.update_task(current_user.id, task_id, payload)


@router.post("/{task_id}/complete", response_model=TaskDTO)
async def complete_task(
    task_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> TaskDTO:
    """Mark a task owned by the authenticated user as completed."""
    return await task_service.complete_task(current_user.id, task_id)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    task_service: TaskService = Depends(get_task_service),
) -> Response:
    """Delete a task owned by the authenticated user."""
    await task_service.delete_task(current_user.id, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
