# PostgreSQL Database Architecture

PostgreSQL is the system of record for all application state, managed via SQLAlchemy 2.x async ORM models and Alembic migrations.

## Schema Overview

Migration `0001_initial_schema` ([0001_initial_schema.py](../backend/migrations/versions/0001_initial_schema.py)) provisions:

- `users`: UUID PK, unique `email`, `password_hash`, `display_name`, unique nullable `telegram_id`, IANA `timezone`, UTC timestamps.
- `tasks`: User-owned tasks (`status`, `priority`, `due_at`, `completed_at`, indexed by `(user_id, status)` and `(user_id, created_at)`).
- `reminders`: User-owned scheduled notifications (`task_id` nullable FK with `ON DELETE SET NULL`, `status`, `scheduled_at`, `claimed_at`, `delivered_at`, indexed by `(status, scheduled_at)`).
- `reminder_deliveries`: Idempotent delivery attempt log with unique `idempotency_key`.
- `conversations` & `messages`: Channel-tagged (`web`, `telegram`) conversation threads and messages.
- `memories`: User-authorised preferences/memories with JSONB `consent_metadata`.
- `agent_runs` & `tool_executions`: LangGraph execution audit logs.

## Migration Commands

```bash
cd backend
uv run alembic upgrade head
uv run alembic downgrade -1
```
