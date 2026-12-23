"""SQLAlchemy implementation of MemoryRepository."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.interfaces.embedding_provider import EMBEDDING_DIMENSIONS
from app.domain.memory.entities import Memory
from app.infrastructure.database.models import MemoryModel
from app.infrastructure.repositories.knowledge_repository import _format_pgvector_literal


def _to_domain(model: MemoryModel) -> Memory:
    return Memory(
        id=model.id,
        user_id=model.user_id,
        category=model.category,
        content=model.content,
        consent_metadata=dict(model.consent_metadata),
        embedding=list(model.embedding) if model.embedding is not None else None,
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
            embedding=list(memory.embedding) if memory.embedding is not None else None,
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

    async def hybrid_search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        category: str | None = None,
        limit: int = 10,
    ) -> Sequence[Memory]:
        """Search user memories via pgvector cosine similarity + FTS Reciprocal Rank Fusion."""
        cleaned = query.strip()
        if not cleaned:
            return await self.search_for_user(user_id, category=category, limit=limit)

        escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        ilike_pattern = f"%{escaped}%"
        candidate_limit = max(limit * 4, 20)
        cat_filter = "AND m.category = :category" if category else ""

        params: dict[str, object] = {
            "user_id": user_id,
            "query": cleaned,
            "ilike_pattern": ilike_pattern,
            "candidate_limit": candidate_limit,
            "limit": limit,
        }
        if category:
            params["category"] = category.strip().lower()

        if query_embedding:
            params["qvec"] = _format_pgvector_literal(query_embedding)
            vec_type = f"vector({EMBEDDING_DIMENSIONS})"
            sql = text(
                f"""
                WITH vec_hits AS (
                    SELECT m.id,
                           ROW_NUMBER() OVER (
                               ORDER BY m.embedding <=> CAST(:qvec AS {vec_type})
                           ) AS v_rank
                    FROM memories m
                    WHERE m.user_id = :user_id
                      AND m.embedding IS NOT NULL
                      AND m.embedding <=> CAST(:qvec AS {vec_type}) <= 0.80
                      {cat_filter}
                    ORDER BY m.embedding <=> CAST(:qvec AS {vec_type})
                    LIMIT :candidate_limit
                ),
                fts_hits AS (
                    SELECT m.id,
                           ROW_NUMBER() OVER (
                               ORDER BY ts_rank_cd(
                                   to_tsvector('english', m.content),
                                   websearch_to_tsquery('english', :query)
                               ) DESC,
                               m.created_at DESC
                           ) AS f_rank
                    FROM memories m
                    WHERE m.user_id = :user_id
                      {cat_filter}
                      AND (
                          to_tsvector('english', m.content)
                              @@ websearch_to_tsquery('english', :query)
                          OR m.content ILIKE :ilike_pattern ESCAPE '\\'
                      )
                    ORDER BY f_rank ASC
                    LIMIT :candidate_limit
                ),
                fused AS (
                    SELECT COALESCE(v.id, f.id) AS mem_id,
                           (
                               COALESCE(1.0 / (60.0 + v.v_rank), 0.0)
                               + COALESCE(1.0 / (60.0 + f.f_rank), 0.0)
                           ) AS rrf_score
                    FROM vec_hits v
                    FULL OUTER JOIN fts_hits f ON v.id = f.id
                )
                SELECT m.id
                FROM fused
                JOIN memories m ON m.id = fused.mem_id
                ORDER BY fused.rrf_score DESC, m.created_at DESC
                LIMIT :limit
                """
            )
            rows = (await self._session.execute(sql, params)).all()
            ids = [row[0] for row in rows]
            if not ids:
                return []
            order_map = {mid: idx for idx, mid in enumerate(ids)}
            models = (
                await self._session.scalars(
                    select(MemoryModel).where(
                        MemoryModel.user_id == user_id,
                        MemoryModel.id.in_(ids),
                    )
                )
            ).all()
            sorted_models = sorted(models, key=lambda row: order_map.get(row.id, 9999))
            return [_to_domain(row) for row in sorted_models]

        return await self.search_for_user(
            user_id,
            query=cleaned,
            category=category,
            limit=limit,
        )

    async def delete_for_user(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        stmt = delete(MemoryModel).where(
            MemoryModel.id == memory_id,
            MemoryModel.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount and result.rowcount > 0)
