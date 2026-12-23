"""Embedding providers (Gemini + deterministic local hash projection) and similarity utils."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from collections.abc import Sequence

import httpx

from app.application.interfaces.embedding_provider import EMBEDDING_DIMENSIONS, EmbeddingProvider
from app.core.config import Settings
from app.core.exceptions import ProviderError

logger = logging.getLogger("app.ai.embeddings")
_WORD_RE = re.compile(r"[a-z0-9]{2,}")


def cosine_similarity(vec_a: Sequence[float] | None, vec_b: Sequence[float] | None) -> float:
    """Compute cosine similarity safely between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0.0:
        return vec
    return [x / norm for x in vec]


class MockEmbeddingProvider:
    """Deterministic zero-network embedding generator using signed token/trigram hashing."""

    def __init__(self, *, dimensions: int = EMBEDDING_DIMENSIONS) -> None:
        self._dimensions = dimensions

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self._dimensions
        lowered = text.lower()
        tokens = _WORD_RE.findall(lowered)
        features: list[tuple[str, float]] = [(tok, 1.5) for tok in tokens]
        for tok in tokens:
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"tri:{tok[i : i + 3]}", 0.5))

        if not features:
            features = [(lowered or "empty", 1.0)]

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dimensions
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight
        return _l2_normalize(vec)

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed_single(t) for t in texts]

    async def embed_query(self, query: str) -> list[float]:
        return self._embed_single(query)


class GeminiEmbeddingProvider:
    """Google Gemini REST API embedding adapter with safe fallback on transient failures."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-embedding-001",
        dimensions: int = EMBEDDING_DIMENSIONS,
        timeout_seconds: float = 15.0,
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key.strip():
            raise ValueError("GEMINI_API_KEY must not be empty.")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._timeout_seconds = timeout_seconds
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def dimensions(self) -> int:
        return self._dimensions

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        url = f"{self._base_url}/models/{self._model}:batchEmbedContents"
        all_vectors: list[list[float]] = []
        batch_size = 100

        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            for start in range(0, len(texts), batch_size):
                batch = texts[start : start + batch_size]
                requests_payload = [
                    {
                        "model": f"models/{self._model}",
                        "content": {"parts": [{"text": text}]},
                        "taskType": "RETRIEVAL_DOCUMENT",
                        "outputDimensionality": self._dimensions,
                    }
                    for text in batch
                ]
                try:
                    response = await client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json={"requests": requests_payload},
                    )
                except httpx.HTTPError as exc:
                    raise ProviderError(
                        f"Gemini embedding request failed: {type(exc).__name__}."
                    ) from exc

                if response.status_code >= 400:
                    raise ProviderError(
                        f"Gemini embedding rejected request ({response.status_code})."
                    )

                try:
                    data = response.json()
                except ValueError as exc:
                    raise ProviderError("Gemini embedding returned invalid JSON response.") from exc
                embeddings = data.get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(batch):
                    raise ProviderError("Gemini embedding response returned unexpected shape.")
                for item in embeddings:
                    values = item.get("values") if isinstance(item, dict) else None
                    if not isinstance(values, list) or len(values) != self._dimensions:
                        raise ProviderError("Gemini embedding vector dimension mismatch.")
                    all_vectors.append(_l2_normalize([float(v) for v in values]))
        return all_vectors

    async def embed_query(self, query: str) -> list[float]:
        url = f"{self._base_url}/models/{self._model}:embedContent"
        payload = {
            "model": f"models/{self._model}",
            "content": {"parts": [{"text": query}]},
            "taskType": "RETRIEVAL_QUERY",
            "outputDimensionality": self._dimensions,
        }
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": self._api_key},
                    json=payload,
                )
        except httpx.HTTPError as exc:
            raise ProviderError(f"Gemini query embedding failed: {type(exc).__name__}.") from exc

        if response.status_code >= 400:
            raise ProviderError(
                f"Gemini query embedding rejected request ({response.status_code})."
            )

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("Gemini query embedding returned invalid JSON response.") from exc
        emb = data.get("embedding")
        values = emb.get("values") if isinstance(emb, dict) else None
        if not isinstance(values, list) or len(values) != self._dimensions:
            raise ProviderError("Gemini query embedding dimension mismatch.")
        return _l2_normalize([float(v) for v in values])


class ResilientEmbeddingProvider:
    """Wraps a primary EmbeddingProvider and falls back cleanly to FTS-only on error.

    Returning empty vectors prevents mixing incompatible vector spaces (e.g. local hash
    projections vs. Gemini embeddings) inside the same pgvector column.
    """

    def __init__(
        self,
        primary: EmbeddingProvider,
        fallback: EmbeddingProvider | None = None,
    ) -> None:
        self._primary = primary
        self._fallback = fallback

    @property
    def provider_name(self) -> str:
        return self._primary.provider_name

    @property
    def dimensions(self) -> int:
        return self._primary.dimensions

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            return await self._primary.embed_texts(texts)
        except Exception as exc:
            logger.warning(
                "Primary embedding provider failed; storing chunks without vectors (FTS fallback)",
                extra={"provider": self._primary.provider_name, "error": str(exc)},
            )
            return []

    async def embed_query(self, query: str) -> list[float]:
        try:
            return await self._primary.embed_query(query)
        except Exception as exc:
            logger.warning(
                "Primary query embedding failed; using FTS-only retrieval for this query",
                extra={"provider": self._primary.provider_name, "error": str(exc)},
            )
            return []


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Use Gemini embeddings whenever GEMINI_API_KEY is set (outside mock); else local fallback."""
    local_fallback = MockEmbeddingProvider(dimensions=EMBEDDING_DIMENSIONS)
    gemini_key = (
        settings.gemini_api_key.get_secret_value().strip() if settings.gemini_api_key else ""
    )
    if settings.ai_provider != "mock" and gemini_key:
        logger.info(
            "Embedding provider configured",
            extra={"provider": "gemini", "model": settings.embedding_model, "fallback": "fts_only"},
        )
        primary = GeminiEmbeddingProvider(
            api_key=gemini_key,
            model=settings.embedding_model,
            dimensions=EMBEDDING_DIMENSIONS,
            timeout_seconds=settings.ai_timeout_seconds,
        )
        return ResilientEmbeddingProvider(primary=primary)

    logger.info(
        "No embedding API key configured; using local deterministic embeddings with PostgreSQL FTS",
        extra={"provider": "mock", "dimensions": EMBEDDING_DIMENSIONS},
    )
    return local_fallback
