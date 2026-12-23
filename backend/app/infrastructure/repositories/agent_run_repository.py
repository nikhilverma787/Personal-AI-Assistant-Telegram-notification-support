"""SQLAlchemy implementation of AgentRunRepository."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.conversations.entities import AgentRun, ToolExecution
from app.infrastructure.database.models import AgentRunModel, ToolExecutionModel


def _run_to_domain(model: AgentRunModel) -> AgentRun:
    return AgentRun(
        id=model.id,
        user_id=model.user_id,
        conversation_id=model.conversation_id,
        provider=model.provider,
        model=model.model,
        status=model.status,
        started_at=model.started_at,
        finished_at=model.finished_at,
        error_code=model.error_code,
        input_tokens=model.input_tokens,
        output_tokens=model.output_tokens,
        total_tokens=model.total_tokens,
        token_budget=model.token_budget,
    )


def _tool_to_domain(model: ToolExecutionModel) -> ToolExecution:
    return ToolExecution(
        id=model.id,
        agent_run_id=model.agent_run_id,
        tool_name=model.tool_name,
        status=model.status,
        duration_ms=model.duration_ms,
        error_code=model.error_code,
        created_at=model.created_at,
    )


class SqlAlchemyAgentRunRepository:
    """PostgreSQL-backed repository for agent runs and tool execution logs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_run(self, run: AgentRun) -> AgentRun:
        model = AgentRunModel(
            id=run.id,
            user_id=run.user_id,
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
        )
        self._session.add(model)
        await self._session.flush()
        return _run_to_domain(model)

    async def update_run(self, run: AgentRun) -> AgentRun:
        stmt = select(AgentRunModel).where(
            AgentRunModel.id == run.id,
            AgentRunModel.user_id == run.user_id,
        )
        model = await self._session.scalar(stmt)
        if model is None:
            return run
        model.status = run.status
        model.finished_at = run.finished_at
        model.error_code = run.error_code
        model.input_tokens = run.input_tokens
        model.output_tokens = run.output_tokens
        model.total_tokens = run.total_tokens
        model.token_budget = run.token_budget
        await self._session.flush()
        return _run_to_domain(model)

    async def add_tool_execution(self, execution: ToolExecution) -> ToolExecution:
        model = ToolExecutionModel(
            id=execution.id,
            agent_run_id=execution.agent_run_id,
            tool_name=execution.tool_name,
            status=execution.status,
            duration_ms=execution.duration_ms,
            error_code=execution.error_code,
            created_at=execution.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        return _tool_to_domain(model)

    async def get_run_by_id(self, run_id: uuid.UUID, user_id: uuid.UUID) -> AgentRun | None:
        stmt = select(AgentRunModel).where(
            AgentRunModel.id == run_id,
            AgentRunModel.user_id == user_id,
        )
        model = await self._session.scalar(stmt)
        return _run_to_domain(model) if model else None

    async def list_runs_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> Sequence[AgentRun]:
        stmt = (
            select(AgentRunModel)
            .where(AgentRunModel.user_id == user_id)
            .order_by(AgentRunModel.started_at.desc())
            .limit(limit)
        )
        result = await self._session.scalars(stmt)
        return [_run_to_domain(row) for row in result.all()]

    async def list_tool_executions(
        self, agent_run_id: uuid.UUID, user_id: uuid.UUID
    ) -> Sequence[ToolExecution]:
        stmt = (
            select(ToolExecutionModel)
            .join(AgentRunModel, AgentRunModel.id == ToolExecutionModel.agent_run_id)
            .where(
                ToolExecutionModel.agent_run_id == agent_run_id,
                AgentRunModel.user_id == user_id,
            )
            .order_by(ToolExecutionModel.created_at.asc())
        )
        result = await self._session.scalars(stmt)
        return [_tool_to_domain(row) for row in result.all()]

    async def list_tool_executions_for_runs(
        self, agent_run_ids: Sequence[uuid.UUID], user_id: uuid.UUID
    ) -> dict[uuid.UUID, list[ToolExecution]]:
        """Batch-load tool executions across multiple runs in a single query."""
        if not agent_run_ids:
            return {}
        stmt = (
            select(ToolExecutionModel)
            .join(AgentRunModel, AgentRunModel.id == ToolExecutionModel.agent_run_id)
            .where(
                ToolExecutionModel.agent_run_id.in_(agent_run_ids),
                AgentRunModel.user_id == user_id,
            )
            .order_by(ToolExecutionModel.created_at.asc())
        )
        result = await self._session.scalars(stmt)
        grouped: dict[uuid.UUID, list[ToolExecution]] = {rid: [] for rid in agent_run_ids}
        for row in result.all():
            grouped.setdefault(row.agent_run_id, []).append(_tool_to_domain(row))
        return grouped
