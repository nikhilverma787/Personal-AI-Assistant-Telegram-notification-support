# Deployment, Operations & Recovery Guide

## Free-First Production Topology

| Component | Target Service | Artifact |
|---|---|---|
| Frontend | Cloudflare Pages | `frontend/` (`npm run build` -> `dist/`) |
| Backend (API, Telegram, MCP) | Render Web Service | [render.yaml](../deployment/render.yaml), [Dockerfile](../backend/Dockerfile) |
| Primary Database | Supabase PostgreSQL | [migrations/](../backend/migrations/) |
| Reminder Cron Trigger | Cloudflare Workers | [wrangler.toml](../deployment/cloudflare/reminder-cron/wrangler.toml) |

> **Free-tier caveats**: Free-tier services may sleep on inactivity, incur cold-start latency, or pause inactive databases. Cron-based reminder dispatch guarantees idempotent eventual delivery rather than sub-second real-time delivery.

## Deployment Sequence

1. **Create Supabase PostgreSQL database** and obtain the `postgresql+asyncpg://...` connection string (with SSL enabled if required by provider).
2. **Run Alembic migrations** against the production database:
   ```bash
   cd backend
   DATABASE_URL="postgresql+asyncpg://..." uv run alembic upgrade head
   ```
3. **Deploy FastAPI Backend on Render** using [render.yaml](../deployment/render.yaml):
   - Set all secrets in Render Dashboard (`SECRET_KEY`, `DATABASE_URL`, `GEMINI_API_KEY` or `GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `MCP_AUTH_TOKEN`, `REMINDER_WORKER_SECRET`, `CORS_ORIGINS`, `FRONTEND_URL`).
   - Verify health checks: `GET /health/live` and `GET /health/ready`.
4. **Deploy React Frontend on Cloudflare Pages**:
   - Build command: `npm ci && npm run build` (root: `frontend`).
   - Output directory: `dist`.
   - Set `VITE_API_BASE_URL=https://<your-render-backend>`.
5. **Register Telegram Push Webhook & Link User**:
   With a public HTTPS domain (production) or a local tunnel (`docker compose --profile tunnel up -d` or `cloudflared tunnel --url http://localhost:8000`), register Telegram's push webhook once (zero polling load):
   ```bash
   docker compose exec backend python -m app.workers.telegram_webhook set https://<your-public-domain>
   ```
   Verify webhook status:
   ```bash
   docker compose exec backend python -m app.workers.telegram_webhook info
   ```
   Then open **Settings** in the dashboard, click **Generate Telegram link code**, and send `/link <CODE>` to your bot in Telegram. Reminder notifications scheduled in the dashboard or assistant will be dispatched automatically by the Cloudflare Cron Worker (or by the `reminder-scheduler` container in `docker compose up --build`).
6. **Deploy Cloudflare Cron Worker**:
   ```bash
   cd deployment/cloudflare/reminder-cron
   npx wrangler secret put REMINDER_WORKER_SECRET
   npx wrangler deploy
   ```

## Backup & Recovery Procedures

### Manual PostgreSQL Backup (`pg_dump`)

```bash
pg_dump --format=custom --no-owner --no-privileges "$PG_BACKUP_URL" -f backup-$(date -u +%Y%m%dT%H%M%SZ).dump
```

### Restore Procedure (`pg_restore`)

```bash
pg_restore --clean --if-exists --no-owner --no-privileges -d "$PG_RESTORE_URL" backup-YYYYMMDDTHHMMSSZ.dump
cd backend && uv run alembic current
```

### Stale Reminder Recovery

Reminders left in `processing` due to a worker crash or cold-start interruption are automatically recovered once `claimed_at` exceeds `lease_timeout_seconds` (default 300s) on the next `/internal/reminders/dispatch` trigger.
