"""Application DTOs for Knowledge Base (RAG) ingestion and hybrid retrieval."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class IngestDocumentInput(BaseModel):
    """Input payload for ingesting text or markdown into the personal knowledge base."""

    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=500_000)
    source_type: str = Field(default="note", max_length=32)
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeDocumentDTO(BaseModel):
    """Output DTO for a knowledge base document."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    source_type: str
    chunk_count: int
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class KnowledgeSearchHitDTO(BaseModel):
    """Output DTO for a ranked hybrid RAG chunk match."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    score: float
    match_type: str
