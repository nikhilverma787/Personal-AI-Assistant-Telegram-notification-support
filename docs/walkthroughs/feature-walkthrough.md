# Personal AI Assistant — Feature Walkthrough

This walkthrough showcases the end-to-end features verified against a live PostgreSQL 16 database, FastAPI backend, controlled LangGraph agent, and React + MobX sidebar workspace.

## Live Browser Walkthrough (GIF & Video)

![Personal AI Assistant End-to-End Walkthrough](./assets/feature-walkthrough.gif)

<video src="./assets/feature-walkthrough.mp4" controls muted playsinline width="100%"></video>

- Direct MP4 recording: [feature-walkthrough.mp4](./assets/feature-walkthrough.mp4)

## Step-by-Step Feature Tour

1. **Protected Routes & Authentication (`/login`)**
   - Unauthenticated access to `/tasks`, `/reminders`, `/assistant`, `/activity`, or `/settings` redirects immediately to `/login`.
   - Invalid credentials display safe, structured error messages without exposing stack traces.
   - New users register with email, password (PBKDF2-HMAC-SHA256), display name, and IANA timezone.

2. **Persistent Left Sidebar Workspace (`PageShell`)**
   - Desktop sticky sidebar (`Dashboard`, `Tasks`, `Reminders`, `Assistant`, `Activity`, `Settings`) plus responsive mobile slide-over drawer.
   - Displays user display name, configured timezone, and live `Telegram linked` / `Link Telegram` status pill.
   - Automatically resets all user-scoped MobX stores on sign-out or session expiry to prevent cross-account data leaks.

3. **Dashboard Overview (`/`)**
   - Displays live pending/in-progress/completed task counts, scheduled/delivered/failed reminder counts, quick-navigation links, and real-time API/PostgreSQL health readiness badges.

4. **Task Management (`/tasks`)**
   - Create tasks with title, description, priority (`low`, `medium`, `high`, `urgent`), and timezone-aware due date.
   - Edit task details inline, search with escaped `ILIKE` matching, filter by status/priority, mark complete, and delete via an accessible confirmation dialog (`Escape` supported).

5. **Reminder Management (`/reminders`)**
   - Quick schedule presets (`+2 min`, `+15 min`, `+1 hr`), inline date validation, rescheduling, and cancellation with confirmation dialogs.
   - Scheduled reminders are claimed atomically by PostgreSQL (`FOR UPDATE SKIP LOCKED`) via `/internal/reminders/dispatch` and delivered to Telegram with formatted local timestamps and linked task context.

6. **Controlled LangGraph AI Assistant Chat & Activity (`/assistant`, `/activity`)**
   - Auto-scrolling chat with quick-start prompts, live thinking indicator, and a multi-step LangGraph workflow (`list_tasks -> complete_task`) bounded by `ai_context_token_budget` and `ai_run_token_budget`.
   - Displays tool execution badges (`tool_name`, status, latency) and live token usage (`total_tokens / token_budget`) on both Assistant Chat and Agent Activity audit cards.

7. **Two-Way Telegram, Authorised Memories & MCP (`/settings`, `/mcp`)**
   - Generate one-time `/link <CODE>` tokens with one-click copy and `Verify & Link Telegram` status sync.
   - Supports zero-polling push webhooks (`POST /api/v1/telegram/webhook`) with retry/dead-letter lifecycle and `YES`/`NO` phone confirmation replies.
   - Save and delete explicitly user-consented preference memories, and expose all 10 approved tools via Streamable HTTP MCP at `/mcp`.
