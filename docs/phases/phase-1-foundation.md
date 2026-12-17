# Phase 1 — Project Foundation

## Summary

Phase 1 establishes the modular monolith repository structure, Clean Architecture layer boundaries, centralised configuration with secret redaction, structured JSON logging with `X-Request-ID` correlation, centralised exception handling, PostgreSQL async connection management, React + TypeScript + MobX + Tailwind frontend shell, Docker Compose configuration, and GitHub Actions CI pipeline.

## Key Components

- **Backend Core**: [config.py](../../backend/app/core/config.py), [security.py](../../backend/app/core/security.py), [logging.py](../../backend/app/core/logging.py), [exceptions.py](../../backend/app/core/exceptions.py), [dependencies.py](../../backend/app/core/dependencies.py)
- **Health Endpoints**: `/health/live` and `/health/ready` in [health.py](../../backend/app/api/health.py)
- **Database Lifecycle**: `DatabaseManager` in [session.py](../../backend/app/infrastructure/database/session.py)
- **Frontend Foundation**: [App.tsx](../../frontend/src/app/App.tsx), [AppStatusStore.ts](../../frontend/src/stores/AppStatusStore.ts), [DashboardPage.tsx](../../frontend/src/features/dashboard/DashboardPage.tsx)
- **Infrastructure**: [docker-compose.yml](../../deployment/docker-compose.yml), [ci.yml](../../.github/workflows/ci.yml), [.env.example](../../.env.example)

## Verification

- Backend: `uv run ruff format --check app tests`, `uv run ruff check app tests`, `uv run mypy app tests`, `uv run pytest -v tests/unit` (19 passed), PostgreSQL integration test (1 passed).
- Frontend: `npm run format:check`, `npm run lint`, `npm run typecheck`, `npm test` (5 passed), `npm run build`.
