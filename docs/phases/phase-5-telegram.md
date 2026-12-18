# Phase 5 — Telegram Integration

## Summary

Phase 5 connects Telegram Bot API webhooks to the shared LangGraph `AssistantService` pipeline with webhook secret validation, PostgreSQL update-ID deduplication, and one-time account linking codes.

## Key Components

- **Telegram Adapter**: [client.py](../../backend/app/infrastructure/telegram/client.py) (`TelegramBotClient` with request timeouts, 429 rate-limit handling, bounded retries, and error classification).
- **Schema Migration**: [0002_telegram_tables.py](../../backend/migrations/versions/0002_telegram_tables.py) (`telegram_updates` and `telegram_link_codes`).
- **Telegram Service & Repository**: [telegram_service.py](../../backend/app/application/services/telegram_service.py), [telegram_repository.py](../../backend/app/infrastructure/repositories/telegram_repository.py).
- **Webhook & Linking APIs**: `POST /api/v1/telegram/webhook` ([telegram.py](../../backend/app/api/v1/telegram.py)) and `POST /api/v1/auth/telegram-link-code` ([auth.py](../../backend/app/api/v1/auth.py)).
