# Personal AI Assistant — Feature Walkthrough

This walkthrough showcases the end-to-end features verified against a live PostgreSQL 16 database, FastAPI backend, controlled LangGraph agent, and React + MobX dashboard.

## Live Browser Walkthrough (GIF & Video)

![Personal AI Assistant End-to-End Walkthrough](./assets/feature-walkthrough.gif)

- Download / play full MP4 recording: [feature-walkthrough.mp4](./assets/feature-walkthrough.mp4)

## Step-by-Step Feature Tour

1. **Protected Routes & Authentication (`/login`)**
   - Unauthenticated access to `/tasks`, `/reminders`, `/assistant`, or `/settings` redirects immediately to `/login`.
   - Invalid credentials display safe, structured error messages without exposing stack traces.
   - New users register with email, password (PBKDF2-HMAC-SHA256), display name, and IANA timezone.

2. **Dashboard Overview (`/`)**
   - Displays live pending/in-progress/completed task counts, scheduled/delivered/failed reminder counts, and real-time API/PostgreSQL health readiness badges.
   - Shows a guided empty state for new workspaces and recoverable alerts on transient API errors.

3. **Task Management (`/tasks`)**
   - Create tasks with title, description, priority (`low`, `medium`, `high`, `urgent`), and timezone-aware due date.
   - Edit task details inline, search by keyword, filter by status/priority, mark complete, and delete via an explicit confirmation dialog.

4. **Reminder Management (`/reminders`)**
   - Validates required scheduled date/time client-side and normalises to UTC on the backend.
   - Supports rescheduling and cancellation with confirmation dialogs, displaying times in the user's configured timezone.
   - Scheduled reminders are claimed atomically by PostgreSQL (`FOR UPDATE SKIP LOCKED`) via `/internal/reminders/dispatch` and delivered to Telegram idempotently.

5. **Controlled AI Assistant Chat & Activity (`/assistant`, `/activity`)**
   - Natural-language messages route through the bounded LangGraph workflow (`load_context -> classify_intent -> plan_action -> check_permissions -> [request_confirmation | execute_tools] -> validate_result -> compose_response -> save_execution`).
   - Displays tool execution badges (`tool_name`, status, latency) and persists full conversation & agent-run history in PostgreSQL across page reloads.

6. **Telegram Linking, Authorised Memories & MCP (`/settings`, `/mcp`)**
   - Generate one-time `/link <CODE>` tokens to connect Telegram chats to the same LangGraph assistant.
   - Save and delete explicitly user-consented preference memories.
   - Expose all 10 approved tools via Streamable HTTP MCP at `/mcp` with Bearer authentication, rate limiting, and strict per-user isolation.
