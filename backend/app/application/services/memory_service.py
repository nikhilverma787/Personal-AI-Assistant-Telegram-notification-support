"""Memory management application service enforcing user consent and isolation."""

from __future__ import annotations

import uuid

from app.application.dto.memory import MemoryDTO, SaveMemoryInput
from app.application.interfaces.repositories import UnitOfWork
from app.core.exceptions import ResourceNotFoundError
from app.domain.memory.entities import Memory


def _to_dto(memory: Memory) -> MemoryDTO:
    return MemoryDTO(
        id=memory.id,
        user_id=memory.user_id,
        category=memory.category,
        content=memory.content,
        consent_metadata=memory.consent_metadata,
        created_at=memory.created_at,
        updated_at=memory.updated_at,
    )


class MemoryService:
    """Use-case service for saving, searching, and deleting authorised memories."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def save_memory(self, user_id: uuid.UUID, payload: SaveMemoryInput) -> MemoryDTO:
        """Persist an explicitly user-authorised memory."""
        async with self._uow:
            memory = Memory(
                id=uuid.uuid4(),
                user_id=user_id,
                category=payload.category,
                content=payload.content,
                consent_metadata=payload.consent_metadata,
            )
            created = await self._uow.memories.create(memory)
            await self._uow.commit()
        return _to_dto(created)

    async def search_memory(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None = None,
        category: str | None = None,
        limit: int = 20,
    ) -> list[MemoryDTO]:
        """Search memories scoped strictly to the authenticated user."""
        async with self._uow:
            items = await self._uow.memories.search_for_user(
                user_id,
                query=query,
                category=category,
                limit=limit,
            )
        return [_to_dto(item) for item in items]

    async def delete_memory(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> None:
        """Delete a memory owned by the authenticated user."""
        async with self._uow:
            deleted = await self._uow.memories.delete_for_user(memory_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Memory not found.")
            await self._uow.commit()
