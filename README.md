# Personal AI Assistant

Modular monolith built with Clean Architecture, FastAPI, PostgreSQL, LangGraph, MCP, React, TypeScript, and MobX.

## Current Status

**Phase 1 — Project Foundation** is implemented:
- Clean Architecture modular monolith directory layout (`backend/` and `frontend/`).
- Centralised Pydantic configuration with secret redaction and startup validation.
- Structured JSON logging with `X-Request-ID` correlation middleware.
- Centralised `ApplicationError` exception hierarchy and FastAPI handlers.
- Async SQLAlchemy 2.x PostgreSQL engine manager with `/health/live` and `/health/ready`.
- React + TypeScript + Vite + Tailwind CSS + MobX frontend shell with typed API client.
- Docker Compose configuration for local PostgreSQL (development and test databases) and backend service.
- GitHub Actions CI pipeline for linting, formatting, type checking, unit/integration tests, and production builds.

## Local Setup

### 1. Environment Variables

```bash
cp .env.example .env
```

### 2. PostgreSQL via Docker Compose

```bash
docker compose -f deployment/docker-compose.yml up -d postgres
```

### 3. Backend

```bash
cd backend
uv sync --python 3.12
uv run uvicorn app.main:app --reload --port 8000
```

Verify health endpoints:
- `GET http://localhost:8000/health/live`
- `GET http://localhost:8000/health/ready`

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

## Verification Commands

### Backend

```bash
cd backend
uv run ruff format --check app tests
uv run ruff check app tests
uv run mypy app tests
uv run pytest tests/unit
```

### Frontend

```bash
cd frontend
npm run format:check
npm run lint
npm run typecheck
npm test
npm run build
```
