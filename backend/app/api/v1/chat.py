"""Assistant chat and conversation history REST endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends

from app.application.dto.auth import UserDTO
from app.application.dto.chat import (
    ChatRequestInput,
    ChatResponseDTO,
    ConversationDTO,
    MessageDTO,
)
from app.application.services.assistant_service import AssistantService
from app.core.dependencies import get_assistant_service, get_current_user
from app.domain.conversations.entities import Channel

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponseDTO)
async def send_chat_message(
    payload: ChatRequestInput,
    current_user: UserDTO = Depends(get_current_user),
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> ChatResponseDTO:
    """Send a natural-language message to the controlled AI assistant."""
    return await assistant_service.handle_message(
        user_id=current_user.id,
        channel=Channel.WEB,
        payload=payload,
    )


@router.get("/conversations", response_model=list[ConversationDTO])
async def list_conversations(
    current_user: UserDTO = Depends(get_current_user),
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> list[ConversationDTO]:
    """List conversations belonging to the authenticated user."""
    return await assistant_service.list_conversations(current_user.id)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageDTO])
async def list_conversation_messages(
    conversation_id: uuid.UUID,
    current_user: UserDTO = Depends(get_current_user),
    assistant_service: AssistantService = Depends(get_assistant_service),
) -> list[MessageDTO]:
    """List messages inside a conversation owned by the authenticated user."""
    return await assistant_service.list_messages(current_user.id, conversation_id)
