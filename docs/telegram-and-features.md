# Features & Two-Way Telegram Connectivity Guide

This guide covers the complete feature set of the **Personal AI Assistant** and provides step-by-step instructions to connect two-way Telegram messaging and scheduled push notifications in both local development and production.

## Feature Walkthrough Video & GIF

![Personal AI Assistant Feature Walkthrough](./walkthroughs/assets/feature-walkthrough.gif)

<video src="./walkthroughs/assets/feature-walkthrough.mp4" controls muted playsinline width="100%"></video>

- Direct MP4 video link: [feature-walkthrough.mp4](./walkthroughs/assets/feature-walkthrough.mp4)

---

## 1. Platform Features Overview

| Area | Capabilities | Key Implementation |
|---|---|---|
| **Web Workspace & Sidebar UI** | Responsive left sidebar navigation (desktop sticky + mobile drawer), live timezone & Telegram connection pill, protected routes, strict session isolation across accounts (`RootStore.resetUserStores`). | [`PageShell.tsx`](../frontend/src/components/PageShell.tsx), [`RootStore.ts`](../frontend/src/stores/RootStore.ts) |
| **Task Management** | Create, edit inline, search (`ILIKE`-escaped), filter by status/priority, mark completed, and delete with keyboard-accessible confirmation (`Escape` support). | [`TasksPage.tsx`](../frontend/src/features/tasks/TasksPage.tsx), [`task_service.py`](../backend/app/application/services/task_service.py) |
| **Reminder Scheduling & Alerts** | Schedule UTC-normalised reminders with `+2 min` / `+15 min` / `+1 hr` quick presets, timezone conversion in display and Telegram alerts, optional linked task context, atomic `FOR UPDATE SKIP LOCKED` claiming, and bounded retries. | [`RemindersPage.tsx`](../frontend/src/features/reminders/RemindersPage.tsx), [`reminder_dispatch_service.py`](../backend/app/application/services/reminder_dispatch_service.py) |
| **Controlled LangGraph AI Agent** | Multi-step plan–execute–validate loop (`list_tasks -> complete_task`), context/run **token budgeting & telemetry** (`input_tokens`, `output_tokens`, `total_tokens / token_budget`), anti-hallucination action guard, confirmation gate for destructive actions, and plain-text output sanitization. | [`graph.py`](../backend/app/agents/graph.py), [`workflow.py`](../backend/app/agents/nodes/workflow.py), [`budget.py`](../backend/app/agents/budget.py) |
| **Agent Activity Audit** | Full execution history displaying provider/model, status, token usage against budget, and individual tool execution timings. | [`AgentActivityPage.tsx`](../frontend/src/features/activity/AgentActivityPage.tsx), [`assistant_service.py`](../backend/app/application/services/assistant_service.py) |
| **Two-Way Telegram Integration** | Push webhook (`POST /api/v1/telegram/webhook`) with HMAC secret verification, durable update lifecycle (`processing` -> `completed` / `failed` / `dead_letter`), stale-lease recovery, multi-turn thread persistence, and phone `YES` / `NO` confirmation replies. | [`telegram.py`](../backend/app/api/v1/telegram.py), [`telegram_service.py`](../backend/app/application/services/telegram_service.py), [`telegram_webhook.py`](../backend/app/workers/telegram_webhook.py) |
| **Authorised Memory & MCP** | Consent-gated preference memories injected into agent context; Streamable HTTP MCP server at `/mcp` exposing all 10 tools with per-user auth & rate limiting. | [`SettingsPage.tsx`](../frontend/src/features/settings/SettingsPage.tsx), [`server.py`](../backend/app/mcp/server.py) |

---

## 2. How Two-Way Telegram Connectivity Works

In production (and locally via an HTTPS tunnel), the application uses **pure push webhooks**—Telegram only calls your backend when a user sends a message (**zero polling load**):

```mermaid
flowchart LR
    Phone["User Phone (@Bot)"] -->|"1. Send message"| TG["Telegram Bot API"]
    TG -->|"2. HTTPS POST /api/v1/telegram/webhook<br/>(X-Telegram-Bot-Api-Secret-Token)"| BE["FastAPI Backend"]
    BE -->|"3. Claim update_id atomically<br/>(retry / dead_letter lifecycle)"| DB[(PostgreSQL)]
    BE -->|"4. Multi-step LangGraph + Token Budget"| AI["Gemini / Groq / Mock"]
    BE -->|"5. Reply via sendMessage (plain text)"| TG
    Cron["Reminder Scheduler (30s / Cron)"] -->|"6. Due reminders (SKIP LOCKED)"| BE
    BE -->|"7. Formatted ⏰ Reminder push alert"| TG
```

- **Why a tunnel is needed locally only**: Telegram servers require a public `https://` endpoint to deliver webhooks and cannot reach `http://localhost:8000` directly. Docker Compose includes an optional `telegram-tunnel` service (`cloudflare/cloudflared:latest`, enabled via `--profile tunnel`) solely for local development. In production on Render/VPS/Cloud Run, your host already provides a permanent `https://` URL, so no tunnel is run.

---

## 3. Step-by-Step Telegram Setup (Local Development with Tunnel)

### Step 1: Create Your Bot & Configure `.env`

1. In Telegram, open **`@BotFather`**, send `/newbot`, choose a name & username, and copy the Bot HTTP API token.
2. Prepare `.env`:
   ```bash
   cp .env.example .env
   ```
3. Generate strong random secrets for webhook & worker verification:
   ```bash
   python3 -c 'import secrets; print(secrets.token_hex(24))'
   ```
4. Set these values in `.env`:
   ```dotenv
   AI_PROVIDER=gemini
   AI_MODEL=gemini-2.5-flash
   GEMINI_API_KEY=<your-gemini-api-key>

   TELEGRAM_BOT_TOKEN=<your-botfather-token>
   TELEGRAM_WEBHOOK_SECRET=<random-48-char-hex-secret>
   REMINDER_WORKER_SECRET=<random-48-char-hex-secret>
   ```

### Step 2: Start Containers + Optional Cloudflare Dev Tunnel

Start PostgreSQL, Backend, Frontend, Reminder Scheduler, and the Cloudflare Quick Tunnel:

```bash
docker compose --profile tunnel up --build -d --remove-orphans
```

*(Prefix with `sudo` if your local user requires elevated Docker permissions.)*

Check container health:

```bash
docker compose --profile tunnel ps
```

### Step 3: Read Your Tunnel URL & Register the Webhook

Extract the generated `https://...trycloudflare.com` URL from the tunnel logs:

```bash
docker compose logs telegram-tunnel
```

Verify the public URL reaches your backend health probe:

```bash
curl -fsS https://<your-tunnel-subdomain>.trycloudflare.com/health/ready
```

Register Telegram's webhook using the built-in CLI helper (reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` directly from `.env` without exposing secrets in shell history):

```bash
docker compose exec backend python -m app.workers.telegram_webhook set https://<your-tunnel-subdomain>.trycloudflare.com
```

Verify registration (`pending_update_count` and empty `last_error_message`):

```bash
docker compose exec backend python -m app.workers.telegram_webhook info
```

> **Note**: Cloudflare account-less quick tunnels assign a new random URL whenever the `telegram-tunnel` container is recreated. If you recreate the tunnel container, re-run `logs telegram-tunnel` and `telegram_webhook set <new-url>`.

### Step 4: Link Your Web Account to Telegram

1. Open the Web UI (`http://localhost:5173`, or your configured `FRONTEND_PORT` in `.env`) and sign in.
2. Open **Settings** from the left sidebar.
3. Click **Generate Telegram link code**, then click **Copy command** (e.g., `/link LINK-XXXXXXXX`).
4. Send `/start` followed by `/link LINK-XXXXXXXX` to your bot in Telegram.
5. Click **Verify & Link Telegram** in Settings (or notice the **`Telegram linked`** badge in the left sidebar).

---

## 4. Testing Two-Way Telegram Features

Watch live backend logs in a terminal while messaging your bot from your phone:

```bash
docker compose logs -f backend
```

Try these end-to-end flows directly from Telegram:

1. **Create a task**:
   - Send: `Create a high priority task to review deployment guide`
   - Bot replies confirming creation; refresh **Tasks** & **Activity** in the Web UI to verify the record and token usage.
2. **List tasks (clean plain-text formatting)**:
   - Send: `Show me all list of my tasks`
   - Bot formats items in clean plain text with dates in your configured timezone (no raw Markdown `**` syntax).
3. **Multi-step completion**:
   - Send: `Complete my review deployment guide task`
   - LangGraph chains `list_tasks -> complete_task` automatically and confirms completion.
4. **Schedule & receive a push reminder**:
   - Send: `Remind me in 2 minutes to check two-way alert`
   - Bot confirms the local scheduled time; within 30 seconds of the due timestamp, `reminder-scheduler` delivers a formatted notification:
     ```text
     ⏰ Reminder: check two-way alert

     🕒 Scheduled: Thu, Dec 17, 2026 at 04:45 PM (Asia/Kolkata)
     ```
5. **Confirmation gate (`YES` / `NO` on phone)**:
   - Send: `Delete my review deployment guide task`
   - Bot pauses and asks you to reply `YES` to proceed or `NO` to cancel. Reply `YES` (or `NO`) directly from Telegram.

### Removing / Resetting the Webhook

To detach the webhook (for example, before switching environments):

```bash
docker compose exec backend python -m app.workers.telegram_webhook delete
```

---

## 5. Free-Tier Production Deployment Summary

In production, **no tunnel is needed**—your hosting provider gives your backend a permanent `https://` endpoint:

1. **Supabase (Free PostgreSQL)**: Provision a PostgreSQL database and apply migrations (`uv run alembic upgrade head`).
2. **Render Web Service (Free Docker Runtime)**: Deploy `backend/` via [`deployment/render.yaml`](../deployment/render.yaml) with your secrets (`SECRET_KEY`, `DATABASE_URL`, `GEMINI_API_KEY` / `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `REMINDER_WORKER_SECRET`, `CORS_ORIGINS`, `FRONTEND_URL`).
3. **Cloudflare Pages (Free Static SPA)**: Deploy `frontend/` (`npm ci && npm run build`, output `dist/`, `VITE_API_BASE_URL=https://<your-render-backend>`).
4. **Cloudflare Workers Cron (Free 1-Minute Trigger)**: Deploy [`deployment/cloudflare/reminder-cron`](../deployment/cloudflare/reminder-cron/wrangler.toml) with `REMINDER_WORKER_SECRET` and `BACKEND_URL=https://<your-render-backend>` to trigger `POST /internal/reminders/dispatch` automatically.
5. **Bind Webhook Once**: Run `python -m app.workers.telegram_webhook set https://<your-render-backend>` once against your permanent Render URL.

See [`docs/deployment.md`](./deployment.md) for backup (`pg_dump`), restore (`pg_restore`), and stale recovery runbooks.
