"""Unit tests for Phase 4 controlled LangGraph agent workflow."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from app.agents.budget import prune_context_to_budget
from app.application.dto.chat import ChatRequestInput
from app.application.interfaces.ai_provider import AIResponse, ChatMessage, TokenUsage, ToolCall
from app.application.interfaces.repositories import (
    AgentRunRepository,
    ConversationRepository,
)
from app.application.services.assistant_service import AssistantService
from app.core.exceptions import (
    ProviderRateLimitError,
    ProviderTimeoutError,
    ValidationError,
)
from app.domain.conversations.entities import (
    AgentRun,
    Channel,
    Conversation,
    Message,
    ToolExecution,
)
from app.domain.tasks.entities import Task
from app.domain.users.entities import User
from app.infrastructure.ai.mock import MockAIProvider
from tests.unit.test_phase2_domain_and_services import _FakeUnitOfWork


class _FullFakeUnitOfWork(_FakeUnitOfWork):
    """Extends _FakeUnitOfWork with stateful in-memory conversations and agent runs."""

    conversations: ConversationRepository  # type: ignore[assignment]
    agent_runs: AgentRunRepository  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self._conversations: dict[uuid.UUID, Conversation] = {}
        self._messages: list[Message] = []
        self._runs: dict[uuid.UUID, AgentRun] = {}
        self._tools: list[ToolExecution] = []

    async def __aenter__(self) -> _FullFakeUnitOfWork:
        await super().__aenter__()
        self.conversations = _StatefulConvRepo(self._conversations, self._messages)
        self.agent_runs = _StatefulRunRepo(self._runs, self._tools)
        return self


class _StatefulConvRepo:
    def __init__(self, convs: dict[uuid.UUID, Conversation], msgs: list[Message]) -> None:
        self._convs = convs
        self._msgs = msgs

    async def get_or_create_for_channel(
        self,
        *,
        user_id: uuid.UUID,
        channel: Channel,
        conversation_id: uuid.UUID | None = None,
        reuse_channel_thread: bool = False,
    ) -> Conversation:
        if conversation_id and conversation_id in self._convs:
            conv = self._convs[conversation_id]
            if conv.user_id == user_id:
                return conv
        if reuse_channel_thread:
            for conv in reversed(list(self._convs.values())):
                if conv.user_id == user_id and conv.channel == channel:
                    return conv
        new_conv = Conversation(id=uuid.uuid4(), user_id=user_id, channel=channel)
        self._convs[new_conv.id] = new_conv
        return new_conv

    async def get_by_id_for_user(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> Conversation | None:
        conv = self._convs.get(conversation_id)
        return conv if conv and conv.user_id == user_id else None

    async def set_pending_confirmation(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        pending_calls: list[dict[str, object]] | None,
    ) -> None:
        conv = self._convs.get(conversation_id)
        if conv and conv.user_id == user_id:
            conv.pending_confirmation = [dict(c) for c in pending_calls] if pending_calls else None

    async def list_for_user(self, user_id: uuid.UUID, *, limit: int = 50) -> list[Conversation]:
        return [c for c in self._convs.values() if c.user_id == user_id][:limit]

    async def add_message(self, message: Message) -> Message:
        self._msgs.append(message)
        return message

    async def list_messages(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID, *, limit: int = 50
    ) -> list[Message]:
        return [m for m in self._msgs if m.conversation_id == conversation_id][:limit]


class _StatefulRunRepo:
    def __init__(self, runs: dict[uuid.UUID, AgentRun], tools: list[ToolExecution]) -> None:
        self._runs = runs
        self._tools = tools

    async def create_run(self, run: AgentRun) -> AgentRun:
        self._runs[run.id] = run
        return run

    async def get_run_by_id(self, run_id: uuid.UUID, user_id: uuid.UUID) -> AgentRun | None:
        run = self._runs.get(run_id)
        return run if run and run.user_id == user_id else None

    async def update_run(self, run: AgentRun) -> AgentRun:
        self._runs[run.id] = run
        return run

    async def add_tool_execution(self, execution: ToolExecution) -> ToolExecution:
        self._tools.append(execution)
        return execution

    async def list_runs_for_user(self, user_id: uuid.UUID, *, limit: int = 50) -> list[AgentRun]:
        return [r for r in self._runs.values() if r.user_id == user_id][:limit]

    async def list_tool_executions(
        self, agent_run_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[ToolExecution]:
        return [t for t in self._tools if t.agent_run_id == agent_run_id]

    async def list_tool_executions_for_runs(
        self, agent_run_ids: Sequence[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[ToolExecution]]:
        wanted = set(agent_run_ids)
        grouped: dict[uuid.UUID, list[ToolExecution]] = {rid: [] for rid in agent_run_ids}
        for tool in self._tools:
            if tool.agent_run_id in wanted:
                grouped.setdefault(tool.agent_run_id, []).append(tool)
        return grouped


async def _seed_user(uow: _FullFakeUnitOfWork) -> uuid.UUID:
    uid = uuid.uuid4()
    async with uow:
        await uow.users.create(User(id=uid, email="agent@example.com", password_hash="hash"))
        await uow.commit()
    return uid


@pytest.mark.asyncio
async def test_agent_list_tasks_direct_path() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    async with uow:
        await uow.tasks.create(Task(id=uuid.uuid4(), user_id=user_id, title="Review PR"))
        await uow.commit()

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(content="You have 1 task: Review PR.", provider="mock", model="mock-model")
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="list tasks"),
    )

    assert res.status == "completed"
    assert len(res.tool_executions) == 1
    assert res.tool_executions[0].tool_name == "list_tasks"
    assert res.tool_executions[0].status == "succeeded"
    assert "Review PR" in res.response


@pytest.mark.asyncio
async def test_agent_create_task_executes_tool_and_records_run() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="tc1",
                        name="create_task",
                        arguments={"title": "Prepare sprint demo", "priority": "high"},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Created task 'Prepare sprint demo' with high priority.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Create a high priority task to prepare sprint demo"),
    )

    assert res.status == "completed"
    assert res.tool_executions[0].tool_name == "create_task"
    assert res.tool_executions[0].status == "succeeded"

    async with uow:
        tasks = await uow.tasks.list_for_user(user_id)
    assert len(tasks) == 1
    assert tasks[0].title == "Prepare sprint demo"


@pytest.mark.asyncio
async def test_agent_asks_clarification_for_ambiguous_request() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)

    svc = AssistantService(uow=uow, ai_provider=MockAIProvider())
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="delete it"),
    )

    assert res.intent == "clarification"
    assert "clarify" in res.response.lower()
    assert res.tool_executions == []


@pytest.mark.asyncio
async def test_agent_requires_confirmation_for_destructive_action_and_respects_denial() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    task_id = uuid.uuid4()
    async with uow:
        await uow.tasks.create(Task(id=task_id, user_id=user_id, title="Sensitive task"))
        await uow.commit()

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(id="del-1", name="delete_task", arguments={"task_id": str(task_id)}),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Deleted the task as confirmed.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)

    # Step 1: Request deletion without confirmation -> pauses
    step1 = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message=f"Delete task {task_id}"),
    )
    assert step1.awaiting_confirmation is True
    assert step1.status == "awaiting_confirmation"
    assert len(step1.pending_tool_calls) == 1
    assert step1.tool_executions == []

    # Step 2a: Deny confirmation -> task remains intact
    denied = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(
            message="No, cancel",
            conversation_id=step1.conversation_id,
            confirmed_action=False,
            pending_tool_calls=step1.pending_tool_calls,
        ),
    )
    assert denied.awaiting_confirmation is False
    assert "cancelled" in denied.response.lower()
    async with uow:
        assert await uow.tasks.get_by_id_for_user(task_id, user_id) is not None

    # Step 2b: Approve confirmation -> task gets deleted
    approved = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(
            message="Yes, delete it",
            conversation_id=step1.conversation_id,
            confirmed_action=True,
            pending_tool_calls=step1.pending_tool_calls,
        ),
    )
    assert approved.status == "completed"
    assert approved.tool_executions[0].tool_name == "delete_task"
    async with uow:
        assert await uow.tasks.get_by_id_for_user(task_id, user_id) is None


@pytest.mark.asyncio
async def test_agent_rejects_invalid_tool_calls_and_reports_tool_failure_honestly() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)

    # Unknown tool is blocked in check_permissions
    mock_unknown = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(ToolCall(id="x1", name="drop_database", arguments={}),),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            )
        ]
    )
    svc_unknown = AssistantService(uow=uow, ai_provider=mock_unknown)
    res_unknown = await svc_unknown.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Drop everything"),
    )
    assert res_unknown.status == "failed"
    assert "Blocked unapproved operation" in res_unknown.response
    assert res_unknown.tool_executions == []

    # Valid tool targeting missing task ID fails validation and reports failure honestly
    missing_id = uuid.uuid4()
    mock_missing = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="c1",
                        name="complete_task",
                        arguments={"task_id": str(missing_id)},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            )
        ]
    )
    svc_missing = AssistantService(uow=uow, ai_provider=mock_missing)
    res_missing = await svc_missing.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message=f"Complete task {missing_id}"),
    )
    assert res_missing.status == "failed"
    assert res_missing.tool_executions[0].status == "failed"
    assert "could not be completed" in res_missing.response.lower()


@pytest.mark.asyncio
async def test_agent_respects_max_steps_and_handles_provider_failures_safely() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)

    # Max steps enforced
    svc_bounded = AssistantService(uow=uow, ai_provider=MockAIProvider(), max_steps=2)
    with pytest.raises(ValidationError, match="Maximum agent workflow steps exceeded"):
        await svc_bounded.handle_message(
            user_id=user_id,
            channel=Channel.WEB,
            payload=ChatRequestInput(message="hello"),
        )

    # Provider timeout produces safe user response
    timeout_ai = MockAIProvider(scripted_responses=[ProviderTimeoutError("timed out")])
    svc_timeout = AssistantService(uow=uow, ai_provider=timeout_ai)
    res_timeout = await svc_timeout.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="create a task"),
    )
    assert res_timeout.status == "failed"
    assert "timed out" in res_timeout.response.lower()

    # Provider rate limit produces safe user response
    rl_ai = MockAIProvider(scripted_responses=[ProviderRateLimitError("rate limited")])
    svc_rl = AssistantService(uow=uow, ai_provider=rl_ai)
    res_rl = await svc_rl.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="create a reminder tomorrow"),
    )
    assert res_rl.status == "failed"
    assert "rate-limited" in res_rl.response.lower()


@pytest.mark.asyncio
async def test_agent_prunes_history_and_tracks_token_budget() -> None:
    history = [ChatMessage(role="user", content=f"Old message number {i} " * 20) for i in range(12)]
    pruned = prune_context_to_budget(
        system_prompt="System prompt",
        memories=["[pref] Keep replies brief"],
        history=history,
        user_message="What is next?",
        max_context_tokens=700,
    )
    assert pruned.omitted_messages > 0
    assert len(pruned.history) < len(history)
    assert "omitted to stay within token budget" in pruned.history[0].content

    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="Checked tasks under budget.",
                usage=TokenUsage(input_tokens=180, output_tokens=45, total_tokens=225),
                provider="mock",
                model="mock-model",
            )
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai, run_token_budget=5000)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="hello assistant"),
    )
    assert res.input_tokens == 180
    assert res.output_tokens == 45
    assert res.total_tokens == 225
    assert res.token_budget == 5000

    runs = await svc.list_agent_runs(user_id)
    assert runs[0].total_tokens == 225
    assert runs[0].token_budget == 5000


@pytest.mark.asyncio
async def test_agent_multi_step_lookup_then_complete_task() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    task_id = uuid.uuid4()
    async with uow:
        await uow.tasks.create(Task(id=task_id, user_id=user_id, title="Submit expense report"))
        await uow.commit()

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(ToolCall(id="step1", name="list_tasks", arguments={}),),
                finish_reason="tool_calls",
                usage=TokenUsage(input_tokens=100, output_tokens=20, total_tokens=120),
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="step2",
                        name="complete_task",
                        arguments={"task_id": str(task_id)},
                    ),
                ),
                finish_reason="tool_calls",
                usage=TokenUsage(input_tokens=160, output_tokens=25, total_tokens=185),
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Marked 'Submit expense report' as completed.",
                usage=TokenUsage(input_tokens=90, output_tokens=15, total_tokens=105),
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Complete my Submit expense report task"),
    )

    assert res.status == "completed"
    assert [t.tool_name for t in res.tool_executions] == ["list_tasks", "complete_task"]
    assert res.total_tokens == 410
    async with uow:
        updated = await uow.tasks.get_by_id_for_user(task_id, user_id)
    assert updated is not None and updated.completed_at is not None


@pytest.mark.asyncio
async def test_agent_retries_when_planner_claims_action_without_tool() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    future_iso = (datetime.now(tz=UTC) + timedelta(minutes=20)).isoformat()

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="I have scheduled your reminder to call Alice.",
                tool_calls=(),
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="rem1",
                        name="create_reminder",
                        arguments={"title": "Call Alice", "scheduled_at": future_iso},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Reminder 'Call Alice' is scheduled.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Remind me in 20 minutes to call Alice"),
    )

    assert res.status == "completed"
    assert [t.tool_name for t in res.tool_executions] == ["create_reminder"]
    async with uow:
        reminders = await uow.reminders.list_for_user(user_id)
    assert len(reminders) == 1
    assert reminders[0].title == "Call Alice"


@pytest.mark.asyncio
async def test_agent_cleans_markdown_formatting_for_plain_text_channels() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    async with uow:
        await uow.tasks.create(Task(id=uuid.uuid4(), user_id=user_id, title="Verify formatting"))
        await uow.commit()

    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content=(
                    "1. **Verify formatting**\n   * **Status:** Pending\n   * **Priority:** Medium"
                ),
                provider="mock",
                model="mock-model",
            )
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.TELEGRAM,
        payload=ChatRequestInput(message="list tasks"),
    )

    assert "**" not in res.response
    assert "* " not in res.response
    assert "1. Verify formatting" in res.response
    assert "• Status: Pending" in res.response


@pytest.mark.asyncio
async def test_agent_normalizes_naive_datetime_and_supports_relative_minutes() -> None:
    uow = _FullFakeUnitOfWork()
    uid = uuid.uuid4()
    async with uow:
        await uow.users.create(
            User(
                id=uid,
                email="tz@example.com",
                password_hash="hash",
                timezone="Asia/Kolkata",
            )
        )
        await uow.commit()

    # 1. Naive due_at is localized in Asia/Kolkata (+05:30 -> UTC)
    # 2. relative_minutes=15 schedules reminder cleanly without manual timestamp math
    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="t1",
                        name="create_task",
                        arguments={
                            "title": "Submit report",
                            "due_at": "2026-12-23T15:30:00",
                        },
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Task created.",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="r1",
                        name="create_reminder",
                        arguments={
                            "title": "Drink water",
                            "relative_minutes": 15,
                        },
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Reminder set for 15 minutes from now.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)

    res_task = await svc.handle_message(
        user_id=uid,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Create task Submit report tomorrow 3:30 PM"),
    )
    assert res_task.status == "completed"

    res_rem = await svc.handle_message(
        user_id=uid,
        channel=Channel.TELEGRAM,
        payload=ChatRequestInput(message="Remind me in 15 minutes to drink water"),
    )
    assert res_rem.status == "completed"

    async with uow:
        tasks = await uow.tasks.list_for_user(uid)
        reminders = await uow.reminders.list_for_user(uid)

    assert len(tasks) == 1
    assert tasks[0].due_at == datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    assert len(reminders) == 1
    assert reminders[0].title == "Drink water"


@pytest.mark.asyncio
async def test_agent_chains_create_task_then_reminder_and_self_corrects_args() -> None:
    uow = _FullFakeUnitOfWork()
    user_id = await _seed_user(uow)
    future_iso = (datetime.now(tz=UTC) + timedelta(hours=1)).isoformat()

    # Step 1: create_task -> triggers replan because user also asked to remind
    # Step 2a: invalid create_reminder (missing schedule) -> triggers 1-shot self-correction
    # Step 2b: valid create_reminder -> succeeds
    # Step 3: compose response
    mock_ai = MockAIProvider(
        scripted_responses=[
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="c1",
                        name="create_task",
                        arguments={"title": "Pay electricity bill"},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="r_bad",
                        name="create_reminder",
                        arguments={"title": "Pay electricity bill"},
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="",
                tool_calls=(
                    ToolCall(
                        id="r_ok",
                        name="create_reminder",
                        arguments={
                            "title": "Pay electricity bill",
                            "scheduled_at": future_iso,
                        },
                    ),
                ),
                finish_reason="tool_calls",
                provider="mock",
                model="mock-model",
            ),
            AIResponse(
                content="Created task and reminder for Pay electricity bill.",
                provider="mock",
                model="mock-model",
            ),
        ]
    )
    svc = AssistantService(uow=uow, ai_provider=mock_ai)
    res = await svc.handle_message(
        user_id=user_id,
        channel=Channel.WEB,
        payload=ChatRequestInput(message="Add Pay electricity bill and remind me in 1 hour"),
    )

    assert res.status == "completed"
    assert [t.tool_name for t in res.tool_executions] == ["create_task", "create_reminder"]
    async with uow:
        assert len(await uow.tasks.list_for_user(user_id)) == 1
        assert len(await uow.reminders.list_for_user(user_id)) == 1
