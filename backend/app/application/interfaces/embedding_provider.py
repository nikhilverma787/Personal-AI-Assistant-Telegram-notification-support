"""Provider-agnostic embedding generation contract for RAG and semantic memory."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

EMBEDDING_DIMENSIONS = 768


class EmbeddingProvider(Protocol):
    """Generates fixed-dimension dense vector embeddings for documents and queries."""

    @property
    def provider_name(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, query: str) -> list[float]: ...
