"""Task management application service enforcing user isolation and transactions."""

from __future__ import annotations

import uuid

from app.application.dto.tasks import CreateTaskInput, TaskDTO, UpdateTaskInput
from app.application.interfaces.repositories import UnitOfWork
from app.core.exceptions import ResourceNotFoundError
from app.domain.tasks.entities import Task, TaskPriority, TaskStatus


def _to_dto(task: Task) -> TaskDTO:
    return TaskDTO(
        id=task.id,
        user_id=task.user_id,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        due_at=task.due_at,
        completed_at=task.completed_at,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


class TaskService:
    """Use-case service for creating, querying, updating, completing, and deleting tasks."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def create_task(self, user_id: uuid.UUID, payload: CreateTaskInput) -> TaskDTO:
        """Create a task owned by the authenticated user."""
        async with self._uow:
            task = Task(
                id=uuid.uuid4(),
                user_id=user_id,
                title=payload.title,
                description=payload.description,
                priority=payload.priority,
                due_at=payload.due_at,
            )
            created = await self._uow.tasks.create(task)
            await self._uow.commit()
        return _to_dto(created)

    async def get_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> TaskDTO:
        """Retrieve a single task owned by the authenticated user."""
        async with self._uow:
            task = await self._uow.tasks.get_by_id_for_user(task_id, user_id)
            if task is None:
                raise ResourceNotFoundError("Task not found.")
        return _to_dto(task)

    async def list_tasks(
        self,
        user_id: uuid.UUID,
        *,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[TaskDTO]:
        """List tasks owned by the authenticated user with optional filters."""
        async with self._uow:
            tasks = await self._uow.tasks.list_for_user(
                user_id,
                status=status,
                priority=priority,
                search=search,
                limit=limit,
                offset=offset,
            )
        return [_to_dto(task) for task in tasks]

    async def update_task(
        self, user_id: uuid.UUID, task_id: uuid.UUID, payload: UpdateTaskInput
    ) -> TaskDTO:
        """Update an existing task owned by the authenticated user."""
        async with self._uow:
            task = await self._uow.tasks.get_by_id_for_user(task_id, user_id)
            if task is None:
                raise ResourceNotFoundError("Task not found.")
            task.update(
                title=payload.title,
                description=payload.description,
                status=payload.status,
                priority=payload.priority,
                due_at=payload.due_at,
                clear_due_at=payload.clear_due_at,
            )
            updated = await self._uow.tasks.update(task)
            await self._uow.commit()
        return _to_dto(updated)

    async def complete_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> TaskDTO:
        """Mark a task owned by the authenticated user as completed."""
        async with self._uow:
            task = await self._uow.tasks.get_by_id_for_user(task_id, user_id)
            if task is None:
                raise ResourceNotFoundError("Task not found.")
            task.complete()
            updated = await self._uow.tasks.update(task)
            await self._uow.commit()
        return _to_dto(updated)

    async def delete_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> None:
        """Delete a task owned by the authenticated user."""
        async with self._uow:
            deleted = await self._uow.tasks.delete_for_user(task_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Task not found.")
            await self._uow.commit()
