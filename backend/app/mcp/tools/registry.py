"""MCP tool registrations delegating directly to AssistantToolExecutor."""

from __future__ import annotations

import contextvars
import logging
import uuid
from collections.abc import Callable
from typing import Any

from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.application.services.assistant_tools import AssistantToolExecutor
from app.core.exceptions import ApplicationError
from app.domain.exceptions import DomainError
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

logger = logging.getLogger("app.mcp.tools")

mcp_user_id_ctx: contextvars.ContextVar[uuid.UUID | None] = contextvars.ContextVar(
    "mcp_user_id", default=None
)
mcp_user_timezone_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "mcp_user_timezone", default="UTC"
)
mcp_uow_factory_ctx: contextvars.ContextVar[Callable[[], UnitOfWork] | None] = (
    contextvars.ContextVar("mcp_uow_factory", default=None)
)
mcp_embedding_provider_ctx: contextvars.ContextVar[EmbeddingProvider | None] = (
    contextvars.ContextVar("mcp_embedding_provider", default=None)
)


async def _execute_mcp_tool(tool_name: str, raw_args: dict[str, Any]) -> dict[str, Any]:
    user_id = mcp_user_id_ctx.get()
    user_timezone = mcp_user_timezone_ctx.get()
    uow_factory = mcp_uow_factory_ctx.get()
    embedding_provider = mcp_embedding_provider_ctx.get()
    if user_id is None or uow_factory is None:
        raise ToolError("Unauthenticated MCP request context.")

    executor = AssistantToolExecutor(
        uow_factory(),
        embedding_provider=embedding_provider,
    )
    try:
        return await executor.execute(
            user_id=user_id,
            tool_name=tool_name,
            raw_args=raw_args,
            user_timezone=user_timezone,
        )
    except (ApplicationError, DomainError) as exc:
        logger.warning(
            "MCP tool rejected request",
            extra={"tool_name": tool_name, "error_code": exc.code, "user_id": str(user_id)},
        )
        raise ToolError(f"{exc.code}: {exc.message}") from exc
    except Exception as exc:
        logger.exception(
            "Unexpected MCP tool failure",
            extra={"tool_name": tool_name, "exception_type": type(exc).__name__},
        )
        raise ToolError("internal_error: Tool execution failed.") from exc


def register_mcp_tools(mcp: FastMCP) -> None:
    """Register all approved Personal AI Assistant tools on the FastMCP server."""

    @mcp.tool(description="Create a task for the authenticated user.")
    async def create_task(
        title: str,
        description: str = "",
        priority: str = "medium",
        due_at: str | None = None,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "create_task",
            {
                "title": title,
                "description": description,
                "priority": priority,
                "due_at": due_at,
            },
        )

    @mcp.tool(description="Update an existing task owned by the authenticated user.")
    async def update_task(
        task_id: str,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        due_at: str | None = None,
        clear_due_at: bool = False,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "update_task",
            {
                "task_id": task_id,
                "title": title,
                "description": description,
                "status": status,
                "priority": priority,
                "due_at": due_at,
                "clear_due_at": clear_due_at,
            },
        )

    @mcp.tool(description="Mark a task owned by the authenticated user as completed.")
    async def complete_task(task_id: str) -> dict[str, Any]:
        return await _execute_mcp_tool("complete_task", {"task_id": task_id})

    @mcp.tool(description="Delete a task owned by the authenticated user.")
    async def delete_task(task_id: str) -> dict[str, Any]:
        return await _execute_mcp_tool("delete_task", {"task_id": task_id})

    @mcp.tool(description="List tasks owned by the authenticated user.")
    async def list_tasks(
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "list_tasks",
            {
                "status": status,
                "priority": priority,
                "search": search,
                "limit": limit,
            },
        )

    @mcp.tool(description="Schedule a reminder at a timezone-aware ISO-8601 timestamp.")
    async def create_reminder(
        title: str,
        scheduled_at: str,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "create_reminder",
            {
                "title": title,
                "scheduled_at": scheduled_at,
                "task_id": task_id,
            },
        )

    @mcp.tool(description="Cancel an active scheduled reminder owned by the user.")
    async def cancel_reminder(reminder_id: str) -> dict[str, Any]:
        return await _execute_mcp_tool("cancel_reminder", {"reminder_id": reminder_id})

    @mcp.tool(description="List reminders owned by the authenticated user.")
    async def list_reminders(
        status: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "list_reminders",
            {"status": status, "limit": limit},
        )

    @mcp.tool(description="Search user-authorised memories and preferences.")
    async def search_memory(
        query: str | None = None,
        category: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "search_memory",
            {"query": query, "category": category, "limit": limit},
        )

    @mcp.tool(description="Save an explicitly user-authorised preference or memory.")
    async def save_memory(
        category: str,
        content: str,
        consented: bool = True,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "save_memory",
            {"category": category, "content": content, "consented": consented},
        )

    @mcp.tool(description="Hybrid vector + full-text search across the user's knowledge base.")
    async def search_knowledge(
        query: str,
        document_id: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "search_knowledge",
            {"query": query, "document_id": document_id, "limit": limit},
        )

    @mcp.tool(description="Save and index a note or reference text into the knowledge base.")
    async def save_knowledge_note(
        title: str,
        content: str,
    ) -> dict[str, Any]:
        return await _execute_mcp_tool(
            "save_knowledge_note",
            {"title": title, "content": content},
        )
