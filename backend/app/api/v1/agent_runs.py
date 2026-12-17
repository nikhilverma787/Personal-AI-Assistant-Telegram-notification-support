"""Agent execution audit history REST endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.application.dto.auth import UserDTO
from app.application.dto.chat import AgentRunDTO
from app.application.services.assistant_service import AssistantService
from app.core.dependencies import get_assistant_service, get_current_user

router = APIRouter(prefix="/agent-runs", tags=["agent-runs"])


@router.get("", response_model=list[AgentRunDTO])
async def list_agent_runs(
    current_user: UserDTO = Depends(get_current_user),
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> list[AgentRunDTO]:
    """List recent LangGraph agent runs and tool execution records for the user."""
    return await assistant_service.list_agent_runs(current_user.id)
