# Personal AI Assistant

A production-oriented modular monolith built with **Clean Architecture**, **FastAPI**, **PostgreSQL**, **SQLAlchemy 2.x**, **Alembic**, **LangGraph**, **Official Python MCP SDK**, **Telegram Bot API**, **React**, **TypeScript**, **MobX**, and **Tailwind CSS**.

## Feature Walkthrough

![Personal AI Assistant Feature Walkthrough](docs/walkthroughs/assets/feature-walkthrough.gif)

- Full walkthrough guide & MP4 video: [docs/walkthroughs/feature-walkthrough.md](docs/walkthroughs/feature-walkthrough.md)

## Architecture & Documentation

- Architecture overview: [docs/architecture.md](docs/architecture.md)
- Database schema & migrations: [docs/database.md](docs/database.md)
- REST API contracts: [docs/api-contracts.md](docs/api-contracts.md)
- LangGraph agent workflow: [docs/agent-workflows.md](docs/agent-workflows.md)
- MCP server & tool contracts: [docs/mcp-tools.md](docs/mcp-tools.md)
- Testing guide: [docs/testing.md](docs/testing.md)
- Deployment & recovery: [docs/deployment.md](docs/deployment.md)

### Phase Guides

1. [Phase 1 — Project Foundation](docs/phases/phase-1-foundation.md)
2. [Phase 2 — PostgreSQL and Domain Layer](docs/phases/phase-2-database-domain.md)
3. [Phase 3 — AI Provider Integration](docs/phases/phase-3-ai-providers.md)
4. [Phase 4 — LangGraph Agent and MCP](docs/phases/phase-4-agent-mcp.md)
5. [Phase 5 — Telegram Integration](docs/phases/phase-5-telegram.md)
6. [Phase 6 — Reminder Dispatch Worker](docs/phases/phase-6-reminder-dispatch.md)
7. [Phase 7 — React Dashboard & Playwright E2E](docs/phases/phase-7-react-dashboard.md)
8. [Phase 8 — Hardening & Deployment](docs/phases/phase-8-hardening-deployment.md)

## Quick Start

### Single Docker Command (Full Stack)

Run PostgreSQL, Alembic migrations, FastAPI backend, React frontend, and the local reminder dispatch loop with one command:

```bash
cp .env.example .env   # Optional: add GEMINI_API_KEY / GROQ_API_KEY / TELEGRAM_BOT_TOKEN
docker compose up --build
```

Then open:
- **Web Dashboard**: `http://localhost:5173` (or `FRONTEND_PORT` from `.env`)
- **Backend API & Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health/ready`
- **MCP Endpoint**: `http://localhost:8000/mcp`

#### Seed Demo Data (Development Only)

Populate idempotent demo users, tasks, reminders, and preference memories:

```bash
cd backend
DATABASE_URL="postgresql+asyncpg://postgres:postgres@127.0.0.1:${POSTGRES_PORT:-5432}/personal_ai" uv run python -m app.workers.seed
```

Demo accounts created:
- Primary user: `nikhil@example.com` / `DemoPassword123!` (`Asia/Kolkata`)
- Secondary user (for isolation testing): `alice@example.com` / `AlicePassword123!` (`UTC`)

### Connecting Telegram Bot for Chat & Reminder Notifications

1. Open Telegram, chat with `@BotFather`, run `/newbot`, and copy the `TELEGRAM_BOT_TOKEN`.
2. Generate random secrets for `TELEGRAM_WEBHOOK_SECRET` and `REMINDER_WORKER_SECRET` and set them in `.env` along with `TELEGRAM_BOT_TOKEN`.
3. Expose port `8000` over HTTPS (for local testing, e.g. `cloudflared tunnel --url http://localhost:8000` or `ngrok http 8000`, or use your deployed Render URL in production).
4. Register the webhook with Telegram:
   ```bash
   curl -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
     -H "Content-Type: application/json" \
     -d '{"url": "https://<YOUR_PUBLIC_HTTPS_URL>/api/v1/telegram/webhook", "secret_token": "'"${TELEGRAM_WEBHOOK_SECRET}"'"}'
   ```
5. Sign in to the dashboard (`http://localhost:5173`), go to **Settings**, click **Generate Telegram link code**, and send `/link <CODE>` to your bot in Telegram.
6. Any reminder scheduled in the **Reminders** page or via Assistant chat will now be claimed by PostgreSQL and delivered automatically to your Telegram chat!

### Manual Local Development (Without Docker)

#### 1. Environment Setup (`.env.example`)

```bash
cp .env.example .env
```

For offline local development without external API keys, set:

```dotenv
AI_PROVIDER=mock
AI_MODEL=mock-model
```

To use Google Gemini or Groq, configure `AI_PROVIDER=gemini` (with `GEMINI_API_KEY`) or `AI_PROVIDER=groq` (with `GROQ_API_KEY`).

### 2. PostgreSQL & Migrations

```bash
docker compose -f deployment/docker-compose.yml up -d postgres
cd backend
uv sync --python 3.12
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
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
