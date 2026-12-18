# Phase 6 — Reminder Dispatch Worker

## Summary

Phase 6 implements reliable, scheduler-independent reminder dispatch using PostgreSQL `FOR UPDATE SKIP LOCKED` atomic claiming, delivery idempotency keys, retryable/permanent error classification, stale-claim recovery, a protected `/internal/reminders/dispatch` endpoint, and a Cloudflare Workers Cron trigger.

## Key Components

- **Dispatch Service**: [reminder_dispatch_service.py](../../backend/app/application/services/reminder_dispatch_service.py)
- **Worker CLI / Module**: [reminder_dispatch.py](../../backend/app/workers/reminder_dispatch.py)
- **Protected Dispatch Route**: [internal.py](../../backend/app/api/internal.py) (`POST /internal/reminders/dispatch` validated with `X-Reminder-Worker-Secret`)
- **Cloudflare Workers Cron**: [wrangler.toml](../../deployment/cloudflare/reminder-cron/wrangler.toml), [index.ts](../../deployment/cloudflare/reminder-cron/src/index.ts)

## Timing Limitation

Cloudflare Cron triggers run on a periodic schedule (default 1 minute) and free-tier backend instances may incur cold-start wakeups. Consequently, reminder notifications are reliable and idempotent but not sub-second real-time.
