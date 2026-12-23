"""MCP contract tests using the official Python MCP client over Streamable HTTP."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from app.core.config import Settings
from app.core.security import create_access_token
from app.domain.users.entities import User
from app.mcp.server import build_authenticated_mcp_asgi, create_mcp_server
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, TextContent
from tests.unit.test_phase4_agent import _FullFakeUnitOfWork


def _tool_text(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


EXPECTED_MCP_TOOLS = {
    "create_task",
    "update_task",
    "complete_task",
    "delete_task",
    "list_tasks",
    "create_reminder",
    "cancel_reminder",
    "list_reminders",
    "search_memory",
    "save_memory",
    "search_knowledge",
    "save_knowledge_note",
}


def _build_mcp_test_app(
    *,
    uow: _FullFakeUnitOfWork,
    rate_limit_requests: int = 60,
) -> tuple[FastAPI, Settings]:
    settings = Settings(
        app_env="test",
        secret_key=SecretStr("mcp-contract-test-secret-key-at-least-32-chars"),
        ai_provider="mock",
        ai_model="mock-model",
        mcp_enabled=True,
        mcp_auth_token=SecretStr("static-mcp-test-token"),
    )
    mcp_server = create_mcp_server()
    mcp_asgi, _ = build_authenticated_mcp_asgi(
        mcp=mcp_server,
        settings=settings,
        uow_factory=lambda: uow,
        rate_limit_requests=rate_limit_requests,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(lifespan=lifespan)
    app.mount("/mcp", mcp_asgi)
    return app, settings


async def _seed_two_users(
    uow: _FullFakeUnitOfWork, settings: Settings
) -> tuple[uuid.UUID, str, uuid.UUID, str]:
    alice_id = uuid.uuid4()
    bob_id = uuid.uuid4()
    async with uow:
        await uow.users.create(User(id=alice_id, email="alice@mcp.test", password_hash="h"))
        await uow.users.create(User(id=bob_id, email="bob@mcp.test", password_hash="h"))
        await uow.commit()

    alice_jwt = create_access_token(
        subject=str(alice_id),
        secret_key=settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    bob_jwt = create_access_token(
        subject=str(bob_id),
        secret_key=settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return alice_id, alice_jwt, bob_id, bob_jwt


@pytest.mark.asyncio
async def test_mcp_rejects_unauthenticated_and_enforces_rate_limit() -> None:
    uow = _FullFakeUnitOfWork()
    app, settings = _build_mcp_test_app(uow=uow, rate_limit_requests=2)
    _, alice_jwt, _, _ = await _seed_two_users(uow, settings)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            unauth = await client.post("/mcp/", json={})
            assert unauth.status_code == 401

            bad_token = await client.post(
                "/mcp/",
                headers={"Authorization": "Bearer wrong-token"},
                json={},
            )
            assert bad_token.status_code == 401

            # Exceed rate limit (limit=2)
            headers = {
                "Authorization": f"Bearer {alice_jwt}",
                "Accept": "application/json, text/event-stream",
            }
            r1 = await client.post(
                "/mcp/",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
            r2 = await client.post(
                "/mcp/",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            )
            r3 = await client.post(
                "/mcp/",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            )
            assert r1.status_code != 429
            assert r2.status_code != 429
            assert r3.status_code == 429


@pytest.mark.asyncio
async def test_mcp_discovery_invocation_validation_and_cross_user_isolation() -> None:
    uow = _FullFakeUnitOfWork()
    app, settings = _build_mcp_test_app(uow=uow)
    _, alice_jwt, _, bob_jwt = await _seed_two_users(uow, settings)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)

        async with (
            httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {alice_jwt}"},
            ) as alice_http,
            streamable_http_client("http://testserver/mcp/", http_client=alice_http) as (
                read_stream,
                write_stream,
                _,
            ),
            ClientSession(read_stream, write_stream) as alice_session,
        ):
            await alice_session.initialize()

            # 1. Discovery
            tools_res = await alice_session.list_tools()
            discovered_names = {t.name for t in tools_res.tools}
            assert discovered_names == EXPECTED_MCP_TOOLS

            # Verify required input schema on create_task
            create_task_tool = next(t for t in tools_res.tools if t.name == "create_task")
            assert "title" in create_task_tool.inputSchema.get("required", [])

            # 2. Invalid arguments rejected safely
            invalid_res = await alice_session.call_tool("create_task", {"title": "   "})
            assert invalid_res.isError is True

            # 3. Create, update, complete, list tasks via MCP
            created = await alice_session.call_tool(
                "create_task",
                {"title": "MCP Created Task", "priority": "high"},
            )
            assert created.isError is False
            created_payload = json.loads(_tool_text(created))
            task_id = created_payload["task"]["id"]

            listed = await alice_session.call_tool("list_tasks", {})
            listed_payload = json.loads(_tool_text(listed))
            assert listed_payload["count"] == 1

            # 4. Create reminder & save/search memory via MCP
            rem_time = (datetime.now(tz=UTC) + timedelta(hours=2)).isoformat()
            rem = await alice_session.call_tool(
                "create_reminder",
                {"title": "MCP Reminder", "scheduled_at": rem_time, "task_id": task_id},
            )
            assert rem.isError is False

            mem_saved = await alice_session.call_tool(
                "save_memory",
                {"category": "preference", "content": "Prefer concise task summaries"},
            )
            assert mem_saved.isError is False
            mem_search = await alice_session.call_tool("search_memory", {"query": "concise"})
            assert json.loads(_tool_text(mem_search))["count"] == 1

        # 5. Cross-user isolation via Bob's MCP session
        async with (
            httpx.AsyncClient(
                transport=transport,
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {bob_jwt}"},
            ) as bob_http,
            streamable_http_client("http://testserver/mcp/", http_client=bob_http) as (
                read_stream,
                write_stream,
                _,
            ),
            ClientSession(read_stream, write_stream) as bob_session,
        ):
            await bob_session.initialize()

            bob_tasks = await bob_session.call_tool("list_tasks", {})
            assert json.loads(_tool_text(bob_tasks))["count"] == 0

            hijack = await bob_session.call_tool("complete_task", {"task_id": task_id})
            assert hijack.isError is True
            assert "resource_not_found" in _tool_text(hijack)
