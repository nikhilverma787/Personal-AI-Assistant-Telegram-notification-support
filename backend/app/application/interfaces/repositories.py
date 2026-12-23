"""Repository and Unit of Work Protocol interfaces for the application layer."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.domain.conversations.entities import (
    AgentRun,
    Channel,
    Conversation,
    Message,
    ToolExecution,
)
from app.domain.knowledge.entities import (
    ConversationSummary,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeSearchHit,
)
from app.domain.memory.entities import Memory
from app.domain.reminders.entities import Reminder, ReminderDelivery, ReminderStatus
from app.domain.tasks.entities import Task, TaskPriority, TaskStatus
from app.domain.users.entities import User


class UserRepository(Protocol):
    """Persistence contract for User aggregates."""

    async def get_by_id(self, user_id: uuid.UUID) -> User | None: ...
    async def get_by_ids(self, user_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, User]: ...
    async def get_by_email(self, email: str) -> User | None: ...
    async def get_by_telegram_id(self, telegram_id: int) -> User | None: ...
    async def create(self, user: User) -> User: ...
    async def update(self, user: User) -> User: ...


class TaskRepository(Protocol):
    """Persistence contract for user-scoped Task aggregates."""

    async def create(self, task: Task) -> Task: ...
    async def get_by_id_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Task | None: ...
    async def get_by_ids(self, task_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Task]: ...
    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Task]: ...
    async def update(self, task: Task) -> Task: ...
    async def delete_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> bool: ...
    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]: ...


class ReminderRepository(Protocol):
    """Persistence contract for user-scoped Reminder aggregates and deliveries."""

    async def create(self, reminder: Reminder) -> Reminder: ...
    async def get_by_id_for_user(
        self, reminder_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reminder | None: ...
    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Reminder]: ...
    async def update(self, reminder: Reminder) -> Reminder: ...
    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]: ...
    async def claim_due_reminders(
        self,
        *,
        now: datetime,
        batch_size: int,
        stale_before: datetime,
    ) -> Sequence[Reminder]: ...
    async def record_delivery_attempt(
        self,
        *,
        reminder: Reminder,
        delivery: ReminderDelivery,
    ) -> bool: ...
    async def count_delivery_attempts(self, reminder_id: uuid.UUID) -> int: ...
    async def get_next_pending_scheduled_at(
        self, *, lease_timeout_seconds: int = 300
    ) -> datetime | None: ...


class MemoryRepository(Protocol):
    """Persistence contract for user-authorised memories."""

    async def create(self, memory: Memory) -> Memory: ...
    async def search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None = None,
        category: str | None = None,
        limit: int = 20,
    ) -> Sequence[Memory]: ...
    async def hybrid_search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        category: str | None = None,
        limit: int = 10,
    ) -> Sequence[Memory]: ...
    async def delete_for_user(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> bool: ...


class KnowledgeRepository(Protocol):
    """Persistence contract for RAG knowledge documents, chunks, and summaries."""

    async def create_document_with_chunks(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[KnowledgeChunk],
    ) -> KnowledgeDocument: ...
    async def list_documents_for_user(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[KnowledgeDocument]: ...
    async def get_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> KnowledgeDocument | None: ...
    async def delete_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool: ...
    async def hybrid_search_chunks(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        document_id: uuid.UUID | None = None,
        limit: int = 5,
    ) -> Sequence[KnowledgeSearchHit]: ...
    async def get_conversation_summary(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ConversationSummary | None: ...
    async def upsert_conversation_summary(
        self,
        summary: ConversationSummary,
    ) -> ConversationSummary: ...


class ConversationRepository(Protocol):
    """Persistence contract for conversations and messages."""

    async def get_or_create_for_channel(
        self,
        *,
        user_id: uuid.UUID,
        channel: Channel,
        conversation_id: uuid.UUID | None = None,
        reuse_channel_thread: bool = False,
    ) -> Conversation: ...
    async def get_by_id_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None: ...
    async def set_pending_confirmation(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        pending_calls: list[dict[str, object]] | None,
    ) -> None: ...
    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[Conversation]: ...
    async def add_message(self, message: Message) -> Message: ...
    async def list_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[Message]: ...


class AgentRunRepository(Protocol):
    """Persistence contract for agent execution audit logs."""

    async def create_run(self, run: AgentRun) -> AgentRun: ...
    async def get_run_by_id(self, run_id: uuid.UUID, user_id: uuid.UUID) -> AgentRun | None: ...
    async def update_run(self, run: AgentRun) -> AgentRun: ...
    async def add_tool_execution(self, execution: ToolExecution) -> ToolExecution: ...
    async def list_runs_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[AgentRun]: ...
    async def list_tool_executions(
        self, agent_run_id: uuid.UUID, user_id: uuid.UUID
    ) -> Sequence[ToolExecution]: ...
    async def list_tool_executions_for_runs(
        self, agent_run_ids: Sequence[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[ToolExecution]]: ...


class TelegramRepository(Protocol):
    """Persistence contract for Telegram update deduplication and linking codes."""

    async def claim_update(
        self,
        *,
        update_id: int,
        telegram_user_id: int | None,
        now: datetime,
        max_attempts: int,
    ) -> bool: ...
    async def get_update_status(self, *, update_id: int) -> str | None: ...
    async def complete_update(self, *, update_id: int, processed_at: datetime) -> None: ...
    async def fail_update(
        self, *, update_id: int, failed_at: datetime, max_attempts: int
    ) -> bool: ...
    async def get_next_update_offset(self, *, now: datetime, max_attempts: int) -> int | None: ...
    async def create_link_code(
        self, *, code: str, user_id: uuid.UUID, expires_at: datetime
    ) -> None: ...
    async def consume_link_code(self, *, code: str, now: datetime) -> uuid.UUID | None: ...


class UnitOfWork(Protocol):
    """Explicit transaction boundary managing repositories."""

    @property
    def users(self) -> UserRepository: ...

    @property
    def tasks(self) -> TaskRepository: ...

    @property
    def reminders(self) -> ReminderRepository: ...

    @property
    def memories(self) -> MemoryRepository: ...

    @property
    def knowledge(self) -> KnowledgeRepository: ...

    @property
    def conversations(self) -> ConversationRepository: ...

    @property
    def agent_runs(self) -> AgentRunRepository: ...

    @property
    def telegram(self) -> TelegramRepository: ...

    async def __aenter__(self) -> UnitOfWork: ...
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None: ...
    async def commit(self) -> None: ...
    async def rollback(self) -> None: ...
