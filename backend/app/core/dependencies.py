"""FastAPI dependency injection providers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.dto.auth import UserDTO
from app.application.interfaces.ai_provider import AIProvider
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.telegram import TelegramClient
from app.application.services.assistant_service import AssistantService
from app.application.services.auth_service import AuthService
from app.application.services.dashboard_service import DashboardService
from app.application.services.knowledge_service import KnowledgeService
from app.application.services.memory_service import MemoryService
from app.application.services.reminder_dispatch_service import DispatchRemindersService
from app.application.services.reminder_service import ReminderService
from app.application.services.task_service import TaskService
from app.application.services.telegram_service import TelegramService
from app.core.config import Settings
from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from app.core.security import decode_access_token
from app.infrastructure.ai.embeddings import MockEmbeddingProvider
from app.infrastructure.database.session import DatabaseManager
from app.infrastructure.repositories.unit_of_work import SqlAlchemyUnitOfWork

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    """Resolve the active Settings instance from application state."""
    return cast("Settings", request.app.state.settings)


def get_ai_provider(request: Request) -> AIProvider:
    """Resolve the initialised AIProvider from application state."""
    return cast("AIProvider", request.app.state.ai_provider)


def get_embedding_provider(request: Request) -> EmbeddingProvider:
    """Resolve the initialised EmbeddingProvider from application state."""
    provider = getattr(request.app.state, "embedding_provider", None)
    if provider is None:
        return MockEmbeddingProvider()
    return cast("EmbeddingProvider", provider)


def get_database_manager(request: Request) -> DatabaseManager:
    """Resolve the DatabaseManager instance from application state."""
    return cast("DatabaseManager", request.app.state.db_manager)


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield a transactional async SQLAlchemy session."""
    db_manager = get_database_manager(request)
    async for session in db_manager.session_scope():
        yield session


def get_unit_of_work(
    db_manager: DatabaseManager = Depends(get_database_manager),
) -> SqlAlchemyUnitOfWork:
    """Provide a fresh UnitOfWork bound to the database session factory."""
    return SqlAlchemyUnitOfWork(db_manager.session_factory)


def get_auth_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    settings: Settings = Depends(get_app_settings),
) -> AuthService:
    """Provide AuthService instance."""
    return AuthService(uow=uow, settings=settings)


def get_task_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> TaskService:
    """Provide TaskService instance."""
    return TaskService(uow=uow)


def get_reminder_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> ReminderService:
    """Provide ReminderService instance."""
    return ReminderService(uow=uow)


def get_memory_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
) -> MemoryService:
    """Provide MemoryService instance."""
    return MemoryService(uow=uow, embedding_provider=embedding_provider)


def get_knowledge_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
) -> KnowledgeService:
    """Provide KnowledgeService instance."""
    return KnowledgeService(uow=uow, embedding_provider=embedding_provider)


def get_dashboard_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> DashboardService:
    """Provide DashboardService instance."""
    return DashboardService(uow=uow)


def get_assistant_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    ai_provider: AIProvider = Depends(get_ai_provider),
    embedding_provider: EmbeddingProvider = Depends(get_embedding_provider),
    settings: Settings = Depends(get_app_settings),
) -> AssistantService:
    """Provide AssistantService instance."""
    return AssistantService(
        uow=uow,
        ai_provider=ai_provider,
        embedding_provider=embedding_provider,
        max_steps=settings.agent_max_steps,
        max_tool_rounds=settings.agent_max_tool_rounds,
        context_token_budget=settings.ai_context_token_budget,
        run_token_budget=settings.ai_run_token_budget,
    )


def get_telegram_client(request: Request) -> TelegramClient:
    """Resolve the TelegramClient from application state."""
    return cast("TelegramClient", request.app.state.telegram_client)


def get_telegram_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    telegram_client: TelegramClient = Depends(get_telegram_client),
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> TelegramService:
    """Provide TelegramService instance."""
    return TelegramService(
        uow=uow,
        telegram_client=telegram_client,
        assistant_service=assistant_service,
    )


def get_dispatch_reminders_service(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    telegram_client: TelegramClient = Depends(get_telegram_client),
    settings: Settings = Depends(get_app_settings),
) -> DispatchRemindersService:
    """Provide DispatchRemindersService instance."""
    return DispatchRemindersService(
        uow=uow,
        telegram_client=telegram_client,
        batch_size=settings.reminder_batch_size,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_app_settings),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserDTO:
    """Authenticate bearer JWT and resolve the active user profile."""
    if credentials is None or not credentials.credentials:
        raise PermissionDeniedError("Authentication credentials are required.")
    user_id = decode_access_token(
        token=credentials.credentials,
        secret_key=settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    try:
        return await auth_service.get_profile(user_id)
    except ResourceNotFoundError as exc:
        raise PermissionDeniedError("Authenticated user account is invalid.") from exc
