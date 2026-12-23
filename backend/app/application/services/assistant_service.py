"""Assistant orchestration service wrapping LangGraph execution and audit logging."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.agents.graph import build_agent_graph
from app.agents.state import AgentGraphState
from app.application.dto.chat import (
    AgentRunDTO,
    ChatRequestInput,
    ChatResponseDTO,
    ConversationDTO,
    MessageDTO,
    PendingToolCallDTO,
    ToolExecutionDTO,
)
from app.application.interfaces.ai_provider import AIProvider
from app.application.interfaces.embedding_provider import EmbeddingProvider
from app.application.interfaces.repositories import UnitOfWork
from app.core.exceptions import ResourceNotFoundError
from app.domain.conversations.entities import AgentRun, Channel, Message, MessageRole


class AssistantService:
    """Executes user conversations via the controlled LangGraph agent workflow."""

    def __init__(
        self,
        *,
        uow: UnitOfWork,
        ai_provider: AIProvider,
        embedding_provider: EmbeddingProvider | None = None,
        max_steps: int = 16,
        max_tool_calls: int = 5,
        max_tool_rounds: int = 3,
        context_token_budget: int = 6000,
        run_token_budget: int = 12000,
        tool_timeout_seconds: float = 10.0,
    ) -> None:
        self._uow = uow
        self._ai_provider = ai_provider
        self._embedding_provider = embedding_provider
        self._max_steps = max_steps
        self._max_tool_calls = max_tool_calls
        self._max_tool_rounds = max_tool_rounds
        self._context_token_budget = context_token_budget
        self._run_token_budget = run_token_budget
        self._tool_timeout_seconds = tool_timeout_seconds

    async def handle_message(
        self,
        *,
        user_id: uuid.UUID,
        channel: Channel,
        payload: ChatRequestInput,
    ) -> ChatResponseDTO:
        """Process a user message through LangGraph and persist conversation + audit state."""
        reuse_thread = channel == Channel.TELEGRAM and payload.conversation_id is None
        async with self._uow:
            conversation = await self._uow.conversations.get_or_create_for_channel(
                user_id=user_id,
                channel=channel,
                conversation_id=payload.conversation_id,
                reuse_channel_thread=reuse_thread,
            )
            await self._uow.conversations.add_message(
                Message(
                    id=uuid.uuid4(),
                    conversation_id=conversation.id,
                    role=MessageRole.USER,
                    content=payload.message,
                )
            )
            run = await self._uow.agent_runs.create_run(
                AgentRun(
                    id=uuid.uuid4(),
                    user_id=user_id,
                    conversation_id=conversation.id,
                    provider=self._ai_provider.provider_name,
                    model=self._ai_provider.default_model,
                    status="running",
                    started_at=datetime.now(tz=UTC),
                    token_budget=self._run_token_budget,
                )
            )
            await self._uow.commit()

        # Resume stored pending confirmation for explicit confirm/cancel or Telegram yes/no
        pending_calls = [item.model_dump() for item in payload.pending_tool_calls]
        confirmed_action = payload.confirmed_action
        should_clear_pending = False
        if not pending_calls and conversation.pending_confirmation:
            if confirmed_action is not None:
                pending_calls = list(conversation.pending_confirmation)
                should_clear_pending = True
            else:
                normalized = payload.message.strip().lower().rstrip(".!")
                if normalized in {"yes", "y", "confirm", "approve", "ok", "yes delete", "proceed"}:
                    pending_calls = list(conversation.pending_confirmation)
                    confirmed_action = True
                    should_clear_pending = True
                elif normalized in {"no", "n", "cancel", "decline", "stop", "abort"}:
                    pending_calls = list(conversation.pending_confirmation)
                    confirmed_action = False
                    should_clear_pending = True
        elif confirmed_action is not None and conversation.pending_confirmation:
            should_clear_pending = True

        if should_clear_pending:
            async with self._uow:
                await self._uow.conversations.set_pending_confirmation(
                    conversation.id, user_id, None
                )
                await self._uow.commit()

        graph = build_agent_graph(
            uow=self._uow,
            ai_provider=self._ai_provider,
            embedding_provider=self._embedding_provider,
            tool_timeout_seconds=self._tool_timeout_seconds,
        )

        initial_state: AgentGraphState = {
            "user_id": user_id,
            "conversation_id": conversation.id,
            "agent_run_id": run.id,
            "user_message": payload.message,
            "confirmed_action": confirmed_action,
            "pending_tool_calls": pending_calls,
            "steps_executed": 0,
            "max_steps": self._max_steps,
            "max_tool_calls": self._max_tool_calls,
            "max_tool_rounds": self._max_tool_rounds,
            "context_token_budget": self._context_token_budget,
            "run_token_budget": self._run_token_budget,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
        }

        try:
            final_state = await graph.ainvoke(
                initial_state,
                config={"recursion_limit": self._max_steps + 10},
            )
        except Exception as exc:
            async with self._uow:
                run.status = "failed"
                run.finished_at = datetime.now(tz=UTC)
                run.error_code = str(getattr(exc, "code", "agent_execution_error"))
                await self._uow.agent_runs.update_run(run)
                await self._uow.commit()
            raise

        pending_dtos: list[PendingToolCallDTO] = []
        if final_state.get("awaiting_confirmation"):
            pending_dtos = [
                PendingToolCallDTO(id=tc.id, name=tc.name, arguments=tc.arguments)
                for tc in (final_state.get("planned_tool_calls") or [])
            ]

        tool_logs = [
            ToolExecutionDTO(
                tool_name=str(item["tool_name"]),
                status=str(item["status"]),
                duration_ms=int(item["duration_ms"]),
                error_code=item.get("error_code"),
            )
            for item in (
                final_state.get("accumulated_tool_executions_log")
                or final_state.get("tool_executions_log")
                or []
            )
        ]

        return ChatResponseDTO(
            conversation_id=conversation.id,
            agent_run_id=run.id,
            response=str(final_state.get("final_response") or "Done."),
            intent=str(final_state.get("intent") or "general"),
            status=str(final_state.get("run_status") or "completed"),
            awaiting_confirmation=bool(final_state.get("awaiting_confirmation", False)),
            confirmation_prompt=final_state.get("confirmation_prompt"),
            pending_tool_calls=pending_dtos,
            tool_executions=tool_logs,
            input_tokens=int(final_state.get("input_tokens", 0)),
            output_tokens=int(final_state.get("output_tokens", 0)),
            total_tokens=int(final_state.get("total_tokens", 0)),
            token_budget=int(final_state.get("run_token_budget", self._run_token_budget)),
        )

    async def list_conversations(self, user_id: uuid.UUID) -> list[ConversationDTO]:
        """List conversations belonging to the authenticated user."""
        async with self._uow:
            items = await self._uow.conversations.list_for_user(user_id)
        return [
            ConversationDTO(
                id=c.id,
                channel=c.channel,
                title=c.title,
                pending_confirmation=[
                    PendingToolCallDTO(
                        id=str(item.get("id") or ""),
                        name=str(item.get("name") or ""),
                        arguments=dict(item.get("arguments") or {}),
                    )
                    for item in (c.pending_confirmation or [])
                    if isinstance(item, dict) and item.get("name")
                ],
                created_at=c.created_at,
            )
            for c in items
        ]

    async def list_messages(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> list[MessageDTO]:
        """List messages for a user-owned conversation."""
        async with self._uow:
            conv = await self._uow.conversations.get_by_id_for_user(conversation_id, user_id)
            if conv is None:
                raise ResourceNotFoundError("Conversation not found.")
            messages = await self._uow.conversations.list_messages(conversation_id, user_id)
        return [
            MessageDTO(
                id=m.id,
                conversation_id=m.conversation_id,
                role=m.role,
                content=m.content,
                created_at=m.created_at,
            )
            for m in messages
        ]

    async def list_agent_runs(self, user_id: uuid.UUID) -> list[AgentRunDTO]:
        """List agent execution runs and batch-loaded tool execution logs for the user."""
        async with self._uow:
            runs = list(await self._uow.agent_runs.list_runs_for_user(user_id))
            tools_by_run = await self._uow.agent_runs.list_tool_executions_for_runs(
                [run.id for run in runs],
                user_id,
            )
            result: list[AgentRunDTO] = []
            for run in runs:
                tools = tools_by_run.get(run.id, [])
                result.append(
                    AgentRunDTO(
                        id=run.id,
                        conversation_id=run.conversation_id,
                        provider=run.provider,
                        model=run.model,
                        status=run.status,
                        started_at=run.started_at,
                        finished_at=run.finished_at,
                        error_code=run.error_code,
                        input_tokens=run.input_tokens,
                        output_tokens=run.output_tokens,
                        total_tokens=run.total_tokens,
                        token_budget=run.token_budget,
                        tool_executions=[
                            ToolExecutionDTO(
                                id=t.id,
                                tool_name=t.tool_name,
                                status=t.status,
                                duration_ms=t.duration_ms,
                                error_code=t.error_code,
                                created_at=t.created_at,
                            )
                            for t in tools
                        ],
                    )
                )
        return result
