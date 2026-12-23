"""SQLAlchemy implementation of KnowledgeRepository with pgvector + FTS hybrid RRF search."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.interfaces.embedding_provider import EMBEDDING_DIMENSIONS
from app.domain.knowledge.entities import (
    ConversationSummary,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSearchHit,
)
from app.infrastructure.database.models import (
    ConversationSummaryModel,
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
)


def _doc_to_domain(model: KnowledgeDocumentModel) -> KnowledgeDocument:
    return KnowledgeDocument(
        id=model.id,
        user_id=model.user_id,
        title=model.title,
        source_type=model.source_type,
        content=model.content,
        chunk_count=model.chunk_count,
        metadata=dict(model.metadata_json),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _summary_to_domain(model: ConversationSummaryModel) -> ConversationSummary:
    return ConversationSummary(
        id=model.id,
        conversation_id=model.conversation_id,
        user_id=model.user_id,
        summary=model.summary,
        messages_covered=model.messages_covered,
        updated_at=model.updated_at,
    )


def _format_pgvector_literal(embedding: Sequence[float]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in embedding) + "]"


class SqlAlchemyKnowledgeRepository:
    """PostgreSQL + pgvector repository for RAG knowledge documents, chunks, and summaries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_document_with_chunks(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[KnowledgeChunk],
    ) -> KnowledgeDocument:
        doc_model = KnowledgeDocumentModel(
            id=document.id,
            user_id=document.user_id,
            title=document.title,
            source_type=document.source_type,
            content=document.content,
            chunk_count=len(chunks),
            metadata_json=dict(document.metadata),
            created_at=document.created_at,
            updated_at=document.updated_at,
        )
        self._session.add(doc_model)
        await self._session.flush()

        for chunk in chunks:
            self._session.add(
                KnowledgeChunkModel(
                    id=chunk.id,
                    document_id=document.id,
                    user_id=chunk.user_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    token_estimate=chunk.token_estimate,
                    embedding=list(chunk.embedding) if chunk.embedding is not None else None,
                    metadata_json=dict(chunk.metadata),
                    created_at=chunk.created_at,
                )
            )
        await self._session.flush()
        return _doc_to_domain(doc_model)

    async def list_documents_for_user(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[KnowledgeDocument]:
        stmt = (
            select(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.user_id == user_id)
            .order_by(KnowledgeDocumentModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.scalars(stmt)
        return [_doc_to_domain(row) for row in result.all()]

    async def get_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> KnowledgeDocument | None:
        stmt = select(KnowledgeDocumentModel).where(
            KnowledgeDocumentModel.id == document_id,
            KnowledgeDocumentModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _doc_to_domain(model) if model else None

    async def delete_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        stmt = delete(KnowledgeDocumentModel).where(
            KnowledgeDocumentModel.id == document_id,
            KnowledgeDocumentModel.user_id == user_id,
        )
        result = await self._session.execute(stmt)
        return bool(result.rowcount and result.rowcount > 0)

    async def hybrid_search_chunks(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        document_id: uuid.UUID | None = None,
        limit: int = 5,
    ) -> Sequence[KnowledgeSearchHit]:
        """Fuse pgvector cosine similarity and PostgreSQL FTS via Reciprocal Rank Fusion."""
        cleaned_query = query.strip()
        if not cleaned_query:
            return []

        escaped = cleaned_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        ilike_pattern = f"%{escaped}%"
        candidate_limit = max(limit * 4, 20)
        doc_filter = "AND c.document_id = :doc_id" if document_id is not None else ""

        params: dict[str, object] = {
            "user_id": user_id,
            "query": cleaned_query,
            "ilike_pattern": ilike_pattern,
            "candidate_limit": candidate_limit,
            "limit": limit,
        }
        if document_id is not None:
            params["doc_id"] = document_id

        if query_embedding:
            params["qvec"] = _format_pgvector_literal(query_embedding)
            vec_type = f"vector({EMBEDDING_DIMENSIONS})"
            sql = text(
                f"""
                WITH vec_hits AS (
                    SELECT c.id,
                           ROW_NUMBER() OVER (
                               ORDER BY c.embedding <=> CAST(:qvec AS {vec_type})
                           ) AS v_rank
                    FROM knowledge_chunks c
                    WHERE c.user_id = :user_id
                      AND c.embedding IS NOT NULL
                      AND c.embedding <=> CAST(:qvec AS {vec_type}) <= 0.80
                      {doc_filter}
                    ORDER BY c.embedding <=> CAST(:qvec AS {vec_type})
                    LIMIT :candidate_limit
                ),
                fts_hits AS (
                    SELECT c.id,
                           ROW_NUMBER() OVER (
                               ORDER BY ts_rank_cd(
                                   to_tsvector('english', c.content),
                                   websearch_to_tsquery('english', :query)
                               ) DESC,
                               c.chunk_index ASC
                           ) AS f_rank
                    FROM knowledge_chunks c
                    WHERE c.user_id = :user_id
                      {doc_filter}
                      AND (
                          to_tsvector('english', c.content)
                              @@ websearch_to_tsquery('english', :query)
                          OR c.content ILIKE :ilike_pattern ESCAPE '\\'
                      )
                    ORDER BY f_rank ASC
                    LIMIT :candidate_limit
                ),
                fused AS (
                    SELECT COALESCE(v.id, f.id) AS chunk_id,
                           (
                               COALESCE(1.0 / (60.0 + v.v_rank), 0.0)
                               + COALESCE(1.0 / (60.0 + f.f_rank), 0.0)
                           ) AS rrf_score,
                           CASE
                               WHEN v.id IS NOT NULL AND f.id IS NOT NULL THEN 'hybrid'
                               WHEN v.id IS NOT NULL THEN 'vector'
                               ELSE 'fts'
                           END AS match_type
                    FROM vec_hits v
                    FULL OUTER JOIN fts_hits f ON v.id = f.id
                )
                SELECT c.id,
                       c.document_id,
                       d.title AS document_title,
                       c.chunk_index,
                       c.content,
                       fused.rrf_score,
                       fused.match_type
                FROM fused
                JOIN knowledge_chunks c ON c.id = fused.chunk_id
                JOIN knowledge_documents d ON d.id = c.document_id
                ORDER BY fused.rrf_score DESC, c.chunk_index ASC
                LIMIT :limit
                """
            )
        else:
            sql = text(
                f"""
                SELECT c.id,
                       c.document_id,
                       d.title AS document_title,
                       c.chunk_index,
                       c.content,
                       ts_rank_cd(
                           to_tsvector('english', c.content),
                           websearch_to_tsquery('english', :query)
                       ) AS rrf_score,
                       'fts' AS match_type
                FROM knowledge_chunks c
                JOIN knowledge_documents d ON d.id = c.document_id
                WHERE c.user_id = :user_id
                  {doc_filter}
                  AND (
                      to_tsvector('english', c.content)
                          @@ websearch_to_tsquery('english', :query)
                      OR c.content ILIKE :ilike_pattern ESCAPE '\\'
                  )
                ORDER BY rrf_score DESC, c.chunk_index ASC
                LIMIT :limit
                """
            )

        rows = (await self._session.execute(sql, params)).all()
        return [
            KnowledgeSearchHit(
                chunk_id=row[0],
                document_id=row[1],
                document_title=str(row[2]),
                chunk_index=int(row[3]),
                content=str(row[4]),
                score=float(row[5]),
                match_type=str(row[6]),
            )
            for row in rows
        ]

    async def get_conversation_summary(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ConversationSummary | None:
        stmt = select(ConversationSummaryModel).where(
            ConversationSummaryModel.conversation_id == conversation_id,
            ConversationSummaryModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _summary_to_domain(model) if model else None

    async def upsert_conversation_summary(
        self,
        summary: ConversationSummary,
    ) -> ConversationSummary:
        insert_stmt = (
            pg_insert(ConversationSummaryModel)
            .values(
                id=summary.id,
                conversation_id=summary.conversation_id,
                user_id=summary.user_id,
                summary=summary.summary,
                messages_covered=summary.messages_covered,
                updated_at=summary.updated_at,
            )
            .on_conflict_do_update(
                index_elements=["conversation_id"],
                set_={
                    "summary": summary.summary,
                    "messages_covered": summary.messages_covered,
                    "updated_at": summary.updated_at,
                },
                where=ConversationSummaryModel.user_id == summary.user_id,
            )
            .returning(ConversationSummaryModel)
        )
        model = await self._session.scalar(insert_stmt)
        if model is None:
            existing = await self._session.scalar(
                select(ConversationSummaryModel).where(
                    ConversationSummaryModel.conversation_id == summary.conversation_id,
                    ConversationSummaryModel.user_id == summary.user_id,
                )
            )
            if existing is None:
                raise RuntimeError("Conversation summary upsert conflicted across users.")
            return _summary_to_domain(existing)
        return _summary_to_domain(model)
