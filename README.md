# Personal AI Assistant

A production-oriented modular monolith built with **Clean Architecture**, **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.x**, **Alembic**, **LangGraph**, **Official Python MCP SDK**, **Telegram Bot API**, **React**, **TypeScript**, **MobX**, and **Tailwind CSS**.

## Feature Walkthrough

![Personal AI Assistant Feature Walkthrough](docs/walkthroughs/assets/feature-walkthrough.gif)

<video src="docs/walkthroughs/assets/feature-walkthrough.mp4" controls muted playsinline width="100%"></video>

- Direct MP4 video link: [docs/walkthroughs/assets/feature-walkthrough.mp4](docs/walkthroughs/assets/feature-walkthrough.mp4)
- Full walkthrough guide: [docs/walkthroughs/feature-walkthrough.md](docs/walkthroughs/feature-walkthrough.md)
- Complete feature & two-way Telegram step-by-step guide: [docs/telegram-and-features.md](docs/telegram-and-features.md)

## Key Features

- **Responsive Sidebar Workspace**: Persistent desktop sidebar + mobile drawer with active timezone, `Telegram linked` badge, quick reminder presets (`+2m`, `+15m`, `+1h`), and cross-account MobX store isolation on sign-out.
- **Controlled Multi-Step LangGraph Agent & Token Budgeting**: Supports lookup-then-mutate chaining (e.g., `list_tasks -> complete_task`), context window pruning (`ai_context_token_budget`), per-run token budgets (`ai_run_token_budget`) visible in **Assistant Chat** and **Activity**, anti-hallucination verification, and confirmation gates before destructive actions.
- **Two-Way Telegram Push Webhook**: Receives phone commands instantaneously via `POST /api/v1/telegram/webhook` (zero idle polling) with atomic retry/dead-letter lifecycle (`0004_telegram_update_lifecycle`), multi-turn thread continuity, phone `YES`/`NO` confirmations, and clean timezone-aware reminder alerts (`⏰ Reminder: ...`).
- **Streamable HTTP MCP Server**: Authenticated `/mcp` endpoint exposing all 10 Pydantic-validated task, reminder, and memory tools with sliding-window rate limiting and per-user isolation.
- **Automated CI/CD Pipeline**: Parallel GitHub Actions checks in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) covering Ruff, Mypy, pytest unit/contract/PostgreSQL integration, ESLint/TypeScript/Vitest, Playwright Chromium E2E, and Docker image builds.

## Architecture & Documentation

- Features & Two-Way Telegram Setup Guide: [docs/telegram-and-features.md](docs/telegram-and-features.md)
- Architecture overview: [docs/architecture.md](docs/architecture.md)
- Database schema & migrations: [docs/database.md](docs/database.md)
- REST API contracts: [docs/api-contracts.md](docs/api-contracts.md)
- LangGraph agent workflow: [docs/agent-workflows.md](docs/agent-workflows.md)
- MCP server & tool contracts: [docs/mcp-tools.md](docs/mcp-tools.md)
- Testing guide: [docs/testing.md](docs/testing.md)
- Production Deployment & Recovery: [docs/deployment.md](docs/deployment.md)

### Phase Guides

1. [Phase 1 — Project Foundation](docs/phases/phase-1-foundation.md)
2. [Phase 2 — PostgreSQL and Domain Layer](docs/phases/phase-2-database-domain.md)
3. [Phase 3 — AI Provider Integration](docs/phases/phase-3-ai-providers.md)
4. [Phase 4 — LangGraph Agent and MCP](docs/phases/phase-4-agent-mcp.md)
5. [Phase 5 — Telegram Integration](docs/phases/phase-5-telegram.md)
6. [Phase 6 — Reminder Dispatch Worker](docs/phases/phase-6-reminder-dispatch.md)
7. [Phase 7 — React Dashboard & Playwright E2E](docs/phases/phase-7-react-dashboard.md)
8. [Phase 8 — Hardening & Deployment](docs/phases/phase-8-hardening-deployment.md)

## Quick Start (Local Docker)

### 1. Single Docker Command (Full Stack)

Run PostgreSQL, Alembic migrations (`0001`–`0004`), FastAPI backend, React frontend, and the local reminder scheduler with one command:

```bash
cp .env.example .env   # Optional: add GEMINI_API_KEY / GROQ_API_KEY / TELEGRAM_BOT_TOKEN
docker compose up --build -d
```

Open:
- **Web Dashboard**: `http://localhost:5173` (or `FRONTEND_PORT` in `.env`)
- **Backend API & Swagger Docs**: `http://localhost:8000/docs`
- **Health Readiness**: `http://localhost:8000/health/ready`
- **MCP Endpoint**: `http://localhost:8000/mcp`

#### Seed Demo Data (Development Only)

```bash
docker compose exec backend python -m app.workers.seed
```

Demo accounts created:
- Primary user: `nikhil@example.com` / `DemoPassword123!` (`Asia/Kolkata`)
- Secondary user (for isolation testing): `alice@example.com` / `AlicePassword123!` (`UTC`)

---

### 2. Connect Two-Way Telegram Locally (Zero Polling via Cloudflare Tunnel)

Telegram requires a public `https://` URL to push updates. For local development only, Compose includes an optional `telegram-tunnel` container (`cloudflare/cloudflared`):

1. Set `TELEGRAM_BOT_TOKEN` (from `@BotFather`) and a random `TELEGRAM_WEBHOOK_SECRET` in `.env`.
2. Start the stack with the `--profile tunnel` flag:
   ```bash
   docker compose --profile tunnel up --build -d --remove-orphans
   ```
3. Read your assigned `https://...trycloudflare.com` URL:
   ```bash
   docker compose logs telegram-tunnel
   ```
4. Register Telegram's push webhook using the built-in CLI helper:
   ```bash
   docker compose exec backend python -m app.workers.telegram_webhook set https://<your-tunnel-subdomain>.trycloudflare.com
   docker compose exec backend python -m app.workers.telegram_webhook info
   ```
5. In the Web UI, open **Settings**, click **Generate Telegram link code**, send `/link <CODE>` to your bot in Telegram, and click **Verify & Link Telegram**.

Full command reference & phone test scenarios: [docs/telegram-and-features.md](docs/telegram-and-features.md).

---

### 3. Free-Tier Production Deployment (No Tunnel Required)

In production, your host provides a permanent `https://` domain—do **not** run `telegram-tunnel` or `reminder-scheduler`. This project is pre-configured for a **$0 / free-tier cloud stack**:

| Layer | Free Platform | Configuration / Artifact |
|---|---|---|
| **Frontend (React SPA)** | Cloudflare Pages | Root `frontend/`, build `npm ci && npm run build`, output `dist/`, env `VITE_API_BASE_URL=https://<render-api>` |
| **Backend API + Webhook + MCP** | Render Web Service | [`deployment/render.yaml`](deployment/render.yaml), [`backend/Dockerfile`](backend/Dockerfile) |
| **PostgreSQL Database** | Supabase Free PostgreSQL | [`backend/migrations/`](backend/migrations/) (`alembic upgrade head`) |
| **1-Minute Reminder Cron** | Cloudflare Workers | [`deployment/cloudflare/reminder-cron/wrangler.toml`](deployment/cloudflare/reminder-cron/wrangler.toml) |

**Production Deployment Steps:**
1. Create a **Supabase PostgreSQL** database and run `DATABASE_URL="postgresql+asyncpg://..." uv run alembic upgrade head` from `backend/`.
2. Deploy **Backend** on **Render** using [`deployment/render.yaml`](deployment/render.yaml) and configure production secrets (`SECRET_KEY`, `DATABASE_URL`, `GEMINI_API_KEY` or `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `REMINDER_WORKER_SECRET`, `MCP_AUTH_TOKEN`, `CORS_ORIGINS`, `FRONTEND_URL`).
3. Deploy **Frontend** on **Cloudflare Pages** (`npm ci && npm run build` -> `dist/`) pointing `VITE_API_BASE_URL` to your Render backend URL.
4. Deploy the **Cloudflare Cron Worker**:
   ```bash
   cd deployment/cloudflare/reminder-cron
   npx wrangler secret put REMINDER_WORKER_SECRET
   npx wrangler deploy
   ```
5. Register Telegram's push webhook **once** to your permanent Render HTTPS URL:
   ```bash
   python -m app.workers.telegram_webhook set https://<your-render-backend>.onrender.com
   ```

Full operations & backup/recovery runbooks: [docs/deployment.md](docs/deployment.md).

---

### 4. Manual Local Development (Without Docker)

```bash
# 1. Environment (set AI_PROVIDER=mock and AI_MODEL=mock-model for offline dev)
cp .env.example .env

# 2. PostgreSQL & Backend
docker compose -f deployment/docker-compose.yml up -d postgres
cd backend
uv sync --python 3.12
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 3. Frontend (in another terminal)
cd frontend
npm install
npm run dev
```

## Full Verification Commands

```bash
# Backend static checks, unit tests, and MCP contract tests
cd backend
uv run ruff format --check app tests migrations
uv run ruff check app tests migrations
uv run mypy app tests
uv run pytest -v tests/unit tests/contract

# Backend PostgreSQL integration tests (requires running PostgreSQL)
RUN_POSTGRES_INTEGRATION=1 DATABASE_TEST_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test uv run pytest -v tests/integration

# Frontend checks, unit tests, and production build
cd frontend
npm run format:check
npm run lint
npm run typecheck
npm test
npm run build
```
