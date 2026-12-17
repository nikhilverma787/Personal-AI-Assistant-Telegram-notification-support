# MCP Server & Tool Contracts

The backend exposes approved assistant capabilities over Streamable HTTP at `/mcp` using the official Python MCP SDK (`FastMCP`).

## Authentication & Security

- Every request to `/mcp` passes through `MCPAuthMiddleware` ([server.py](../backend/app/mcp/server.py)).
- Supports:
  - User JWT Bearer token (`Authorization: Bearer <jwt>`).
  - Configured `MCP_AUTH_TOKEN` paired with a verified `X-User-ID` header.
- Enforces per-user sliding-window rate limiting (`429 Too Many Requests`).
- Tool schemas never accept `user_id`; verified user identity is propagated via `contextvars`.
- Every tool delegates directly to shared application services (`TaskService`, `ReminderService`, `MemoryService`).

## Registered Tools

| Tool | Description |
|---|---|
| `create_task` | Create a task for the authenticated user |
| `update_task` | Update title, description, status, priority, or due date |
| `complete_task` | Mark a task completed |
| `delete_task` | Permanently delete a task |
| `list_tasks` | List or search user tasks |
| `create_reminder` | Schedule a timezone-aware reminder |
| `cancel_reminder` | Cancel an active scheduled reminder |
| `list_reminders` | List user reminders |
| `search_memory` | Search explicitly authorised memories |
| `save_memory` | Save a user-authorised preference or memory |
