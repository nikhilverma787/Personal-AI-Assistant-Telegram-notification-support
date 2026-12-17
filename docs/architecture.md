# Architecture Overview

## Clean Architecture Layers (`backend/app/`)

1. **`domain/`**: Pure business entities, value objects, domain rules, and domain exceptions. Must never import FastAPI, SQLAlchemy, LangGraph, Telegram SDK, or AI provider SDKs.
2. **`application/`**: Use-case services, repository/provider interfaces (`Protocol`s), DTOs, and explicit transaction boundaries.
3. **`infrastructure/`**: SQLAlchemy 2.x async engine/session management (`database/session.py`), repository implementations, AI provider adapters, Telegram adapter, and storage adapters.
4. **`api/`**: FastAPI routes, request/response schemas, and health endpoints. All routes delegate business logic to application services.
5. **`core/`**: Cross-cutting concerns:
   - `config.py`: Pydantic `BaseSettings` with secret masking and startup validation.
   - `logging.py`: Single-line JSON logging with `X-Request-ID` correlation context.
   - `exceptions.py`: `ApplicationError` hierarchy and centralised FastAPI handlers.
   - `security.py`: Secret/DSN redaction and request ID helpers.
   - `dependencies.py`: Dependency injection providers.
6. **`agents/`**, **`mcp/`**, **`workers/`**: Dedicated modules for LangGraph orchestration, official Python MCP server tools, and reminder dispatch workers (implemented in Phases 4 and 6).

## Frontend Architecture (`frontend/src/`)

- **`services/`**: Typed HTTP clients (`ApiClient`, `HealthService`) keeping `fetch` out of React components.
- **`stores/`**: Focused MobX stores (`AppStatusStore`, `RootStore`) using `makeAutoObservable`, actions for mutations, computed getters for derived state, and request tokens to ignore stale responses.
- **`features/`**: Feature-oriented UI modules (`auth`, `dashboard`, `tasks`, `reminders`, `assistant`, `settings`).
- **`components/`**: Reusable UI primitives.
- **`routes/`** & **`app/`**: Routing, store context provider, and application root.
