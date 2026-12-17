# Phase 2 — PostgreSQL and Domain Layer

## Summary

Phase 2 delivers the pure domain layer, SQLAlchemy 2.x PostgreSQL models, Alembic migrations, repository & Unit of Work abstractions, PBKDF2 + JWT authentication, and user-isolated task, reminder, memory, and dashboard APIs.

## Key Components

- **Domain Entities**: `User`, `Task`, `Reminder`, `Memory`, `Conversation`, `Message`, `AgentRun`, `ToolExecution` under [domain/](../../backend/app/domain/).
- **ORM & Migrations**: [models.py](../../backend/app/infrastructure/database/models.py) and [0001_initial_schema.py](../../backend/migrations/versions/0001_initial_schema.py).
- **Repositories & UoW**: [repositories/](../../backend/app/infrastructure/repositories/).
- **Application Services**: [auth_service.py](../../backend/app/application/services/auth_service.py), [task_service.py](../../backend/app/application/services/task_service.py), [reminder_service.py](../../backend/app/application/services/reminder_service.py), [memory_service.py](../../backend/app/application/services/memory_service.py), [dashboard_service.py](../../backend/app/application/services/dashboard_service.py).

## Verification

- Unit tests (`tests/unit`): 27 passed (including task/reminder/memory validation, timezone UTC conversion, rollback, and user isolation).
- PostgreSQL integration tests (`tests/integration`): 2 passed (Alembic `downgrade base`/`upgrade head`, FK/unique/idempotency constraints, cross-user API isolation).
