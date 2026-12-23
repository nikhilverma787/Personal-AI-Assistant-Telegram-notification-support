# Free-Tier Production Deployment Guide

Deploy the entire **Personal AI Assistant** stack (PostgreSQL, FastAPI + LangGraph + MCP, React SPA, 1-minute reminder scheduler, and two-way Telegram push webhook) at **$0/month**—**without `telegram-tunnel` / Cloudflare Tunnel**.

---

## Architecture Overview

| Component | Free Host | Config / Purpose |
|---|---|---|
| **PostgreSQL** | **Supabase** | Persistent database (`500 MB` free). Use **Session Pooler (port `5432`)** for IPv4 support. |
| **Backend + MCP + Webhook** | **Render** (`free`) | Docker service from [`backend/Dockerfile`](../backend/Dockerfile) and [`deployment/render.yaml`](../deployment/render.yaml). Auto-runs `alembic upgrade head`. |
| **Frontend SPA** | **Cloudflare Pages** | Static React build (`frontend/dist`) served globally over HTTPS. |
| **1-Min Reminder Scheduler** | **Cloudflare Workers** | Cron trigger (`* * * * *`) in [`deployment/cloudflare/reminder-cron`](../deployment/cloudflare/reminder-cron/wrangler.toml) calling `POST /internal/reminders/dispatch`. |
| **Bot Messaging** | **Telegram Bot API** | Direct HTTPS webhook push (`POST /api/v1/telegram/webhook`)—no polling, no tunnel needed. |

---

## Step 1: Push Code to GitHub

```bash
git push -u origin master
```

*(Enter your GitHub username and Personal Access Token when prompted.)*

---

## Step 2: Generate Production Secrets

Run this locally and keep the 4 generated values ready for Render and Cloudflare:

```bash
python3 -c '
import secrets
print("SECRET_KEY=" + secrets.token_hex(32))
print("TELEGRAM_WEBHOOK_SECRET=" + secrets.token_hex(24))
print("REMINDER_WORKER_SECRET=" + secrets.token_hex(24))
print("MCP_AUTH_TOKEN=" + secrets.token_hex(24))
'
```

Also have ready:
- `GEMINI_API_KEY` (from Google AI Studio)
- `TELEGRAM_BOT_TOKEN` (from `@BotFather`)

---

## Step 3: Create Free PostgreSQL (Supabase)

1. Open [supabase.com](https://supabase.com) and click **New project**.
2. Choose an Organization, enter a project name (e.g. `pa-assistant`), set a strong **Database Password**, select a nearby region, and wait ~2 minutes for provisioning.
3. Click **Connect** at the top of the project dashboard and choose **Method: Session pooler** *(important: Render free tier uses IPv4, whereas Supabase's direct DB host is IPv6-only; Session Pooler on port **`5432`** supports IPv4 and `asyncpg` prepared statements)*.
4. Copy the URI and change ONLY `postgresql://` to `postgresql+asyncpg://`:
   ```text
   postgresql+asyncpg://postgres.<project_ref>:<DB_PASSWORD>@aws-0-<region>.pooler.supabase.com:5432/postgres
   ```
   *(Migrations `0001`–`0004` run automatically on backend startup via `backend/Dockerfile`.)*

---

## Step 4: Deploy Backend on Render (Free Tier)

1. Open [dashboard.render.com](https://dashboard.render.com) → **New +** → **Web Service** *(or **Blueprint** using [`deployment/render.yaml`](../deployment/render.yaml))*.
2. Connect your GitHub repository and set:
   - **Branch**: `master`
   - **Runtime**: `Docker`
   - **Root Directory / Docker Context**: `backend`
   - **Dockerfile Path**: `./Dockerfile` *(or `./backend/Dockerfile` if Root Directory is blank)*
   - **Instance Type**: `Free`
   - **Health Check Path**: `/health/live`
3. Add **Environment Variables**:
   - `APP_ENV` = `production`
   - `APP_NAME` = `personal-ai-assistant`
   - `LOG_LEVEL` = `INFO`
   - `SECRET_KEY` = *(32+ char hex from Step 2)*
   - `DATABASE_URL` = *(your `postgresql+asyncpg://...` string from Step 3)*
   - `AI_PROVIDER` = `gemini`
   - `AI_MODEL` = `gemini-2.5-flash` *(or `gemini-3.5-flash-lite`)*
   - `GEMINI_API_KEY` = *(your Gemini API key)*
   - `TELEGRAM_BOT_TOKEN` = *(your `@BotFather` token)*
   - `TELEGRAM_WEBHOOK_SECRET` = *(from Step 2)*
   - `REMINDER_WORKER_SECRET` = *(from Step 2)*
   - `REMINDER_BATCH_SIZE` = `50`
   - `MCP_ENABLED` = `true`
   - `MCP_AUTH_TOKEN` = *(from Step 2)*
   - `FRONTEND_URL` = `http://localhost:5173` *(temporary — updated in Step 6)*
   - `CORS_ORIGINS` = `http://localhost:5173` *(temporary — updated in Step 6)*
4. Click **Deploy Web Service** and wait for `live`.
5. Note your Render URL (`https://<your-render-service>.onrender.com`) and verify readiness:
   ```bash
   curl https://<your-render-service>.onrender.com/health/ready
   # Expected: {"status":"ready","checks":{"database":"ok"}}
   ```

---

## Step 5: Deploy Frontend on Cloudflare Pages (Free Tier)

1. Open [dash.cloudflare.com](https://dash.cloudflare.com) → **Workers & Pages** → **Create** → **Pages** → **Connect to Git**.
2. Select your repository and configure:
   - **Production branch**: `master`
   - **Root directory**: `frontend`
   - **Build command**: `npm ci && npm run build`
   - **Build output directory**: `dist`
3. Under **Environment variables**, add:
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com` *(exact Render URL, no trailing slash)*
4. Click **Save and Deploy**.
5. Copy your Cloudflare Pages URL (e.g. `https://pa-ai-agent.pages.dev`).

---

## Step 6: Update Render CORS for Cloudflare Pages

1. Go back to **Render → Your Service → Environment**.
2. Update both values to your live Cloudflare Pages URL (no trailing slash):
   - `FRONTEND_URL` = `https://<your-pages-app>.pages.dev`
   - `CORS_ORIGINS` = `https://<your-pages-app>.pages.dev`
3. Save changes and wait for the redeploy to pass `/health/ready`.

---

## Step 7: Deploy 1-Minute Reminder Cron Worker (Cloudflare Workers)

From your local repo:

1. Update [`deployment/cloudflare/reminder-cron/wrangler.toml`](../deployment/cloudflare/reminder-cron/wrangler.toml) with your Render URL:
   ```toml
   [vars]
   BACKEND_URL = "https://<your-render-service>.onrender.com"
   ```
2. Install, authenticate, upload the shared secret, and deploy:
   ```bash
   cd deployment/cloudflare/reminder-cron
   npm ci
   npx wrangler login
   npx wrangler secret put REMINDER_WORKER_SECRET
   # Paste the exact REMINDER_WORKER_SECRET set in Render (Step 4)

   npx wrangler deploy
   ```
3. Verify the internal dispatch endpoint directly:
   ```bash
   curl -sS -X POST "https://<your-render-service>.onrender.com/internal/reminders/dispatch" \
     -H "X-Reminder-Worker-Secret: <YOUR_REMINDER_WORKER_SECRET>"
   # Expected: {"claimed":0,"delivered":0,"retryable_failures":0,"permanent_failures":0,"skipped_duplicates":0}
   ```

---

## Step 8: Register Telegram Push Webhook (One-Time Setup)

Run this once so Telegram sends incoming messages directly to Render HTTPS:

```bash
curl -sS -X POST "https://api.telegram.org/bot<YOUR_TELEGRAM_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://<your-render-service>.onrender.com/api/v1/telegram/webhook",
    "secret_token": "<YOUR_TELEGRAM_WEBHOOK_SECRET>",
    "allowed_updates": ["message"]
  }'
```

Verify registration:

```bash
curl -sS "https://api.telegram.org/bot<YOUR_TELEGRAM_BOT_TOKEN>/getWebhookInfo"
```

Confirm `"url"` is `https://<your-render-service>.onrender.com/api/v1/telegram/webhook` and `"last_error_message"` is absent/empty.

---

## Step 9: Create Account, Link Telegram & Smoke Test

1. Open `https://<your-pages-app>.pages.dev` and register your account (set your timezone, e.g. `Asia/Kolkata`).
2. Go to **Settings** → click **Generate Telegram link code** → copy `/link LINK-...`.
3. Send `/start` and `/link LINK-...` to your bot in Telegram → the bot replies immediately confirming your account is linked.
4. Send test messages from Telegram:
   - `"Create a high priority task to verify production deploy"`
   - `"List my tasks"`
   - `"Remind me in 2 minutes to check live alert"` → Cloudflare Worker triggers Render and delivers an `⏰ Reminder:` notification
   - `"Delete my verify production deploy task"` → reply `YES` to confirm
