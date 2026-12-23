"""SQLAlchemy implementation of MemoryRepository."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.memory.entities import Memory
from app.infrastructure.database.models import MemoryModel


def _to_domain(model: MemoryModel) -> Memory:
    return Memory(
        id=model.id,
        user_id=model.user_id,
        category=model.category,
        content=model.content,
        consent_metadata=dict(model.consent_metadata),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyMemoryRepository:
    """PostgreSQL-backed repository for user-authorised memories."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, memory: Memory) -> Memory:
        model = MemoryModel(
            id=memory.id,
            user_id=memory.user_id,
            category=memory.category,
            content=memory.content,
            consent_metadata=memory.consent_metadata,
            created_at=memory.created_at,
            updated_at=memory.updated_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _to_domain(model)

    async def search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None = None,
        category: str | None = None,
        limit: int = 20,
    ) -> Sequence[Memory]:
        stmt = select(MemoryModel).where(MemoryModel.user_id == user_id)
        if category:
            stmt = stmt.where(MemoryModel.category == category.strip().lower())
        if query:
            cleaned = query.strip()
            escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            stmt = stmt.where(MemoryModel.content.ilike(pattern, escape="\\"))
        stmt = stmt.order_by(MemoryModel.created_at.desc()).limit(limit)
        result = await self._session.scalars(stmt)
        return [_to_domain(row) for row in result.all()]

    async def delete_for_user(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        stmt = delete(MemoryModel).where(
            MemoryModel.id == memory_id,
            MemoryModel.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount and result.rowcount > 0)
