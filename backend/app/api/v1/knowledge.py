"""Knowledge base (RAG) REST endpoints for document ingestion and hybrid retrieval."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from app.application.dto.auth import UserDTO
from app.application.dto.knowledge import (
    IngestDocumentInput,
    KnowledgeDocumentDTO,
    KnowledgeSearchHitDTO,
)
from app.application.services.chunker import MAX_UPLOAD_BYTES
from app.application.services.knowledge_service import KnowledgeService
from app.core.dependencies import get_current_user, get_knowledge_service
from app.core.exceptions import ValidationError

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.get("/documents", response_model=list[KnowledgeDocumentDTO])
async def list_knowledge_documents(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: UserDTO = Depends(get_current_user),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> list[KnowledgeDocumentDTO]:
    """List personal knowledge documents owned by the authenticated user."""
    return await knowledge_service.list_documents(
        current_user.id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/documents",
    response_model=KnowledgeDocumentDTO,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_knowledge_document(
    payload: IngestDocumentInput,
    current_user: UserDTO = Depends(get_current_user),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentDTO:
    """Ingest a text or markdown note, chunk it, and store embeddings for hybrid RAG."""
    return await knowledge_service.ingest_document(current_user.id, payload)


@router.post(
    "/upload",
    response_model=KnowledgeDocumentDTO,
    status_code=status.HTTP_201_CREATED,
)
async def upload_knowledge_file(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    current_user: UserDTO = Depends(get_current_user),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> KnowledgeDocumentDTO:
    """Upload a .txt, .md, .csv, .json, or text-PDF file into the personal knowledge base."""
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValidationError(
            f"Uploaded file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB limit."
        )
    return await knowledge_service.ingest_uploaded_file(
        current_user.id,
        filename=file.filename or "note.txt",
        raw_bytes=raw_bytes,
        title=title,
    )


@router.get("/search", response_model=list[KnowledgeSearchHitDTO])
async def search_knowledge_base(
    query: str = Query(min_length=1, max_length=300),
    document_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=20),
    current_user: UserDTO = Depends(get_current_user),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> list[KnowledgeSearchHitDTO]:
    """Run hybrid pgvector + full-text RRF search over the authenticated user's knowledge."""
    return await knowledge_service.search(
        current_user.id,
        query=query,
        document_id=document_id,
        limit=limit,
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_document(
    document_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    knowledge_service: KnowledgeService = Depends(get_knowledge_service),
) -> Response:
    """Delete a knowledge document and all its chunks."""
    await knowledge_service.delete_document(current_user.id, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
