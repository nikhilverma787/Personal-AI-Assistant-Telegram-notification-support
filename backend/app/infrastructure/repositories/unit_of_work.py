"""SQLAlchemy Unit of Work providing explicit transaction boundaries."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.infrastructure.repositories.agent_run_repository import SqlAlchemyAgentRunRepository
from app.infrastructure.repositories.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.infrastructure.repositories.knowledge_repository import SqlAlchemyKnowledgeRepository
from app.infrastructure.repositories.memory_repository import SqlAlchemyMemoryRepository
from app.infrastructure.repositories.reminder_repository import SqlAlchemyReminderRepository
from app.infrastructure.repositories.task_repository import SqlAlchemyTaskRepository
from app.infrastructure.repositories.telegram_repository import SqlAlchemyTelegramRepository
from app.infrastructure.repositories.user_repository import SqlAlchemyUserRepository


class SqlAlchemyUnitOfWork:
    """Async context manager wrapping a single SQLAlchemy transaction."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> SqlAlchemyUnitOfWork:
        self._session = self._session_factory()
        self.users = SqlAlchemyUserRepository(self._session)
        self.tasks = SqlAlchemyTaskRepository(self._session)
        self.reminders = SqlAlchemyReminderRepository(self._session)
        self.memories = SqlAlchemyMemoryRepository(self._session)
        self.knowledge = SqlAlchemyKnowledgeRepository(self._session)
        self.conversations = SqlAlchemyConversationRepository(self._session)
        self.agent_runs = SqlAlchemyAgentRunRepository(self._session)
        self.telegram = SqlAlchemyTelegramRepository(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                await self._session.rollback()
        finally:
            await self._session.close()
            self._session = None

    async def commit(self) -> None:
        """Commit the active database transaction."""
        if self._session is not None:
            await self._session.commit()

    async def rollback(self) -> None:
        """Roll back the active database transaction."""
        if self._session is not None:
            await self._session.rollback()
