"""Unit tests for Phase 3 Hybrid RAG, embeddings, chunking, episodic memory, and API."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from app.application.dto.chat import ChatRequestInput
from app.application.dto.knowledge import IngestDocumentInput
from app.application.dto.memory import SaveMemoryInput
from app.application.interfaces.ai_provider import AIResponse, ToolCall
from app.application.services.assistant_service import AssistantService
from app.application.services.chunker import chunk_text, extract_text_from_upload
from app.application.services.knowledge_service import KnowledgeService
from app.application.services.memory_service import MemoryService
from app.core.config import Settings
from app.core.dependencies import get_current_user, get_knowledge_service
from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.domain.conversations.entities import Channel, Message, MessageRole
from app.domain.users.entities import User
from app.infrastructure.ai.embeddings import (
    GeminiEmbeddingProvider,
    MockEmbeddingProvider,
    ResilientEmbeddingProvider,
    cosine_similarity,
    create_embedding_provider,
)
from app.infrastructure.ai.mock import MockAIProvider
from app.main import create_app
from tests.unit.test_phase4_agent import _FullFakeUnitOfWork


def test_chunk_text_and_upload_extraction() -> None:
    long_text = "\n\n".join(
        [f"Paragraph {i}: Onboarding checklist item number {i} for deployment." for i in range(30)]
    )
    chunks = chunk_text(long_text, max_chars=240, overlap_chars=40)
    assert len(chunks) > 3
    assert all(len(c) <= 240 for c in chunks)

    source_type, extracted = extract_text_from_upload(
        filename="runbook.md",
        raw_bytes=b"# Deployment\n\nAlways run alembic upgrade head before starting uvicorn.",
    )
    assert source_type == "markdown"
    assert "alembic upgrade head" in extracted

    with pytest.raises(ValidationError, match="Unsupported file type"):
        extract_text_from_upload(filename="photo.png", raw_bytes=b"123")


@pytest.mark.asyncio
async def test_embedding_providers_and_resilient_fallback() -> None:
    mock_emb = MockEmbeddingProvider()
    v1, v2, v3 = await mock_emb.embed_texts(
        [
            "Quarterly tax filing deadline and invoice checklist",
            "Quarterly tax deadline and accounting invoice notes",
            "Chocolate cake baking recipe with vanilla frosting",
        ]
    )
    assert len(v1) == 768
    assert cosine_similarity(v1, v2) > cosine_similarity(v1, v3)

    def gemini_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(":embedContent"):
            return httpx.Response(200, json={"embedding": {"values": [1.0] + [0.0] * 767}})
        return httpx.Response(200, json={"embeddings": [{"values": [0.5] + [0.0] * 767}]})

    gem = GeminiEmbeddingProvider(
        api_key="test-key",
        transport=httpx.MockTransport(gemini_handler),
    )
    doc_vecs = await gem.embed_texts(["Hello world"])
    q_vec = await gem.embed_query("Hello")
    assert len(doc_vecs[0]) == 768
    assert q_vec[0] == pytest.approx(1.0)

    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    resilient = ResilientEmbeddingProvider(
        primary=GeminiEmbeddingProvider(
            api_key="test-key",
            transport=httpx.MockTransport(failing_handler),
        ),
        fallback=mock_emb,
    )
    fallback_vec = await resilient.embed_query("Fallback test")
    assert fallback_vec == []
    fallback_docs = await resilient.embed_texts(["Doc A", "Doc B"])
    assert fallback_docs == []


@pytest.mark.asyncio
async def test_knowledge_service_hybrid_rag_and_user_isolation() -> None:
    uow = _FullFakeUnitOfWork()
    alice_id = uuid.uuid4()
    bob_id = uuid.uuid4()
    svc = KnowledgeService(uow=uow)

    doc = await svc.ingest_document(
        alice_id,
        IngestDocumentInput(
            title="Production Runbook",
            source_type="markdown",
            content=(
                "Supabase PostgreSQL uses session pooler port 5432 for IPv4 connections.\n\n"
                "Always keep REMINDER_WORKER_SECRET matching between Render and Cloudflare."
            ),
        ),
    )
    assert doc.chunk_count >= 1

    alice_hits = await svc.search(alice_id, query="Which port does Supabase session pooler use?")
    assert len(alice_hits) >= 1
    assert alice_hits[0].document_title == "Production Runbook"
    assert "5432" in alice_hits[0].content

    # Strict cross-user isolation
    bob_hits = await svc.search(bob_id, query="Supabase session pooler")
    assert bob_hits == []

    # Delete removes document cleanly
    await svc.delete_document(alice_id, doc.id)
    assert await svc.list_documents(alice_id) == []
    with pytest.raises(ResourceNotFoundError):
        await svc.delete_document(alice_id, doc.id)


@pytest.mark.asyncio
async def test_memory_semantic_search_and_rag_context_injection_in_agent() -> None:
    uow = _FullFakeUnitOfWork()
    uid = uuid.uuid4()
    async with uow:
        await uow.users.create(User(id=uid, email="rag@example.com", password_hash="hash"))
        await uow.commit()

    mem_svc = MemoryService(uow=uow)
    await mem_svc.save_memory(
        uid,
        SaveMemoryInput(
            category="preference",
            content="Morning standup meetings happen every weekday at 9:30 AM",
        ),
    )

    # Semantic/token overlap finds memory even without exact contiguous substring
    mem_hits = await mem_svc.search_memory(uid, query="standup weekday schedule")
    assert len(mem_hits) == 1

    knowledge_svc = KnowledgeService(uow=uow)
    await knowledge_svc.ingest_document(
        uid,
        IngestDocumentInput(
            title="Travel Policy",
            content="Company hotel reimbursement cap is $220 per night for domestic trips.",
        ),
    )

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="The hotel reimbursement cap is $220 per night (Source: Travel Policy).",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="k1",
                        name="search_knowledge",
                        arguments={"query": "reimbursement cap"},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Found $220 per night in Travel Policy.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    assistant = AssistantService(uow=uow, ai_provider=mock_ai)

    res = await assistant.handle_message(
        user_id=uid,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="What is the hotel reimbursement cap?"),
    )
    assert "Travel Policy" in res.response
    first_system_prompt = mock_ai.calls[0][0][0].content
    assert "Travel Policy" in first_system_prompt
    assert "$220 per night" in first_system_prompt

    # Explicit search_knowledge tool execution works end-to-end
    res_tool = await assistant.handle_message(
        user_id=uid,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Search my knowledge base for reimbursement cap"),
    )
    assert res_tool.tool_executions[0].tool_name == "search_knowledge"
    assert res_tool.tool_executions[0].status == "succeeded"

    # Long conversation triggers rolling episodic summary persistence
    conv_id = res.conversation_id
    async with uow:
        for idx in range(16):
            await uow.conversations.add_message(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=conv_id,
                    role=MessageRole.USER if idx % 2 == 0 else MessageRole.ASSISTANT,
                    content=f"Historical message #{idx} discussing quarterly roadmap goals.",
                )
            )
        await uow.commit()

    mock_ai.enqueue(
        AIResponse(content="Acknowledged long conversation.", provider="mock", model="mock-model")
    )
    await assistant.handle_message(
        user_id=uid,
        channel=Channel.WEB,
        payload=ChatRequestInput(conversation_id=conv_id, message="Summarize what we covered"),
    )
    async with uow:
        summary = await uow.knowledge.get_conversation_summary(conv_id, uid)
    assert summary is not None
    assert summary.messages_covered >= 16


@pytest.mark.asyncio
async def test_knowledge_api_endpoints_ingest_upload_search_delete() -> None:
    uow = _FullFakeUnitOfWork()
    uid = uuid.uuid4()
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("phase8-knowledge-api-secret-key-at-least-32"),
        ai_provider="mock",
        ai_model="mock-model",
        mcp_enabled=False,
    )
    app = create_app(settings)
    from app.application.dto.auth import UserDTO

    app.dependency_overrides[get_current_user] = lambda: UserDTO(
        id=uid,
        email="rag-api@example.com",
        display_name="RAG Tester",
        telegram_id=None,
        timezone="UTC",
        created_at=datetime.now(tz=UTC),
    )
    app.dependency_overrides[get_knowledge_service] = lambda: KnowledgeService(uow=uow)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        created = await client.post(
            "/api/v1/knowledge/documents",
            json={"title": "API Spec", "content": "Rate limit is 100 requests per minute."},
        )
        assert created.status_code == 201
        doc_id = created.json()["id"]

        uploaded = await client.post(
            "/api/v1/knowledge/upload",
            files={
                "file": ("notes.txt", b"Backup database every Sunday at 02:00 UTC.", "text/plain")
            },
            data={"title": "Backup Schedule"},
        )
        assert uploaded.status_code == 201

        listed = await client.get("/api/v1/knowledge/documents")
        assert listed.status_code == 200
        assert len(listed.json()) == 2

        searched = await client.get(
            "/api/v1/knowledge/search",
            params={"query": "Sunday database backup"},
        )
        assert searched.status_code == 200
        hits = searched.json()
        assert len(hits) >= 1
        assert hits[0]["document_title"] == "Backup Schedule"
        assert json.loads(json.dumps(hits[0]))["match_type"] in {"hybrid", "vector", "fts"}

        deleted = await client.delete(f"/api/v1/knowledge/documents/{doc_id}")
        assert deleted.status_code == 204


def test_embedding_provider_selection_with_and_without_key() -> None:
    no_key_groq = Settings(
        _env_file=None,
        app_env="test",
        ai_provider="groq",
        ai_model="llama-3.3-70b-versatile",
        groq_api_key=SecretStr("groq-only-key"),
    )
    assert isinstance(create_embedding_provider(no_key_groq), MockEmbeddingProvider)

    mock_with_key = Settings(
        _env_file=None,
        app_env="test",
        ai_provider="mock",
        ai_model="mock-model",
        gemini_api_key=SecretStr("gem-key"),
    )
    assert isinstance(create_embedding_provider(mock_with_key), MockEmbeddingProvider)

    groq_with_gem_key = Settings(
        _env_file=None,
        app_env="test",
        ai_provider="groq",
        ai_model="llama-3.3-70b-versatile",
        groq_api_key=SecretStr("groq-only-key"),
        gemini_api_key=SecretStr("gem-key"),
    )
    selected_groq = create_embedding_provider(groq_with_gem_key)
    assert isinstance(selected_groq, ResilientEmbeddingProvider)
    assert selected_groq.provider_name == "gemini"

    gem_with_key = Settings(
        _env_file=None,
        app_env="test",
        ai_provider="gemini",
        ai_model="gemini-2.5-flash",
        gemini_api_key=SecretStr("gem-key"),
    )
    selected_gem = create_embedding_provider(gem_with_key)
    assert isinstance(selected_gem, ResilientEmbeddingProvider)
    assert selected_gem.provider_name == "gemini"
