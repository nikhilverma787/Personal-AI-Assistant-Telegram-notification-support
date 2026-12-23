"""Knowledge base (RAG) and episodic summary domain entities."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.exceptions import DomainValidationError

ALLOWED_SOURCE_TYPES: frozenset[str] = frozenset({"note", "text", "markdown", "json", "csv", "pdf"})


@dataclass(slots=True)
class KnowledgeDocument:
    """User-owned document ingested into the personal knowledge base."""

    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    content: str
    source_type: str = "note"
    chunk_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        cleaned_title = self.title.strip()
        cleaned_content = self.content.strip()
        cleaned_source = self.source_type.strip().lower() or "note"
        if not cleaned_title:
            raise DomainValidationError("Document title must not be empty.")
        if len(cleaned_title) > 255:
            raise DomainValidationError("Document title must not exceed 255 characters.")
        if not cleaned_content:
            raise DomainValidationError("Document content must not be empty.")
        if cleaned_source not in ALLOWED_SOURCE_TYPES:
            raise DomainValidationError(f"Unsupported knowledge source_type '{cleaned_source}'.")
        self.title = cleaned_title
        self.content = cleaned_content
        self.source_type = cleaned_source


@dataclass(slots=True)
class KnowledgeChunk:
    """Embedded chunk belonging to a KnowledgeDocument."""

    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    chunk_index: int
    content: str
    token_estimate: int
    embedding: list[float] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))

    def __post_init__(self) -> None:
        cleaned = self.content.strip()
        if not cleaned:
            raise DomainValidationError("Knowledge chunk content must not be empty.")
        if self.chunk_index < 0:
            raise DomainValidationError("Chunk index must be non-negative.")
        self.content = cleaned


@dataclass(frozen=True, slots=True)
class KnowledgeSearchHit:
    """Ranked chunk returned from hybrid vector + full-text retrieval."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    score: float
    match_type: str


@dataclass(slots=True)
class ConversationSummary:
    """Rolling episodic summary for long-running conversations."""

    id: uuid.UUID
    conversation_id: uuid.UUID
    user_id: uuid.UUID
    summary: str
    messages_covered: int
    updated_at: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
