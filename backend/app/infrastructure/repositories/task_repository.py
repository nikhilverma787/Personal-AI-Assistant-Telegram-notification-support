"""SQLAlchemy implementation of TaskRepository with strict user isolation."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.tasks.entities import Task, TaskPriority, TaskStatus
from app.infrastructure.database.models import TaskModel


def _to_domain(model: TaskModel) -> Task:
    return Task(
        id=model.id,
        user_id=model.user_id,
        title=model.title,
        description=model.description,
        status=TaskStatus(model.status),
        priority=TaskPriority(model.priority),
        due_at=model.due_at,
        completed_at=model.completed_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyTaskRepository:
    """PostgreSQL-backed task repository enforcing user ownership on every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, task: Task) -> Task:
        model = TaskModel(
            id=task.id,
            user_id=task.user_id,
            title=task.title,
            description=task.description,
            status=task.status.value,
            priority=task.priority.value,
            due_at=task.due_at,
            completed_at=task.completed_at,
            created_at=task.created_at,
            updated_at=task.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_domain(model)

    async def get_by_id_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Task | None:
        stmt = select(TaskModel).where(
            TaskModel.id == task_id,
            TaskModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _to_domain(model) if model else None

    async def get_by_ids(self, task_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Task]:
        if not task_ids:
            return {}
        stmt = select(TaskModel).where(TaskModel.id.in_(list(set(task_ids))))
        rows = (await self._session.scalars(stmt)).all()
        return {row.id: _to_domain(row) for row in rows}

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Task]:
        stmt = select(TaskModel).where(TaskModel.user_id == user_id)
        if status is not None:
            stmt = stmt.where(TaskModel.status == status.value)
        if priority is not None:
            stmt = stmt.where(TaskModel.priority == priority.value)
        if search:
            cleaned = search.strip()
            escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            stmt = stmt.where(
                or_(
                    TaskModel.title.ilike(pattern, escape="\\"),
                    TaskModel.description.ilike(pattern, escape="\\"),
                )
            )
        stmt = stmt.order_by(TaskModel.created_at.desc()).limit(limit).offset(offset)
        result = await self._session.scalars(stmt)
        return [_to_domain(row) for row in result.all()]

    async def update(self, task: Task) -> Task:
        stmt = select(TaskModel).where(
            TaskModel.id == task.id,
            TaskModel.user_id == task.user_id,
        )
        model = await self._session.scalar(stmt)
        if model is None:
            return task
        model.title = task.title
        model.description = task.description
        model.status = task.status.value
        model.priority = task.priority.value
        model.due_at = task.due_at
        model.completed_at = task.completed_at
        model.updated_at = task.updated_at
        await self._session.flush()
        return _to_domain(model)

    async def delete_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        stmt = delete(TaskModel).where(
            TaskModel.id == task_id,
            TaskModel.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount and result.rowcount > 0)

    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        stmt = (
            select(TaskModel.status, func.count(TaskModel.id))
            .where(TaskModel.user_id == user_id)
            .group_by(TaskModel.status)
        )
        rows = (await self._session.execute(stmt)).all()
        return {str(status_val): int(cnt) for status_val, cnt in rows}
