"""Knowledge base ingestion, chunking, and hybrid RAG retrieval service."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.application.dto.knowledge import (
    IngestDocumentInput,
    KnowledgeDocumentDTO,
    KnowledgeSearchHitDTO,
)
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.chunker import chunk_text, extract_text_from_upload
from app.core.exceptions import ResourceNotFoundError
from app.domain.knowledge.entities import KnowledgeChunk, KnowledgeDocument
from app.infrastructure.ai.embeddings import MockEmbeddingProvider


def _doc_to_dto(doc: KnowledgeDocument) -> KnowledgeDocumentDTO:
    return KnowledgeDocumentDTO(
        id=doc.id,
        user_id=doc.user_id,
        title=doc.title,
        source_type=doc.source_type,
        chunk_count=doc.chunk_count,
        metadata=dict(doc.metadata),
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


class KnowledgeService:
    """Manages personal RAG documents, chunk embeddings, and hybrid search."""

    def __init__(
        self,
        uow: UnitOfWork,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self._uow = uow
        self._embeddings: EmbeddingProvider = embedding_provider or MockEmbeddingProvider()

    async def ingest_document(
        self,
        user_id: uuid.UUID,
        payload: IngestDocumentInput,
    ) -> KnowledgeDocumentDTO:
        """Chunk, embed, and persist a knowledge document scoped to the user."""
        raw_chunks = chunk_text(payload.content)
        doc_id = uuid.uuid4()
        document = KnowledgeDocument(
            id=doc_id,
            user_id=user_id,
            title=payload.title,
            source_type=payload.source_type,
            content=payload.content,
            chunk_count=len(raw_chunks),
            metadata=dict(payload.metadata),
        )
        embeddings = await self._embeddings.embed_texts(raw_chunks)
        chunk_entities = [
            KnowledgeChunk(
                id=uuid.uuid4(),
                document_id=doc_id,
                user_id=user_id,
                chunk_index=idx,
                content=chunk_content,
                token_estimate=max(1, (len(chunk_content) + 3) // 4),
                embedding=(embeddings[idx] if idx < len(embeddings) and embeddings[idx] else None),
                metadata={"document_title": document.title, "source_type": document.source_type},
            )
            for idx, chunk_content in enumerate(raw_chunks)
        ]

        async with self._uow:
            created = await self._uow.knowledge.create_document_with_chunks(
                document, chunk_entities
            )
            await self._uow.commit()
        return _doc_to_dto(created)

    async def ingest_uploaded_file(
        self,
        user_id: uuid.UUID,
        *,
        filename: str,
        raw_bytes: bytes,
        title: str | None = None,
    ) -> KnowledgeDocumentDTO:
        """Extract text from an uploaded file and ingest it into the knowledge base."""
        source_type, text = extract_text_from_upload(filename=filename, raw_bytes=raw_bytes)
        resolved_title = (title or "").strip() or Path(filename).stem or "Untitled note"
        return await self.ingest_document(
            user_id,
            IngestDocumentInput(
                title=resolved_title[:255],
                content=text,
                source_type=source_type,
                metadata={"filename": Path(filename).name},
            ),
        )

    async def list_documents(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[KnowledgeDocumentDTO]:
        """List knowledge documents owned by the user."""
        async with self._uow:
            docs = await self._uow.knowledge.list_documents_for_user(
                user_id,
                limit=limit,
                offset=offset,
            )
        return [_doc_to_dto(doc) for doc in docs]

    async def delete_document(self, user_id: uuid.UUID, document_id: uuid.UUID) -> None:
        """Delete a document and cascade-remove all its embedded chunks."""
        async with self._uow:
            deleted = await self._uow.knowledge.delete_document_for_user(document_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Knowledge document not found.")
            await self._uow.commit()

    async def search(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        document_id: uuid.UUID | None = None,
        limit: int = 5,
    ) -> list[KnowledgeSearchHitDTO]:
        """Perform hybrid vector + full-text RRF search over the user's knowledge chunks."""
        cleaned = query.strip()
        if not cleaned:
            return []
        query_embedding = (await self._embeddings.embed_query(cleaned)) or None
        async with self._uow:
            hits = await self._uow.knowledge.hybrid_search_chunks(
                user_id,
                query=cleaned,
                query_embedding=query_embedding,
                document_id=document_id,
                limit=limit,
            )
        return [
            KnowledgeSearchHitDTO(
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                document_title=hit.document_title,
                chunk_index=hit.chunk_index,
                content=hit.content,
                score=hit.score,
                match_type=hit.match_type,
            )
            for hit in hits
        ]
