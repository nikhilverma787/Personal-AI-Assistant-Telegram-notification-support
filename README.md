# Personal AI Assistant

Modular-monolith **Personal AI Assistant** built with **Clean Architecture**, **FastAPI**, **PostgreSQL (`SKIP LOCKED`)**, stateful multi-step **LangGraph** workflows with **Token Budgeting**, an authenticated **MCP Server**, **Two-Way Telegram Push Webhooks**, and a **React + TypeScript + MobX + Tailwind CSS** sidebar workspace.

## Feature Walkthrough

![Personal AI Assistant Feature Walkthrough](docs/walkthroughs/assets/feature-walkthrough.gif)

<video src="docs/walkthroughs/assets/feature-walkthrough.mp4" controls muted playsinline width="100%"></video>

- Direct MP4 video: [feature-walkthrough.mp4](docs/walkthroughs/assets/feature-walkthrough.mp4)

---

## Core Architecture & Features

- **Agentic LangGraph Workflow & Token Budget**: Multi-step tool chaining (`list_tasks -> complete_task`, `create_task -> create_reminder`), timezone-aware datetime & `relative_minutes` scheduling, 1-shot tool argument self-correction, context-window pruning (`ai_context_token_budget`), per-run token limits (`ai_run_token_budget`) visible in Chat & Activity, anti-hallucination action guard, confirmation gate for destructive actions, and plain-text output cleanup.
- **Hybrid RAG & Multi-Tier Memory (`pgvector` + FTS RRF)**: Upload `.txt`, `.md`, `.csv`, `.json`, `.pdf` files or notes in **Knowledge Base**, chunked and indexed with `pgvector` HNSW cosine similarity + PostgreSQL full-text search fused via Reciprocal Rank Fusion (RRF), plus query-relevant memory retrieval and rolling episodic conversation summaries.
- **Two-Way Telegram Push Webhook**: Instant messaging (`POST /api/v1/telegram/webhook`) with auto-synced Cloudflare dev tunnel, durable PostgreSQL retry/dead-letter lifecycle, multi-turn conversation continuity, phone `YES`/`NO` confirmations, and event-driven timezone-aware reminder push alerts.
- **MCP & CI/CD**: Authenticated Streamable HTTP `/mcp` tool server and automated GitHub Actions CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) running Ruff, Mypy, pytest specs (unit, contract, PostgreSQL integration), ESLint/TypeScript/Vitest, Playwright E2E specs, and Docker builds.

---

## Complete Setup Guide (Local Docker -> Two-Way Telegram)

### Step 0: Create a Telegram Bot (`@BotFather`)

1. Open Telegram, search for **`@BotFather`** (verified blue tick), and send **`/newbot`**.
2. Enter a display **name** (e.g., `My Personal AI Assistant`) and a unique **username** ending in `bot` (e.g., `my_pa_helper_bot`).
3. Copy the **HTTP API token** `@BotFather` gives you (format: `123456789:ABCdef...`) and paste it into `TELEGRAM_BOT_TOKEN` in `.env` below. *(Never commit or share this token.)*
4. Once Docker starts (Step 2), the backend automatically creates a Cloudflare HTTPS tunnel, registers your bot's webhook (`POST /api/v1/telegram/webhook`) with `TELEGRAM_WEBHOOK_SECRET`, and verifies it—no manual ngrok/webhook setup needed.
5. In the Web UI (**Settings**), generate a one-time link code and send `/link <CODE>` to your new bot to pair your Telegram account with your workspace.

### Step 1: Configure `.env`

```bash
cp .env.example .env
```

Edit `.env` and set your AI key + Telegram bot token (`@BotFather`) + generated secrets:

```dotenv
AI_PROVIDER=gemini                 # gemini | groq | mock
AI_MODEL=gemini-2.5-flash          # or gemini-3.5-flash-lite
GEMINI_API_KEY=<your-gemini-api-key>

TELEGRAM_BOT_TOKEN=<your-botfather-token>
TELEGRAM_WEBHOOK_SECRET=<random-hex-secret>   # python3 -c "import secrets; print(secrets.token_hex(24))"
REMINDER_WORKER_SECRET=<random-hex-secret>    # python3 -c "import secrets; print(secrets.token_hex(24))"
```

### Step 2: Start Everything with 1 Docker Command

Start PostgreSQL, Alembic migrations, FastAPI backend, React frontend, Reminder Scheduler, and the dev Cloudflare HTTPS tunnel (which automatically detects the `trycloudflare.com` URL and registers your Telegram push webhook whenever `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` are set):

```bash
docker compose up --build -d
```

*(Prefix with `sudo` if required on your Linux host.)*

- **Web Dashboard**: `http://localhost:5173` (or `FRONTEND_PORT` in `.env`)
- **API Docs / Health**: `http://localhost:8000/docs` · `http://localhost:8000/health/ready`

### Step 3: Verify Telegram Push Webhook (Auto-Registered)

The backend automatically syncs the active `telegram-tunnel` URL with Telegram on startup and whenever the tunnel rotates. You can inspect the active webhook anytime:

```bash
docker compose exec backend python -m app.workers.telegram_webhook info
```

*(If you ever want to override it manually: `docker compose exec backend python -m app.workers.telegram_webhook set https://<your-tunnel-url>.trycloudflare.com`.)*

### Step 4: Link Your Account & Test Two-Way Chat

1. Open the Web UI -> register/sign in -> go to **Settings** -> click **Generate Telegram link code** -> click **Copy command**.
2. Send `/start` and `/link <CODE>` to your bot in Telegram, then click **Verify & Link Telegram** in Settings.
3. Message your bot directly from Telegram:
   - `"List my tasks"` or `"Create a high priority task to verify setup"`
   - `"Complete my verify setup task"`
   - `"Remind me in 2 minutes to check Telegram alert"` -> receives formatted `⏰ Reminder:` notification
   - `"Delete my verify setup task"` -> reply `YES` or `NO` in Telegram

### Test User Credentials (Local Development)

Seed the single test user into your local database (empty workspace, no pre-seeded clutter):

```bash
docker compose exec backend python -m app.workers.seed
```

- **Email**: `nikhil@example.com`
- **Password**: `DemoPassword123!`

---

## Free-Tier Production Deployment (No Tunnel Needed)

In production, your cloud host gives your backend a permanent `https://` URL—**no Cloudflare tunnel is needed**. Follow the full step-by-step playbook in **[docs/deployment.md](docs/deployment.md)**.

| Component | Free Host | Config / Action |
|---|---|---|
| **Database** | **Supabase** PostgreSQL | Session Pooler (`port 5432`, `postgresql+asyncpg://...`) — Render runs migrations automatically |
| **Backend + MCP + Webhook** | **Render** Web Service | Deploy `backend/` using [`deployment/render.yaml`](deployment/render.yaml) with `.env` secrets |
| **Frontend SPA** | **Cloudflare Pages** | Build `frontend/` (`npm ci && npm run build` -> `dist/`), set `VITE_API_BASE_URL=https://<render-api>` |
| **1-Min Reminder Cron** | **Cloudflare Workers** | Deploy [`deployment/cloudflare/reminder-cron`](deployment/cloudflare/reminder-cron/wrangler.toml) with `REMINDER_WORKER_SECRET` |

After deploying Render, register your permanent HTTPS webhook **once** (or via `curl` as shown in [docs/deployment.md](docs/deployment.md#step-8-register-telegram-push-webhook-one-time-setup)):

```bash
python -m app.workers.telegram_webhook set https://<your-render-service>.onrender.com
```
