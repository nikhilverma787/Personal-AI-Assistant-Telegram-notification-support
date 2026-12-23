"""Memory management application service enforcing user consent and isolation."""

from __future__ import annotations

import uuid

from app.application.dto.memory import MemoryDTO, SaveMemoryInput
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.core.exceptions import ResourceNotFoundError
from app.domain.memory.entities import Memory
from app.infrastructure.ai.embeddings import MockEmbeddingProvider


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
    """Use-case service for saving, hybrid-searching, and deleting authorised memories."""

    def __init__(
        self,
        uow: UnitOfWork,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self._uow = uow
        self._embeddings: EmbeddingProvider = embedding_provider or MockEmbeddingProvider()

    async def save_memory(self, user_id: uuid.UUID, payload: SaveMemoryInput) -> MemoryDTO:
        """Persist an explicitly user-authorised memory with semantic embedding."""
        memory = Memory(
            id=uuid.uuid4(),
            user_id=user_id,
            category=payload.category,
            content=payload.content,
            consent_metadata=payload.consent_metadata,
            embedding=None,
        )
        memory.embedding = (await self._embeddings.embed_query(memory.content)) or None
        async with self._uow:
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
        """Search memories using hybrid vector + FTS when query is supplied."""
        cleaned_query = query.strip() if query else None
        query_embedding = (
            (await self._embeddings.embed_query(cleaned_query)) or None if cleaned_query else None
        )
        async with self._uow:
            if cleaned_query:
                items = await self._uow.memories.hybrid_search_for_user(
                    user_id,
                    query=cleaned_query,
                    query_embedding=query_embedding,
                    category=category,
                    limit=limit,
                )
            else:
                items = await self._uow.memories.search_for_user(
                    user_id,
                    query=None,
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
