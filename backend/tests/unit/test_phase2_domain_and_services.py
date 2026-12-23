"""Unit tests for Phase 2 domain entities, business invariants, and application services."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import SecretStr

from app.application.dto.auth import LoginUserInput, RegisterUserInput, UpdateProfileInput
from app.application.dto.memory import SaveMemoryInput
from app.application.dto.reminders import CreateReminderInput, UpdateReminderInput
from app.application.dto.tasks import CreateTaskInput, UpdateTaskInput
from app.application.services.auth_service import AuthService
from app.application.services.dashboard_service import DashboardService
from app.application.services.memory_service import MemoryService
from app.application.services.reminder_service import ReminderService
from app.application.services.task_service import TaskService
from app.core.config import Settings
from app.core.exceptions import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.domain.conversations.entities import (
    AgentRun,
    Channel,
    Conversation,
    Message,
    ToolExecution,
)
from app.domain.exceptions import (
    DomainConflictError,
    DomainPermissionError,
    DomainValidationError,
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
from app.infrastructure.ai.embeddings import cosine_similarity


class _InMemoryUserRepo:
    def __init__(self, store: dict[uuid.UUID, User]) -> None:
        self._store = store

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self._store.get(user_id)

    async def get_by_ids(self, user_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, User]:
        return {uid: self._store[uid] for uid in user_ids if uid in self._store}

    async def get_by_email(self, email: str) -> User | None:
        target = email.strip().lower()
        return next((u for u in self._store.values() if u.email == target), None)

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return next((u for u in self._store.values() if u.telegram_id == telegram_id), None)

    async def create(self, user: User) -> User:
        self._store[user.id] = user
        return user

    async def update(self, user: User) -> User:
        self._store[user.id] = user
        return user


class _InMemoryTaskRepo:
    def __init__(self, store: dict[uuid.UUID, Task]) -> None:
        self._store = store

    async def create(self, task: Task) -> Task:
        self._store[task.id] = task
        return task

    async def get_by_id_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> Task | None:
        task = self._store.get(task_id)
        return task if task and task.user_id == user_id else None

    async def get_by_ids(self, task_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Task]:
        return {tid: self._store[tid] for tid in task_ids if tid in self._store}

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: TaskStatus | None = None,
        priority: TaskPriority | None = None,
        search: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Task]:
        items = [t for t in self._store.values() if t.user_id == user_id]
        if status is not None:
            items = [t for t in items if t.status == status]
        if priority is not None:
            items = [t for t in items if t.priority == priority]
        if search:
            q = search.lower()
            items = [t for t in items if q in t.title.lower() or q in t.description.lower()]
        return items[offset : offset + limit]

    async def update(self, task: Task) -> Task:
        self._store[task.id] = task
        return task

    async def delete_for_user(self, task_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        task = self._store.get(task_id)
        if task and task.user_id == user_id:
            del self._store[task_id]
            return True
        return False

    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        counts: dict[str, int] = {}
        for task in self._store.values():
            if task.user_id == user_id:
                counts[task.status.value] = counts.get(task.status.value, 0) + 1
        return counts


class _InMemoryReminderRepo:
    def __init__(self, store: dict[uuid.UUID, Reminder]) -> None:
        self._store = store

    async def create(self, reminder: Reminder) -> Reminder:
        self._store[reminder.id] = reminder
        return reminder

    async def get_by_id_for_user(
        self, reminder_id: uuid.UUID, user_id: uuid.UUID
    ) -> Reminder | None:
        rem = self._store.get(reminder_id)
        return rem if rem and rem.user_id == user_id else None

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        status: ReminderStatus | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Reminder]:
        items = [r for r in self._store.values() if r.user_id == user_id]
        if status is not None:
            items = [r for r in items if r.status == status]
        return items[offset : offset + limit]

    async def update(self, reminder: Reminder) -> Reminder:
        self._store[reminder.id] = reminder
        return reminder

    async def count_by_status_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        counts: dict[str, int] = {}
        for rem in self._store.values():
            if rem.user_id == user_id:
                counts[rem.status.value] = counts.get(rem.status.value, 0) + 1
        return counts

    async def claim_due_reminders(
        self,
        *,
        now: datetime,
        batch_size: int,
        stale_before: datetime,
    ) -> Sequence[Reminder]:
        return []

    async def record_delivery_attempt(
        self, *, reminder: Reminder, delivery: ReminderDelivery
    ) -> bool:
        return True

    async def count_delivery_attempts(self, reminder_id: uuid.UUID) -> int:
        return 0

    async def get_next_pending_scheduled_at(
        self, *, lease_timeout_seconds: int = 300
    ) -> datetime | None:
        return None


class _InMemoryMemoryRepo:
    def __init__(self, store: dict[uuid.UUID, Memory]) -> None:
        self._store = store

    async def create(self, memory: Memory) -> Memory:
        self._store[memory.id] = memory
        return memory

    async def search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None = None,
        category: str | None = None,
        limit: int = 20,
    ) -> Sequence[Memory]:
        items = [m for m in self._store.values() if m.user_id == user_id]
        if category:
            items = [m for m in items if m.category == category.lower()]
        if query:
            items = [m for m in items if query.lower() in m.content.lower()]
        return items[:limit]

    async def hybrid_search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        category: str | None = None,
        limit: int = 10,
    ) -> Sequence[Memory]:
        items = [m for m in self._store.values() if m.user_id == user_id]
        if category:
            items = [m for m in items if m.category == category.lower()]
        q_tokens = {tok for tok in query.lower().split() if len(tok) >= 2}

        def _score(mem: Memory) -> float:
            kw = sum(1 for tok in q_tokens if tok in mem.content.lower())
            vec = cosine_similarity(query_embedding, mem.embedding) if query_embedding else 0.0
            return (0.4 * kw) + vec

        ranked = sorted(items, key=_score, reverse=True)
        return [m for m in ranked if _score(m) > 0][:limit] or ranked[:limit]

    async def delete_for_user(self, memory_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        mem = self._store.get(memory_id)
        if mem and mem.user_id == user_id:
            del self._store[memory_id]
            return True
        return False


class _InMemoryKnowledgeRepo:
    def __init__(
        self,
        docs: dict[uuid.UUID, KnowledgeDocument],
        chunks: dict[uuid.UUID, KnowledgeChunk],
        summaries: dict[uuid.UUID, ConversationSummary],
    ) -> None:
        self._docs = docs
        self._chunks = chunks
        self._summaries = summaries

    async def create_document_with_chunks(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[KnowledgeChunk],
    ) -> KnowledgeDocument:
        self._docs[document.id] = document
        for chunk in chunks:
            self._chunks[chunk.id] = chunk
        return document

    async def list_documents_for_user(
        self,
        user_id: uuid.UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[KnowledgeDocument]:
        items = [d for d in self._docs.values() if d.user_id == user_id]
        items.sort(key=lambda d: d.created_at, reverse=True)
        return items[offset : offset + limit]

    async def get_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> KnowledgeDocument | None:
        doc = self._docs.get(document_id)
        return doc if doc and doc.user_id == user_id else None

    async def delete_document_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        doc = self._docs.get(document_id)
        if doc and doc.user_id == user_id:
            del self._docs[document_id]
            for cid in [k for k, c in self._chunks.items() if c.document_id == document_id]:
                del self._chunks[cid]
            return True
        return False

    async def hybrid_search_chunks(
        self,
        user_id: uuid.UUID,
        *,
        query: str,
        query_embedding: Sequence[float] | None = None,
        document_id: uuid.UUID | None = None,
        limit: int = 5,
    ) -> Sequence[KnowledgeSearchHit]:
        q_tokens = {tok for tok in query.lower().split() if len(tok) >= 2}
        scored: list[tuple[float, KnowledgeSearchHit]] = []
        for chunk in self._chunks.values():
            if chunk.user_id != user_id:
                continue
            if document_id is not None and chunk.document_id != document_id:
                continue
            doc = self._docs.get(chunk.document_id)
            doc_title = doc.title if doc else "Document"
            lowered = chunk.content.lower()
            kw_hits = sum(1 for tok in q_tokens if tok in lowered)
            vec_score = (
                cosine_similarity(query_embedding, chunk.embedding) if query_embedding else 0.0
            )
            if kw_hits == 0 and vec_score < 0.20:
                continue
            match_type = (
                "hybrid"
                if kw_hits > 0 and vec_score >= 0.20
                else ("vector" if vec_score >= 0.20 else "fts")
            )
            combined = (0.3 * kw_hits) + vec_score
            scored.append(
                (
                    combined,
                    KnowledgeSearchHit(
                        chunk_id=chunk.id,
                        document_id=chunk.document_id,
                        document_title=doc_title,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        score=combined,
                        match_type=match_type,
                    ),
                )
            )
        scored.sort(key=lambda item: item[0], reverse=True)
        return [item[1] for item in scored[:limit]]

    async def get_conversation_summary(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ConversationSummary | None:
        summary = self._summaries.get(conversation_id)
        return summary if summary and summary.user_id == user_id else None

    async def upsert_conversation_summary(
        self,
        summary: ConversationSummary,
    ) -> ConversationSummary:
        self._summaries[summary.conversation_id] = summary
        return summary


class _InMemoryConversationRepo:
    async def get_or_create_for_channel(
        self,
        *,
        user_id: uuid.UUID,
        channel: Channel,
        conversation_id: uuid.UUID | None = None,
        reuse_channel_thread: bool = False,
    ) -> Conversation:
        return Conversation(id=uuid.uuid4(), user_id=user_id, channel=channel)

    async def get_by_id_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        return None

    async def set_pending_confirmation(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        pending_calls: list[dict[str, object]] | None,
    ) -> None:
        return None

    async def list_for_user(self, user_id: uuid.UUID, *, limit: int = 50) -> Sequence[Conversation]:
        return []

    async def add_message(self, message: Message) -> Message:
        return message

    async def list_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[Message]:
        return []


class _InMemoryAgentRunRepo:
    async def create_run(self, run: AgentRun) -> AgentRun:
        return run

    async def get_run_by_id(self, run_id: uuid.UUID, user_id: uuid.UUID) -> AgentRun | None:
        return None

    async def update_run(self, run: AgentRun) -> AgentRun:
        return run

    async def add_tool_execution(self, execution: ToolExecution) -> ToolExecution:
        return execution

    async def list_runs_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[AgentRun]:
        return []

    async def list_tool_executions(
        self, agent_run_id: uuid.UUID, user_id: uuid.UUID
    ) -> Sequence[ToolExecution]:
        return []

    async def list_tool_executions_for_runs(
        self, agent_run_ids: Sequence[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[ToolExecution]]:
        return {rid: [] for rid in agent_run_ids}


class _InMemoryTelegramRepo:
    def __init__(self) -> None:
        self.updates: dict[int, str] = {}
        self.attempts: dict[int, int] = {}
        self.claimed_at: dict[int, datetime] = {}
        self.next_attempt_at: dict[int, datetime] = {}
        self.codes: dict[str, tuple[uuid.UUID, datetime, datetime | None]] = {}

    async def claim_update(
        self,
        *,
        update_id: int,
        telegram_user_id: int | None,
        now: datetime,
        max_attempts: int,
    ) -> bool:
        state = self.updates.get(update_id)
        stale = self.claimed_at.get(update_id, now) < now - timedelta(minutes=5)
        retryable = state == "failed" and self.attempts.get(update_id, 0) < max_attempts
        retryable = retryable and self.next_attempt_at.get(update_id, now) <= now
        expired = state == "processing" and stale and self.attempts.get(update_id, 0) < max_attempts
        if state in {"completed", "dead_letter"} or not (state is None or retryable or expired):
            return False
        self.updates[update_id] = "processing"
        self.attempts[update_id] = self.attempts.get(update_id, 0) + 1
        self.claimed_at[update_id] = now
        self.next_attempt_at.pop(update_id, None)
        return True

    async def get_update_status(self, *, update_id: int) -> str | None:
        return self.updates.get(update_id)

    async def complete_update(self, *, update_id: int, processed_at: datetime) -> None:
        self.updates[update_id] = "completed"

    async def fail_update(self, *, update_id: int, failed_at: datetime, max_attempts: int) -> bool:
        final_failure = self.attempts.get(update_id, 0) >= max_attempts
        self.updates[update_id] = "dead_letter" if final_failure else "failed"
        if final_failure:
            self.next_attempt_at.pop(update_id, None)
        else:
            self.next_attempt_at[update_id] = failed_at + timedelta(
                seconds=min(60 * self.attempts[update_id], 900)
            )
        return final_failure

    async def get_next_update_offset(self, *, now: datetime, max_attempts: int) -> int | None:
        stale_before = now - timedelta(minutes=5)
        for update_id, state in list(self.updates.items()):
            if (
                state == "processing"
                and self.claimed_at[update_id] < stale_before
                and self.attempts[update_id] >= max_attempts
            ):
                self.updates[update_id] = "dead_letter"
        pending = [
            update_id
            for update_id, state in self.updates.items()
            if state == "processing"
            or (state == "failed" and self.attempts[update_id] < max_attempts)
        ]
        if pending:
            return min(pending)
        terminal = [
            update_id
            for update_id, state in self.updates.items()
            if state in {"completed", "dead_letter"}
        ]
        return max(terminal) + 1 if terminal else None

    async def create_link_code(
        self, *, code: str, user_id: uuid.UUID, expires_at: datetime
    ) -> None:
        self.codes[code] = (user_id, expires_at, None)

    async def consume_link_code(self, *, code: str, now: datetime) -> uuid.UUID | None:
        entry = self.codes.get(code.strip())
        if entry is None:
            return None
        uid, exp, used = entry
        if used is not None or exp < now:
            return None
        self.codes[code.strip()] = (uid, exp, now)
        return uid


@pytest.mark.asyncio
async def test_telegram_poll_offset_retries_failed_updates_before_acknowledging_later_ones() -> (
    None
):
    repo = _InMemoryTelegramRepo()
    now = datetime.now(tz=UTC)
    max_attempts = 3

    assert await repo.claim_update(
        update_id=100,
        telegram_user_id=1,
        now=now,
        max_attempts=max_attempts,
    )
    assert not await repo.fail_update(
        update_id=100,
        failed_at=now,
        max_attempts=max_attempts,
    )

    assert await repo.claim_update(
        update_id=101,
        telegram_user_id=1,
        now=now,
        max_attempts=max_attempts,
    )
    await repo.complete_update(update_id=101, processed_at=now)
    assert await repo.get_next_update_offset(now=now, max_attempts=max_attempts) == 100

    for attempt in range(2, max_attempts + 1):
        assert await repo.claim_update(
            update_id=100,
            telegram_user_id=1,
            now=now + timedelta(minutes=attempt * 2),
            max_attempts=max_attempts,
        )
        is_final = await repo.fail_update(
            update_id=100,
            failed_at=now + timedelta(minutes=attempt * 2),
            max_attempts=max_attempts,
        )

    assert is_final
    assert await repo.get_next_update_offset(now=now, max_attempts=max_attempts) == 102


class _FakeUnitOfWork:
    """In-memory UnitOfWork supporting commit and rollback semantics."""

    def __init__(self) -> None:
        self._committed_users: dict[uuid.UUID, User] = {}
        self._committed_tasks: dict[uuid.UUID, Task] = {}
        self._committed_reminders: dict[uuid.UUID, Reminder] = {}
        self._committed_memories: dict[uuid.UUID, Memory] = {}
        self._committed_docs: dict[uuid.UUID, KnowledgeDocument] = {}
        self._committed_chunks: dict[uuid.UUID, KnowledgeChunk] = {}
        self._committed_summaries: dict[uuid.UUID, ConversationSummary] = {}
        self.rolled_back = False

        self.users = _InMemoryUserRepo(self._committed_users)
        self.tasks = _InMemoryTaskRepo(self._committed_tasks)
        self.reminders = _InMemoryReminderRepo(self._committed_reminders)
        self.memories = _InMemoryMemoryRepo(self._committed_memories)
        self.knowledge = _InMemoryKnowledgeRepo(
            self._committed_docs,
            self._committed_chunks,
            self._committed_summaries,
        )
        self.conversations = _InMemoryConversationRepo()
        self.agent_runs = _InMemoryAgentRunRepo()
        self.telegram = _InMemoryTelegramRepo()

    async def __aenter__(self) -> _FakeUnitOfWork:
        self._staged_users = dict(self._committed_users)
        self._staged_tasks = dict(self._committed_tasks)
        self._staged_reminders = dict(self._committed_reminders)
        self._staged_memories = dict(self._committed_memories)
        self._staged_docs = dict(self._committed_docs)
        self._staged_chunks = dict(self._committed_chunks)
        self._staged_summaries = dict(self._committed_summaries)
        self.users = _InMemoryUserRepo(self._staged_users)
        self.tasks = _InMemoryTaskRepo(self._staged_tasks)
        self.reminders = _InMemoryReminderRepo(self._staged_reminders)
        self.memories = _InMemoryMemoryRepo(self._staged_memories)
        self.knowledge = _InMemoryKnowledgeRepo(
            self._staged_docs,
            self._staged_chunks,
            self._staged_summaries,
        )
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        if exc_type is not None:
            await self.rollback()

    async def commit(self) -> None:
        self._committed_users = dict(self._staged_users)
        self._committed_tasks = dict(self._staged_tasks)
        self._committed_reminders = dict(self._staged_reminders)
        self._committed_memories = dict(self._staged_memories)
        self._committed_docs = dict(self._staged_docs)
        self._committed_chunks = dict(self._staged_chunks)
        self._committed_summaries = dict(self._staged_summaries)

    async def rollback(self) -> None:
        self.rolled_back = True


def _settings() -> Settings:
    return Settings(
        app_env="test",
        secret_key=SecretStr("phase2-unit-test-secret-key-at-least-32-chars"),
    )


@pytest.mark.asyncio
async def test_task_lifecycle_and_validation() -> None:
    uow = _FakeUnitOfWork()
    service = TaskService(uow)
    user_id = uuid.uuid4()

    created = await service.create_task(
        user_id,
        CreateTaskInput(title="Write Phase 2 tests", priority=TaskPriority.HIGH),
    )
    assert created.status == TaskStatus.PENDING
    assert created.priority == TaskPriority.HIGH

    updated = await service.update_task(
        user_id,
        created.id,
        UpdateTaskInput(title="Write comprehensive tests", status=TaskStatus.IN_PROGRESS),
    )
    assert updated.title == "Write comprehensive tests"
    assert updated.status == TaskStatus.IN_PROGRESS

    completed = await service.complete_task(user_id, created.id)
    assert completed.status == TaskStatus.COMPLETED
    assert completed.completed_at is not None

    with pytest.raises(DomainValidationError):
        Task(id=uuid.uuid4(), user_id=user_id, title="   ")

    with pytest.raises(DomainValidationError):
        Task(
            id=uuid.uuid4(),
            user_id=user_id,
            title="Naive due",
            due_at=datetime(2026, 12, 17, 12, 0),
        )


@pytest.mark.asyncio
async def test_task_cannot_be_completed_after_cancellation() -> None:
    task = Task(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Cancelled work",
        status=TaskStatus.CANCELLED,
    )
    with pytest.raises(DomainConflictError):
        task.complete()


@pytest.mark.asyncio
async def test_user_level_isolation_on_tasks_reminders_and_memories() -> None:
    uow = _FakeUnitOfWork()
    task_svc = TaskService(uow)
    rem_svc = ReminderService(uow)
    mem_svc = MemoryService(uow)

    alice = uuid.uuid4()
    bob = uuid.uuid4()

    alice_task = await task_svc.create_task(alice, CreateTaskInput(title="Alice private task"))
    alice_rem = await rem_svc.create_reminder(
        alice,
        CreateReminderInput(
            title="Alice private reminder",
            scheduled_at=datetime.now(tz=UTC) + timedelta(hours=1),
        ),
    )
    alice_mem = await mem_svc.save_memory(
        alice,
        SaveMemoryInput(category="preference", content="Prefers morning summaries"),
    )

    with pytest.raises(ResourceNotFoundError):
        await task_svc.get_task(bob, alice_task.id)
    with pytest.raises(ResourceNotFoundError):
        await task_svc.update_task(bob, alice_task.id, UpdateTaskInput(title="Hijacked"))
    with pytest.raises(ResourceNotFoundError):
        await task_svc.delete_task(bob, alice_task.id)

    with pytest.raises(ResourceNotFoundError):
        await rem_svc.get_reminder(bob, alice_rem.id)
    with pytest.raises(ResourceNotFoundError):
        await rem_svc.cancel_reminder(bob, alice_rem.id)

    assert await mem_svc.search_memory(bob, query="morning") == []
    with pytest.raises(ResourceNotFoundError):
        await mem_svc.delete_memory(bob, alice_mem.id)


@pytest.mark.asyncio
async def test_reminder_timezone_conversion_and_cancellation() -> None:
    uow = _FakeUnitOfWork()
    rem_svc = ReminderService(uow)
    user_id = uuid.uuid4()

    ist_tz = timezone(timedelta(hours=5, minutes=30))
    local_time = datetime(2026, 12, 20, 15, 30, tzinfo=ist_tz)
    created = await rem_svc.create_reminder(
        user_id,
        CreateReminderInput(title="Call dentist", scheduled_at=local_time),
    )
    assert created.scheduled_at.tzinfo == UTC
    assert created.scheduled_at.hour == 10
    assert created.scheduled_at.minute == 0

    rescheduled = await rem_svc.update_reminder(
        user_id,
        created.id,
        UpdateReminderInput(scheduled_at=local_time + timedelta(hours=2)),
    )
    assert rescheduled.scheduled_at.hour == 12

    cancelled = await rem_svc.cancel_reminder(user_id, created.id)
    assert cancelled.status == ReminderStatus.CANCELLED


@pytest.mark.asyncio
async def test_memory_requires_explicit_consent() -> None:
    uow = _FakeUnitOfWork()
    mem_svc = MemoryService(uow)
    with pytest.raises(DomainPermissionError):
        await mem_svc.save_memory(
            uuid.uuid4(),
            SaveMemoryInput(
                category="preference",
                content="Should fail",
                consent_metadata={"consented": False},
            ),
        )


@pytest.mark.asyncio
async def test_unit_of_work_rolls_back_on_error() -> None:
    uow = _FakeUnitOfWork()
    user_id = uuid.uuid4()

    with pytest.raises(RuntimeError, match="boom"):
        async with uow:
            await uow.tasks.create(Task(id=uuid.uuid4(), user_id=user_id, title="Uncommitted"))
            raise RuntimeError("boom")

    assert uow.rolled_back is True
    assert await TaskService(uow).list_tasks(user_id) == []


@pytest.mark.asyncio
async def test_auth_service_register_login_and_profile_timezone() -> None:
    uow = _FakeUnitOfWork()
    auth = AuthService(uow, _settings())

    reg = await auth.register(
        RegisterUserInput(
            email="Alice@Example.com",
            password="StrongPassword123!",
            display_name="Alice",
            timezone="Asia/Kolkata",
        )
    )
    assert reg.user.email == "alice@example.com"
    assert reg.user.timezone == "Asia/Kolkata"

    with pytest.raises(ConflictError):
        await auth.register(
            RegisterUserInput(email="alice@example.com", password="StrongPassword123!")
        )

    login_ok = await auth.login(
        LoginUserInput(email="alice@example.com", password="StrongPassword123!")
    )
    assert login_ok.user.id == reg.user.id

    with pytest.raises(PermissionDeniedError):
        await auth.login(LoginUserInput(email="alice@example.com", password="wrong"))

    updated = await auth.update_profile(
        reg.user.id,
        UpdateProfileInput(timezone="America/New_York"),
    )
    assert updated.timezone == "America/New_York"

    with pytest.raises(DomainValidationError):
        await auth.update_profile(reg.user.id, UpdateProfileInput(timezone="Invalid/Zone"))


@pytest.mark.asyncio
async def test_dashboard_summary_aggregates_user_counts() -> None:
    uow = _FakeUnitOfWork()
    task_svc = TaskService(uow)
    rem_svc = ReminderService(uow)
    dash_svc = DashboardService(uow)
    user_id = uuid.uuid4()

    t1 = await task_svc.create_task(user_id, CreateTaskInput(title="T1"))
    await task_svc.create_task(user_id, CreateTaskInput(title="T2"))
    await task_svc.complete_task(user_id, t1.id)
    await rem_svc.create_reminder(
        user_id,
        CreateReminderInput(
            title="R1",
            scheduled_at=datetime.now(tz=UTC) + timedelta(minutes=10),
        ),
    )

    summary = await dash_svc.get_summary(user_id)
    assert summary.tasks_total == 2
    assert summary.tasks_pending == 1
    assert summary.tasks_completed == 1
    assert summary.reminders_scheduled == 1
