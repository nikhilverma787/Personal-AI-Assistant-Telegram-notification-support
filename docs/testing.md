# Testing Guide

## Backend Testing (`pytest`)

Run unit tests (no external database required):

```bash
cd backend
uv run pytest tests/unit
```

Run PostgreSQL integration tests against a real PostgreSQL instance:

```bash
cd backend
RUN_POSTGRES_INTEGRATION=1 \
DATABASE_TEST_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/personal_ai_test" \
uv run pytest tests/integration
```

## Static Checks (Backend)

```bash
cd backend
uv run ruff format --check app tests
uv run ruff check app tests
uv run mypy app tests
```

## Frontend Testing (`Vitest`) & Static Checks

```bash
cd frontend
npm test
npm run lint
npm run format:check
npm run typecheck
npm run build
```
